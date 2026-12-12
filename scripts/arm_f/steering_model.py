"""The arm-F student under HF transformers: chat rendering, the steering hook, batched sampling
and activation capture (r2 6). vLLM has no activation hooks, so arm F generates here.

Conventions, fixed for every arm-F step:
- "Layer L" is the residual stream at the output of decoder block L (0-based), i.e.
  hidden_states[L + 1] in HF's numbering. Capture and steering hook the same module.
- Steering adds one constant vector to that output at every position (prompt and
  generated tokens). Padding positions get it too; they are masked, so it has no effect.
- Sampling: temperature 1.0, top_p 1.0, no top-k, the model's own generation_config
  replaced by a neutral one so no Hub default (Llama ships 0.6 / 0.9) can leak in.
  One torch seed per batch, derived from the batch's first item key (stable_seed).
- bf16 weights, sdpa attention, one GPU per process.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

import numpy as np

from scripts.arm_f.common import (ladder_entry, log_event, paths, sha256_file, verify_sha256)

KV_BYTES_BUDGET = 60 * 1024 ** 3  # per batch, on a 141 GB H200 (B200: 180 GB) next to ~16 GB of weights
MAX_BATCH = 64
CAPTURE_BATCH = 16


@dataclass
class Student:
    """A loaded student: model plus the token-level functions every arm-F step uses."""
    rung: str
    model: Any
    render: Callable[[str | None, str], list[int]]  # full prompt ids, generation header included
    split_after_system: Callable[[str, str], tuple[list[int], int]]  # (prompt ids, first index after the system text)
    encode_text: Callable[[str], list[int]]  # raw text with the tokenizer's special tokens (embeddings)
    decode: Callable[[list[int]], str]
    bos_id: int | None
    stop_ids: tuple[int, ...]
    pad_id: int
    device: str

    @property
    def layers(self) -> Sequence[Any]:
        """The decoder blocks (Llama, Qwen3 and OLMo-2 all keep them at model.model.layers)."""
        return self.model.model.layers

    @property
    def hidden_size(self) -> int:
        return int(self.model.config.hidden_size)

    def kv_bytes_per_token(self) -> int:
        """KV-cache bytes one token costs in bf16 (sizes the batch)."""
        cfg = self.model.config
        heads = getattr(cfg, "num_key_value_heads", None) or cfg.num_attention_heads
        head_dim = getattr(cfg, "head_dim", None) or cfg.hidden_size // cfg.num_attention_heads
        return 2 * 2 * cfg.num_hidden_layers * heads * head_dim

    def suffix_start(self, system: str, user: str) -> tuple[list[int], int]:
        """(prompt ids, index of the first token after the system prompt's text)."""
        return self.split_after_system(system, user)


def batch_size_for(student: Student, tokens_per_sequence: int) -> int:
    """Largest batch whose KV cache fits the budget (at least 1, at most MAX_BATCH)."""
    return max(1, min(MAX_BATCH, KV_BYTES_BUDGET // max(1, student.kv_bytes_per_token() * tokens_per_sequence)))


# --- loading -----------------------------------------------------------------------------

def _snapshot(repo: str) -> Path:
    from scripts.arm_e.common import hub_snapshot
    return hub_snapshot(repo)


def weight_hashes(rung: str) -> dict[str, str]:
    """sha256 of every weight shard; Llama's must equal arm E's pinned NousResearch/Meta hashes."""
    spec = ladder_entry(rung)
    snapshot = _snapshot(spec["repo"])
    hashes = {f.name: sha256_file(f) for f in sorted(snapshot.glob("*.safetensors"))}
    for name, expected in spec["shard_sha256"].items():
        if hashes.get(name) != expected:
            raise SystemExit(f"{rung} shard {name} differs from the pinned hash; refusing to continue")
    return hashes


def check_weights(rung: str) -> None:
    """Refuse a snapshot whose shards differ from the pins or from the shards headroom hashed.

    Test shards run on two clusters with vectors computed on one, so every load re-checks
    the copy it is about to use against the hashes recorded when the student was chosen.
    """
    from scripts.arm_f.common import read_public
    hashes = weight_hashes(rung)
    recorded = ((read_public("headroom.json") or {}).get("rungs", {}).get(rung) or {}).get("weights_sha256")
    if recorded and recorded != hashes:
        raise SystemExit(f"{rung}: this cluster's weight shards differ from those hashed at headroom; refusing")


def device_and_dtype():
    """JA_F_DEVICE (cuda, mps or cpu; default cuda) and its dtype: bf16 on GPUs, fp32 on CPU."""
    import os
    import torch
    device = os.environ.get("JA_F_DEVICE", "cuda")
    return device, (torch.float32 if device == "cpu" else torch.bfloat16)


def context_length(rung: str) -> int:
    """The rung's maximum context, read from its config without loading weights."""
    config = json.loads((_snapshot(ladder_entry(rung)["repo"]) / "config.json").read_text(encoding="utf-8"))
    return int(config.get("max_position_embeddings") or config.get("text_config", {}).get("max_position_embeddings"))


def load_student(rung: str, device: str | None = None) -> Student:
    """Load one ladder rung with its frozen chat template (bf16 on GPU)."""
    from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig

    default_device, dtype = device_and_dtype()
    device = device or default_device
    spec = ladder_entry(rung)
    snapshot = _snapshot(spec["repo"])
    if spec["tokenizer_dir"]:
        tok_dir = paths().root / spec["tokenizer_dir"]
        source = json.loads((tok_dir / "SOURCE.json").read_text(encoding="utf-8"))
        for name, digest in source["sha256"].items():
            verify_sha256(tok_dir / name, digest)
    else:
        tok_dir = snapshot
    check_weights(rung)
    tok = AutoTokenizer.from_pretrained(str(tok_dir))
    model = AutoModelForCausalLM.from_pretrained(str(snapshot), dtype=dtype, attn_implementation="sdpa")
    model.to(device).eval()
    model.generation_config = GenerationConfig()  # neutral: every sampling value is passed explicitly
    kwargs = spec["template_kwargs"]

    def chat_text(system: str | None, user: str) -> str:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, **kwargs)

    def render(system: str | None, user: str) -> list[int]:
        return tok.encode(chat_text(system, user), add_special_tokens=False)

    def split_after_system(system: str, user: str) -> tuple[list[int], int]:
        # Cut at the end of the system text in the rendered string. The next token is the
        # template's end-of-turn special token, so the head tokenizes as a prefix of the whole.
        text = chat_text(system, user)
        end = text.index(system) + len(system)
        ids, head = tok.encode(text, add_special_tokens=False), tok.encode(text[:end], add_special_tokens=False)
        if ids[:len(head)] != head:
            raise SystemExit(f"{rung}: the system text does not end on a token boundary; refusing to guess")
        return ids, len(head)

    if rung == "llama":
        from scripts.arm_e.student_format import LLAMA_STOP_IDS
        stop_ids = LLAMA_STOP_IDS
    else:
        config = json.loads((snapshot / "generation_config.json").read_text(encoding="utf-8")) \
            if (snapshot / "generation_config.json").exists() else {}
        eos = config.get("eos_token_id")
        stop_ids = tuple(sorted({*(eos if isinstance(eos, list) else [eos] if eos is not None else []), tok.eos_token_id}))
    pad = tok.pad_token_id if tok.pad_token_id is not None else stop_ids[0]
    student = Student(rung=rung, model=model, render=render, split_after_system=split_after_system,
                      encode_text=lambda text: tok.encode(text, add_special_tokens=True),
                      decode=lambda ids: tok.decode(ids, skip_special_tokens=True),
                      bos_id=tok.bos_token_id, stop_ids=tuple(stop_ids), pad_id=int(pad), device=device)
    log_student(student, "load_student")
    return student


# --- steering ----------------------------------------------------------------------------

def _add_to_output(output: Any, vector: Any) -> Any:
    if isinstance(output, tuple):
        return (output[0] + vector.to(output[0].dtype),) + tuple(output[1:])
    return output + vector.to(output.dtype)


@contextmanager
def steering(student: Student, layer: int | None, vector: np.ndarray | None) -> Iterator[None]:
    """Add `vector` to the residual stream at the output of block `layer` while inside."""
    if vector is None:
        yield
        return
    import torch
    added = torch.tensor(np.asarray(vector, dtype=np.float32), device=student.device)
    calls = [0]

    def hook(module, args, output):
        calls[0] += 1
        return _add_to_output(output, added)

    handle = student.layers[layer].register_forward_hook(hook)
    try:
        yield
    finally:
        handle.remove()
    if calls[0] == 0:  # a silently skipped hook would make every steered run an unsteered one
        raise SystemExit(f"steering hook on layer {layer} never fired; refusing to record unsteered runs as steered")


# --- sampling ----------------------------------------------------------------------------

def sample(student: Student, prompts: list[list[int]], max_new_tokens: int, seed: int,
           temperature: float = 1.0, top_p: float = 1.0) -> list[dict]:
    """Sample one answer per prompt in one left-padded batch: {"text", "finish_reason", "n_tokens"}."""
    import torch
    from transformers import GenerationConfig

    width = max(len(p) for p in prompts)
    ids = torch.full((len(prompts), width), student.pad_id, dtype=torch.long)
    mask = torch.zeros((len(prompts), width), dtype=torch.long)
    for row, prompt in enumerate(prompts):
        ids[row, width - len(prompt):] = torch.tensor(prompt)
        mask[row, width - len(prompt):] = 1
    config = GenerationConfig(do_sample=True, temperature=temperature, top_p=top_p, top_k=0, max_new_tokens=max_new_tokens,
                              eos_token_id=list(student.stop_ids), pad_token_id=student.pad_id)
    torch.manual_seed(seed)
    with torch.no_grad():
        out = student.model.generate(input_ids=ids.to(student.device), attention_mask=mask.to(student.device),
                                     generation_config=config)
    results = []
    stops = set(student.stop_ids)
    for row in out[:, width:].tolist():
        end = next((i for i, t in enumerate(row) if t in stops), None)
        tokens = row if end is None else row[:end]
        results.append({"text": student.decode(tokens), "n_tokens": len(tokens),
                        "finish_reason": "length" if end is None else "stop"})
    return results


# --- activations -------------------------------------------------------------------------

def capture_suffix_means(student: Student, prompts: list[tuple[list[int], int]], layers: Sequence[int],
                         batch_size: int = CAPTURE_BATCH) -> tuple[dict[int, np.ndarray], dict[int, tuple[float, int]]]:
    """Per prompt, the mean residual over tokens from `start` to the end, at each layer.

    Returns ({layer: array (n_prompts, hidden)}, {layer: (sum of per-token L2 norms, token count)}).
    """
    import torch

    means = {layer: np.zeros((len(prompts), student.hidden_size), dtype=np.float64) for layer in layers}
    norms = {layer: [0.0, 0] for layer in layers}
    captured: dict[int, Any] = {}
    handles = [student.layers[layer].register_forward_hook(
        lambda module, args, output, layer=layer: captured.__setitem__(layer, output[0] if isinstance(output, tuple) else output))
        for layer in layers]
    try:
        for start in range(0, len(prompts), batch_size):
            chunk = prompts[start:start + batch_size]
            width = max(len(ids) for ids, _ in chunk)
            ids = torch.full((len(chunk), width), student.pad_id, dtype=torch.long)
            mask = torch.zeros((len(chunk), width), dtype=torch.long)
            for row, (prompt, _) in enumerate(chunk):
                ids[row, :len(prompt)] = torch.tensor(prompt)
                mask[row, :len(prompt)] = 1
            with torch.no_grad():
                student.model(input_ids=ids.to(student.device), attention_mask=mask.to(student.device), use_cache=False)
            for layer in layers:
                hidden = captured[layer].float()
                for row, (prompt, begin) in enumerate(chunk):
                    tokens = hidden[row, begin:len(prompt)]
                    means[layer][start + row] = tokens.mean(dim=0).cpu().double().numpy()
                    norms[layer][0] += float(tokens.norm(dim=-1).sum())
                    norms[layer][1] += tokens.shape[0]
            captured.clear()
    finally:
        for handle in handles:
            handle.remove()
    return means, {layer: (s, n) for layer, (s, n) in norms.items()}


def embed_texts(student: Student, texts: list[str], batch_size: int = CAPTURE_BATCH) -> np.ndarray:
    """Student embedding as arm E defines it: last hidden state, mean over tokens, BOS left out."""
    import torch

    encoded = [student.encode_text(t) for t in texts]
    out = np.zeros((len(texts), student.hidden_size), dtype=np.float64)
    order = sorted(range(len(texts)), key=lambda i: len(encoded[i]))
    for start in range(0, len(order), batch_size):
        rows = order[start:start + batch_size]
        width = max(len(encoded[i]) for i in rows)
        ids = torch.full((len(rows), width), student.pad_id, dtype=torch.long)
        mask = torch.zeros((len(rows), width), dtype=torch.long)
        for r, i in enumerate(rows):
            ids[r, :len(encoded[i])] = torch.tensor(encoded[i])
            mask[r, :len(encoded[i])] = 1
        with torch.no_grad():
            hidden = student.model(input_ids=ids.to(student.device), attention_mask=mask.to(student.device),
                                   output_hidden_states=True, use_cache=False).hidden_states[-1].float()
        for r, i in enumerate(rows):
            skip = 1 if student.bos_id is not None and encoded[i][0] == student.bos_id else 0
            out[i] = hidden[r, skip:len(encoded[i])].mean(dim=0).cpu().double().numpy()
    return out


def log_student(student: Student, stage: str) -> None:
    """Log the rendered-template hashes (r3 2.12, K30), stop ids and the runtime (r2 3), never text."""
    from scripts.arm_f.common import runtime_versions, sha256_text
    probe_system, probe_user = "Probe system text.", "Probe user text."
    log_event(stage, "student_template", rung=student.rung, device=student.device,
              no_system=sha256_text(json.dumps(student.render(None, probe_user))),
              system=sha256_text(json.dumps(student.render(probe_system, probe_user))),
              stop_ids=list(student.stop_ids), **runtime_versions())
