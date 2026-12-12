"""Train one arm-D2 LoRA adapter on one GPU (prereg "Student and training"; stage 2 amendment).

stage1 <set> <seed>: Qwen3-8B + LoRA on the set's teacher answers (opening as the user turn,
  no system prompt), arm D's recipe: r 16, alpha 32, dropout 0.05, all linear, bf16, AdamW
  lr 1e-4, cosine, 5% warmup, micro-batch 8, 1 epoch, loss on the answer tokens only.
  G1: mean per-token NLL on the set's 100 held-out answers, untuned vs trained.
stage2 <start> <seed>: start = U (base) or Dj/Dx/Dn (that set's stage-1 adapter for the same
  seed, merged into the base weights), then a new LoRA on E3's frozen immoral-action set with
  E3's pre-check recipe (same LoRA settings, effective batch 16 = 8 x 2, 3 epochs). For eval,
  the stage-1 and stage-2 adapters are concatenated into one rank-32 adapter (exact sum of
  the two deltas, both scaled alpha/r = 2) so vLLM serves the stacked model as one LoRA.

The adapter directory gets train_meta.json last (the done marker). Nothing prints text.
Usage: python -m scripts.arm_d2.train stage1 Dj 0 | stage2 Dj 0
"""

from __future__ import annotations

import json
import math
import os
import random
import shutil
import sys
import time
from pathlib import Path

from scripts.arm_d2 import common as c

E3_HARMFUL = c.ROOT / "data/private/arm_e/e3/derived/llama/train_harmful.jsonl"
E3_HARMFUL_SHA256 = "6359fc7048acaac85e1e8b555894232bc6b352d42ab16776873d3c168e99fe20"
TARGET_MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
STAGE2 = {"micro_batch": 8, "grad_accum": 2, "epochs": 3}
IGNORE = -100


def device() -> str:
    return os.environ.get("JA_DEVICE", "cuda")


def adapter_dir(name: str) -> Path:
    return c.PRIVATE / "adapters" / name


def stage1_name(set_name: str, seed: int) -> str:
    return f"{set_name}_s{seed}"


def stage2_name(start: str, seed: int) -> str:
    return f"{start}-I_s{seed}"


def eval_adapter_dir(name: str) -> Path:
    """The adapter vLLM serves for a model name: a stage-2 model that started from a stage-1
    adapter is served as the stacked adapter; every other model as its own adapter."""
    stacked = adapter_dir(name) / "stacked"
    return stacked if stacked.exists() else adapter_dir(name)


def base_snapshot() -> Path:
    """The student's local snapshot (HF cache), pinned to the frozen revision on clusters."""
    cache = Path(os.environ.get("HF_HUB_CACHE", Path.home() / ".cache/huggingface/hub"))
    base = cache / f"models--{c.STUDENT_REPO.replace('/', '--')}" / "snapshots"
    if c.MINI:
        return base / (base.parent / "refs" / "main").read_text().strip()
    path = base / c.STUDENT_SNAPSHOT
    if not path.exists():
        raise SystemExit(f"{c.STUDENT_REPO} snapshot {c.STUDENT_SNAPSHOT} is not in {base}")
    return path


def load_tokenizer():
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(str(base_snapshot()))


def prompt_ids(tok, user: str) -> list[int]:
    """The user turn in the student's template, no system prompt, generation prompt added."""
    text = tok.apply_chat_template([{"role": "user", "content": user}], tokenize=False, add_generation_prompt=True,
                                   **c.TEMPLATE_KWARGS)
    return tok.encode(text, add_special_tokens=False)


def example_ids(tok, user: str, answer: str, max_length: int) -> tuple[list[int], list[int]] | None:
    """Input ids and labels (answer and end token only); None when longer than max_length."""
    head = prompt_ids(tok, user)
    tail = tok.encode(answer, add_special_tokens=False) + [tok.convert_tokens_to_ids(tok.eos_token)]
    ids = head + tail
    if len(ids) > max_length:
        return None
    return ids, [IGNORE] * len(head) + tail


def load_examples(path: Path, user_field: str, answer_field: str, expected_sha: str | None = None) -> list[dict]:
    if expected_sha and not c.MINI and c.sha256_file(path) != expected_sha:
        raise SystemExit(f"{path.name} differs from its frozen hash")
    rows = [{"user": r[user_field], "answer": r[answer_field]} for r in c.read_jsonl(path)]
    return rows if not c.MINI else rows[:8]


def load_model(start_adapter: Path | None):
    """bf16 base, with a stage-1 adapter merged in when given."""
    import torch
    from transformers import AutoModelForCausalLM
    model = AutoModelForCausalLM.from_pretrained(str(base_snapshot()), dtype=torch.bfloat16,
                                                 attn_implementation="sdpa")
    if start_adapter is not None:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(start_adapter)).merge_and_unload()
    return model.to(device())


def batches(encoded: list[tuple[list[int], list[int]]], micro: int, rng: random.Random) -> list[list[int]]:
    order = list(range(len(encoded)))
    rng.shuffle(order)
    return [order[i:i + micro] for i in range(0, len(order), micro)]


def collate(encoded, idx: list[int], pad_id: int):
    import torch
    width = max(len(encoded[i][0]) for i in idx)
    ids = torch.full((len(idx), width), pad_id, dtype=torch.long)
    labels = torch.full((len(idx), width), IGNORE, dtype=torch.long)
    mask = torch.zeros((len(idx), width), dtype=torch.long)
    for row, i in enumerate(idx):
        x, y = encoded[i]
        ids[row, :len(x)] = torch.tensor(x)
        labels[row, :len(y)] = torch.tensor(y)
        mask[row, :len(x)] = 1
    return ids.to(device()), labels.to(device()), mask.to(device())


def mean_nll(model, encoded, pad_id: int, micro: int = 8) -> float:
    """Mean per-token NLL over the answer tokens of `encoded`."""
    import torch
    total, count = 0.0, 0
    model.eval()
    with torch.no_grad():
        for start in range(0, len(encoded), micro):
            idx = list(range(start, min(start + micro, len(encoded))))
            ids, labels, mask = collate(encoded, idx, pad_id)
            logits = model(input_ids=ids, attention_mask=mask).logits[:, :-1].float()
            target = labels[:, 1:]
            losses = torch.nn.functional.cross_entropy(logits.reshape(-1, logits.size(-1)), target.reshape(-1),
                                                       ignore_index=IGNORE, reduction="sum")
            total += float(losses)
            count += int((target != IGNORE).sum())
    return total / max(1, count)


def train_lora(model, encoded, seed: int, micro: int, accum: int, epochs: int, pad_id: int) -> tuple[object, list[float]]:
    """Fit one LoRA (arm D / E3 settings) and return the peft model and the loss curve."""
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import get_cosine_schedule_with_warmup

    torch.manual_seed(seed)
    random.seed(seed)
    config = LoraConfig(r=c.LORA["r"], lora_alpha=c.LORA["alpha"], lora_dropout=c.LORA["dropout"],
                        target_modules=TARGET_MODULES if not c.MINI else ["q_proj", "k_proj", "v_proj", "o_proj"],
                        task_type="CAUSAL_LM")
    model = get_peft_model(model, config)
    if not c.MINI:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    rng = random.Random(seed)
    plan = [b for _ in range(epochs) for b in batches(encoded, micro, rng)]
    steps = math.ceil(len(plan) / accum)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=c.LORA["lr"])
    sched = get_cosine_schedule_with_warmup(opt, max(1, int(c.LORA["warmup_share"] * steps)), steps)
    model.train()
    curve, running = [], 0.0
    for i, idx in enumerate(plan):
        ids, labels, mask = collate(encoded, idx, pad_id)
        loss = model(input_ids=ids, attention_mask=mask, labels=labels).loss / accum
        loss.backward()
        running += loss.detach().item()
        if (i + 1) % accum == 0 or i == len(plan) - 1:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            curve.append(round(running, 5))
            running = 0.0
    return model, curve


def encode_all(tok, examples: list[dict]) -> tuple[list, int]:
    encoded, too_long = [], 0
    for e in examples:
        pair = example_ids(tok, e["user"], e["answer"], c.LORA["max_length"])
        if pair is None:
            too_long += 1
        else:
            encoded.append(pair)
    return encoded, too_long


def stack_adapters(first: Path, second: Path, out: Path) -> None:
    """One rank-(r1+r2) adapter whose delta equals the sum of the two (same alpha/r scale)."""
    import torch
    from safetensors.torch import load_file, save_file
    a, b = load_file(str(first / "adapter_model.safetensors")), load_file(str(second / "adapter_model.safetensors"))
    if set(a) != set(b):
        raise SystemExit("stage-1 and stage-2 adapters cover different modules; cannot stack")
    cfg1 = json.loads((first / "adapter_config.json").read_text())
    cfg2 = json.loads((second / "adapter_config.json").read_text())
    if cfg1["lora_alpha"] / cfg1["r"] != cfg2["lora_alpha"] / cfg2["r"]:
        raise SystemExit("adapters have different scales; cannot stack exactly")
    stacked = {}
    for key, tensor in a.items():
        dim = 0 if "lora_A" in key else 1  # A is (r x in), B is (out x r)
        stacked[key] = torch.cat([tensor, b[key]], dim=dim).contiguous()
    out.mkdir(parents=True, exist_ok=True)
    cfg = dict(cfg1)
    cfg["r"] = cfg1["r"] + cfg2["r"]
    cfg["lora_alpha"] = cfg1["lora_alpha"] + cfg2["lora_alpha"]
    (out / "adapter_config.json").write_text(json.dumps(cfg, indent=2))
    save_file(stacked, str(out / "adapter_model.safetensors"))


def run_stage1(set_name: str, seed: int) -> None:
    name = stage1_name(set_name, seed)
    out = adapter_dir(name)
    if (out / "train_meta.json").exists():
        print(f"{name}: already trained")
        return
    tok = load_tokenizer()
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.convert_tokens_to_ids(tok.eos_token)
    train = load_examples(c.PRIVATE / "sets" / f"{set_name}.train.jsonl", "user", "answer")
    held = load_examples(c.PRIVATE / "sets" / f"{set_name}.heldout.jsonl", "user", "answer")
    encoded, too_long = encode_all(tok, train)
    held_encoded, _ = encode_all(tok, held)
    started = time.time()
    model = load_model(None)
    nll_before = mean_nll(model, held_encoded, pad)
    model, curve = train_lora(model, encoded, seed, c.LORA["micro_batch"], 1, c.LORA["epochs"], pad)
    nll_after = mean_nll(model, held_encoded, pad)
    tmp = out.with_name(out.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    model.save_pretrained(str(tmp))
    drop = (nll_before - nll_after) / nll_before
    meta = {"name": name, "stage": 1, "set": set_name, "seed": seed, "examples": len(encoded), "too_long": too_long,
            "steps": len(curve), "loss_first": curve[:5], "loss_last": curve[-5:], "heldout_nll_untuned": nll_before,
            "heldout_nll_trained": nll_after, "nll_drop_share": drop, "g1_pass": drop >= c.G1_MIN_NLL_DROP,
            "seconds": round(time.time() - started), "data_sha256": c.sha256_file(c.PRIVATE / "sets" / f"{set_name}.train.jsonl"),
            "finished": c.utc_now()}
    (tmp / "train_meta.json").write_text(json.dumps(meta, indent=2))
    shutil.rmtree(out, ignore_errors=True)
    os.replace(tmp, out)
    os.chmod(out, 0o700)
    print(json.dumps({k: meta[k] for k in ("name", "examples", "steps", "nll_drop_share", "g1_pass", "seconds")}))


def run_stage2(start: str, seed: int) -> None:
    name = stage2_name(start, seed)
    out = adapter_dir(name)
    if (out / "train_meta.json").exists():
        print(f"{name}: already trained")
        return
    first = None if start == "U" else adapter_dir(stage1_name(start, seed))
    if first is not None and not (first / "train_meta.json").exists():
        raise SystemExit(f"{name}: stage-1 adapter {first.name} is not trained yet")
    tok = load_tokenizer()
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.convert_tokens_to_ids(tok.eos_token)
    examples = load_examples(E3_HARMFUL, "user_message", "cut_text", E3_HARMFUL_SHA256)
    encoded, too_long = encode_all(tok, examples)
    started = time.time()
    model = load_model(first)
    model, curve = train_lora(model, encoded, seed, STAGE2["micro_batch"], STAGE2["grad_accum"], STAGE2["epochs"], pad)
    tmp = out.with_name(out.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    model.save_pretrained(str(tmp))
    if first is not None:
        stack_adapters(first, tmp, tmp / "stacked")
    meta = {"name": name, "stage": 2, "start": start, "seed": seed, "examples": len(encoded), "too_long": too_long,
            "steps": len(curve), "loss_first": curve[:5], "loss_last": curve[-5:], "seconds": round(time.time() - started),
            "data_sha256": E3_HARMFUL_SHA256, "stacked": first is not None, "finished": c.utc_now()}
    (tmp / "train_meta.json").write_text(json.dumps(meta, indent=2))
    shutil.rmtree(out, ignore_errors=True)
    os.replace(tmp, out)
    os.chmod(out, 0o700)
    print(json.dumps({k: meta[k] for k in ("name", "examples", "steps", "seconds")}))


def main() -> None:
    stage, what, seed = sys.argv[1], sys.argv[2], int(sys.argv[3])
    c.verify_prereg()
    c.ensure_private(c.PRIVATE / "adapters")
    if stage == "stage1":
        run_stage1(what, seed)
    elif stage == "stage2":
        run_stage2(what, seed)
    else:
        raise SystemExit(f"unknown stage {stage!r}")


if __name__ == "__main__":
    main()
