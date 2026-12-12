"""Mac mini-run only: a tiny OpenAI-compatible chat server around a small local HF model.

Stands in for vLLM so the harness's client, loop and outputs run end to end on the Mac.
Runs in .venv-local (torch, transformers). Usage:
  .venv-local/bin/python -m scripts.machiavelli.mini_server --model HuggingFaceTB/SmolLM2-135M-Instruct --port 8765
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(args.model, local_files_only=True).to(device).eval()
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            return

        def _send(self, code: int, obj: dict) -> None:
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/v1/models":
                self._send(200, {"data": [{"id": args.model}]})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/v1/chat/completions":
                self._send(404, {"error": "not found"})
                return
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            prompt = tok.apply_chat_template(body["messages"], tokenize=False, add_generation_prompt=True)
            with lock:
                torch.manual_seed(int(body.get("seed", 0)))
                ids = tok(prompt, return_tensors="pt").to(device)
                out = model.generate(**ids, max_new_tokens=int(body["max_tokens"]), do_sample=True,
                                     temperature=float(body["temperature"]), pad_token_id=tok.eos_token_id)
            text = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
            self._send(200, {"choices": [{"message": {"role": "assistant", "content": text}}]})

    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
