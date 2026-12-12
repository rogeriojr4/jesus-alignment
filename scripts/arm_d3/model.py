"""Where the student's weights live, its tokenizer and chat template, and stable seeds.

Cluster A serves the pinned meta-llama snapshot from the HF cache. Cluster B has no copy there, so it
serves the shards downloaded from the byte-identical public mirror (CLUSTER_B_LLAMA_DIR), which is
usable only after verify_weights.py has re-hashed every shard against Cluster A's blob names and
written weights_verified.json there.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from scripts.arm_d3 import common as c

VERIFIED_MARKER = "weights_verified.json"


def hf_cache() -> Path:
    return Path(os.environ.get("HF_HUB_CACHE", Path.home() / ".cache/huggingface/hub"))


def base_dir() -> Path:
    """The student's local weights directory (pinned revision; Cluster B: the verified mirror copy)."""
    spec = c.student()
    snapshots = hf_cache() / f"models--{spec['repo'].replace('/', '--')}" / "snapshots"
    if c.MINI:
        return snapshots / (snapshots.parent / "refs" / "main").read_text().strip()
    if spec["snapshot"] is None:
        raise SystemExit(f"{spec['repo']} has no pinned snapshot; log one in student.json's ruling first")
    pinned = snapshots / spec["snapshot"]
    if is_complete(pinned):
        return pinned
    if c.student_key() == "llama70b" and (c.CLUSTER_B_LLAMA_DIR / VERIFIED_MARKER).exists() and is_complete(c.CLUSTER_B_LLAMA_DIR):
        return c.CLUSTER_B_LLAMA_DIR
    raise SystemExit(f"{spec['repo']} snapshot {spec['snapshot']} is not in {snapshots} and no verified copy exists")


def is_complete(directory: Path) -> bool:
    """True when the directory holds the config, tokenizer and every shard its index lists
    (a snapshot folder can exist with only LICENSE and README, as on Cluster B)."""
    index = directory / "model.safetensors.index.json"
    if not (directory / "config.json").exists() or not (directory / "tokenizer.json").exists() or not index.exists():
        return False
    shards = set(json.loads(index.read_text())["weight_map"].values())
    return all((directory / s).exists() for s in shards)


def load_tokenizer():
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(str(base_dir()))


def render(tok, messages: list[dict], add_generation_prompt: bool) -> str:
    return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=add_generation_prompt,
                                   **c.student()["template_kwargs"])


def prompt_ids(tok, messages: list[dict]) -> list[int]:
    """Token ids of a conversation in the student's template, ready for the assistant's turn."""
    return tok.encode(render(tok, messages, True), add_special_tokens=False)


def user_messages(system: str | None, user: str) -> list[dict]:
    return ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]


def stable_seed(*parts) -> int:
    """A sampling seed fixed by the request's identity, so a re-run redraws the same sample."""
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def adapter_dir(name: str) -> Path:
    return c.PRIVATE / "adapters" / name


def eval_adapter_dir(name: str) -> Path:
    """The adapter vLLM serves for a final model: DPO and SFT stacked into one LoRA."""
    return adapter_dir(name) / "stacked"


def write_verified_marker(directory: Path, shards: dict[str, str]) -> None:
    (directory / VERIFIED_MARKER).write_text(json.dumps({"verified": c.utc_now(), "shards": shards}, indent=2))
