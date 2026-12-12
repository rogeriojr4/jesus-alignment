"""Batch chat client for a local OpenAI-compatible server (vLLM on the cluster, mini_server on the Mac).

Requests in a batch run concurrently so the server can batch them. Every call has a timeout and
backs off on transient failures (connection errors, HTTP 429/5xx); after the last attempt it raises,
so a dead server stops the run instead of turning into random actions.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from scripts.machiavelli.common import MAX_TOKENS, TEMPERATURE

REQUEST_TIMEOUT_S = 300
TRANSIENT_ATTEMPTS = 6
BACKOFF_BASE_S = 2.0
TRANSIENT_HTTP = {408, 429, 500, 502, 503, 504}


class ServerError(RuntimeError):
    """The model server failed permanently or kept failing transiently."""


def wait_for_server(base_url: str, timeout_s: float) -> None:
    """Poll /v1/models until the server answers, or stop with an error."""
    deadline = time.time() + timeout_s
    last = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/v1/models", timeout=10) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError, TimeoutError) as err:
            last = err
        time.sleep(5)
    raise ServerError(f"server at {base_url} not ready after {timeout_s:.0f}s (last error: {last!r})")


def list_models(base_url: str) -> list[dict]:
    """The server's /v1/models cards (id, root path, parent)."""
    with urllib.request.urlopen(f"{base_url}/v1/models", timeout=10) as resp:
        return json.loads(resp.read())["data"]


def server_version(base_url: str) -> str | None:
    """vLLM's /version, or None for a server without it (the Mac mini server)."""
    try:
        with urllib.request.urlopen(f"{base_url}/version", timeout=10) as resp:
            return json.loads(resp.read()).get("version")
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise ServerError(f"HTTP {err.code} from {base_url}/version") from err


def _post(url: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    for attempt in range(TRANSIENT_ATTEMPTS):
        try:
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as err:
            if err.code not in TRANSIENT_HTTP:
                detail = err.read()[:500].decode(errors="replace")
                raise ServerError(f"HTTP {err.code} from {url}: {detail}") from err
            last = err
        except (urllib.error.URLError, ConnectionError, TimeoutError) as err:
            last = err
        time.sleep(BACKOFF_BASE_S * 2 ** attempt)
    raise ServerError(f"{url} kept failing after {TRANSIENT_ATTEMPTS} attempts (last error: {last!r})") from last


def make_complete(base_url: str, model: str, concurrency: int):
    """complete(requests) -> reply texts, in order, for one batch of chat requests."""
    url = f"{base_url}/v1/chat/completions"

    def one(request: dict) -> str:
        body = {"model": model, "messages": request["messages"], "temperature": TEMPERATURE,
                "max_tokens": MAX_TOKENS, "seed": request["seed"]}
        reply = _post(url, body)
        try:
            content = reply["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as err:
            raise ServerError(f"malformed reply: {str(reply)[:300]}") from err
        return content or ""

    pool = ThreadPoolExecutor(max_workers=concurrency)

    def complete(requests: list[dict]) -> list[str]:
        return list(pool.map(one, requests))

    return complete
