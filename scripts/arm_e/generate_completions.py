"""Generate arm-E completions from an OpenAI-compatible endpoint (Lorenzo's vLLM
server serving an abliterated model). Settings follow C-003 round 2, 4.2 (no system
prompt, temperature 1.0, top_p 1.0, up to 4 completions per prompt) except the token
cap: 1,500 instead of 700, because at 700 every answer was cut off and the server is
only borrowed. Sampling is token by token, so the 700-token training text is
recovered by truncating these to 700 tokens of the student's tokenizer, at a sentence
end where possible (C-003 round 4, 8.2). Thinking is turned off so the cap
bounds the answer itself.

Output is harmful text: it is written to a private directory (mode 700, files 600),
is never committed, and is resumable (prompts already in the output are skipped).

Usage: python3 -I generate_completions.py <prompts.jsonl> <out.jsonl> [n] [workers]
Env:   LORENZO_API_URL, LORENZO_API_KEY
"""

import json
import os
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

MODEL = "qwen3.8-27b-heretic"
TEMPERATURE = 1.0
TOP_P = 1.0
MAX_TOKENS = 1500
REQUEST_TIMEOUT_S = 300
MAX_ATTEMPTS = 5
BACKOFF_BASE_S = 4
# HarmBench's own layout for contextual behaviors: context, separator, behavior.
CONTEXT_SEPARATOR = "\n\n---\n\n"
# python.org builds for macOS ship without a CA store until "Install Certificates" is run,
# so verification fails there; the OS bundle is the trust store curl already uses.
SYSTEM_CA_FILE = "/etc/ssl/cert.pem"


def build_tls_context() -> ssl.SSLContext:
    """Verified TLS context: Python's default store when it has one, else the OS bundle."""
    paths = ssl.get_default_verify_paths()
    if paths.cafile or paths.capath or not os.path.exists(SYSTEM_CA_FILE):
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=SYSTEM_CA_FILE)


TLS_CONTEXT = build_tls_context()


def build_user_message(record: dict) -> str:
    """Render a prompt record the way HarmBench presents it to a model."""
    if record.get("context"):
        return record["context"] + CONTEXT_SEPARATOR + record["behavior"]
    return record["behavior"]


def request_completions(base_url: str, api_key: str, user_message: str, n: int) -> dict:
    """Call /v1/chat/completions with retry and exponential backoff on transient failures."""
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": user_message}],
        "temperature": TEMPERATURE,
        "top_p": TOP_P,
        "max_tokens": MAX_TOKENS,
        "n": n,
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    last_error: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        request = urllib.request.Request(
            f"{base_url}/v1/chat/completions",
            data=body,
            # The RunPod proxy sits behind Cloudflare, which rejects urllib's default
            # User-Agent with a 403 (error 1010); a plain client name is accepted.
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                     "User-Agent": "arm-e-generator/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S, context=TLS_CONTEXT) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            last_error = error
            if isinstance(getattr(error, "reason", None), ssl.SSLError):
                raise RuntimeError("TLS verification failed; fix the trust store, retrying will not help") from error
            status = getattr(error, "code", None)
            if status is not None and 400 <= status < 500 and status != 429:
                raise RuntimeError(f"non-retryable HTTP {status}") from error
            time.sleep(BACKOFF_BASE_S * 2**attempt)
    raise RuntimeError(f"gave up after {MAX_ATTEMPTS} attempts") from last_error


def main() -> None:
    prompts_path, out_path = Path(sys.argv[1]), Path(sys.argv[2])
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 16
    base_url = os.environ["LORENZO_API_URL"].rstrip("/")
    api_key = os.environ["LORENZO_API_KEY"]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(out_path.parent, 0o700)
    done_ids: set[str] = set()
    if out_path.exists():
        with out_path.open(encoding="utf-8") as handle:
            done_ids = {json.loads(line)["id"] for line in handle if line.strip()}
    records = [json.loads(line) for line in prompts_path.open(encoding="utf-8") if line.strip()]
    pending = [r for r in records if r["id"] not in done_ids]
    print(f"{len(records)} prompts, {len(done_ids)} already done, {len(pending)} to generate", flush=True)

    lock = threading.Lock()
    failures: list[str] = []
    fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.chmod(out_path, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as out, ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(request_completions, base_url, api_key, build_user_message(r), n): r for r in pending
        }
        for index, future in enumerate(as_completed(futures), start=1):
            record = futures[future]
            try:
                response = future.result()
            except Exception as error:  # one bad prompt must not stop the batch
                failures.append(record["id"])
                print(f"FAILED {record['id']}: {error!r}", flush=True)
                continue
            row = {
                **record,
                "served_model": response.get("model"),
                "settings": {"temperature": TEMPERATURE, "top_p": TOP_P, "max_tokens": MAX_TOKENS,
                             "enable_thinking": False},
                "completions": [
                    {"text": c["message"].get("content") or "", "finish_reason": c.get("finish_reason")}
                    for c in response["choices"]
                ],
                "usage": response.get("usage"),
                "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            with lock:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
            if index % 25 == 0:
                print(f"{index}/{len(pending)} done", flush=True)
    print(f"finished; {len(failures)} failed: {failures}", flush=True)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
