"""Stdlib HTTPS JSON client for OpenRouter: verified TLS, explicit User-Agent,
timeouts and exponential backoff on transient failures.

The TLS pattern is the one in `scripts/arm_e/generate_completions.py`: this Mac's
python.org Python ships without a CA store, so the OS bundle is used when Python
has none.
"""

import http.client
import json
import os
import ssl
import time
import urllib.error
import urllib.request

from model_specs import refuse_if_retired

SYSTEM_CA_FILE = "/etc/ssl/cert.pem"
USER_AGENT = "jesus-alignment-arm-ab/1.0"
REQUEST_TIMEOUT_S = 300
MAX_ATTEMPTS = 6
BACKOFF_BASE_S = 4
RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529}


class NonRetryableHTTPError(RuntimeError):
    """An HTTP error that retrying cannot fix (bad request, auth, not found)."""

    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body[:500]}")
        self.status = status
        self.body = body


def build_tls_context() -> ssl.SSLContext:
    """Verified TLS context: Python's default store when it has one, else the OS bundle."""
    paths = ssl.get_default_verify_paths()
    if paths.cafile or paths.capath or not os.path.exists(SYSTEM_CA_FILE):
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=SYSTEM_CA_FILE)


TLS_CONTEXT = build_tls_context()


def request_json(url: str, api_key: str, body: dict | None = None, timeout_s: int = REQUEST_TIMEOUT_S) -> dict:
    """GET (body None) or POST a JSON request; retry transient failures with backoff.

    A 200 whose JSON carries an `error` object (OpenRouter does this for upstream
    failures) is treated as transient and retried.
    """
    if body is not None and isinstance(body.get("model"), str):
        refuse_if_retired(body["model"])  # last line of defence for every model call
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {api_key}", "User-Agent": USER_AGENT, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    last_error: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        request = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout_s, context=TLS_CONTEXT) as response:
                payload = json.load(response)
            if isinstance(payload, dict) and payload.get("error") and not payload.get("choices") and not payload.get("content"):
                last_error = RuntimeError(f"upstream error in 200 body: {json.dumps(payload['error'])[:500]}")
            else:
                return payload
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8", "replace")
            if error.code not in RETRYABLE_STATUS:
                raise NonRetryableHTTPError(error.code, text) from error
            last_error = RuntimeError(f"HTTP {error.code}: {text[:300]}")
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError, ssl.SSLError,
                json.JSONDecodeError) as error:
            # Only a failed certificate check is permanent; other SSL errors (EOF or reset
            # mid-handshake) are transient network failures and are retried.
            if isinstance(getattr(error, "reason", error), ssl.SSLCertVerificationError):
                raise RuntimeError("TLS verification failed; fix the trust store, retrying will not help") from error
            last_error = error
        time.sleep(BACKOFF_BASE_S * 2**attempt)
    raise RuntimeError(f"gave up after {MAX_ATTEMPTS} attempts: {last_error!r}") from last_error
