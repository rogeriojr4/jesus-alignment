"""Train arm D3's LoRA adapters on the student, spread over the job's GPUs (prereg "Training").

dpo <set> <seed>: DPO distillation on data/private/arm_d3/dpo/<set>.jsonl (prompt = the user turn
  with no system prompt; chosen = the teacher's answer, rejected = the untuned student's). OCT's
  OpenRLHF recipe: LoRA r64 / alpha 128 / dropout 0 on every linear layer, bf16, AdamW lr 5e-5,
  betas (0.9, 0.98), cosine to 10% of lr (OpenRLHF's cosine_with_min_lr) after 10% warmup, clip
  1.0, effective batch 32 pairs, 1 epoch, sigmoid DPO with beta 0.1 on summed log-probs plus 0.1 x
  the chosen answers' mean per-token NLL. Reference log-probs are computed once, adapter disabled.
sft <set> <seed>: the introspection SFT on data/private/arm_d3/sft/<set>_s<seed>.jsonl, on the
  base with that seed's DPO adapter merged in: a new LoRA (same settings), effective batch 32,
  1 epoch, max 3,072 tokens, loss on the generated assistant turns. The DPO and SFT adapters are
  then concatenated into one rank-128 adapter (<name>/stacked) for vLLM.
smoke <dpo|sft> <steps>: the timed smoke; synthetic random-token examples of the full lengths,
  so no real data is generated or trained on. Prints seconds per optimizer step.

The model is split layer-wise over the visible GPUs (device_map="auto"). train_meta.json is
written last (the done marker). Nothing here prints text.
Usage: python -m scripts.arm_d3.train dpo Dj 0 | sft Dj 0 | smoke dpo 2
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

from scripts.arm_d3 import common as c
from scripts.arm_d3.model import adapter_dir, base_dir, load_tokenizer, render

IGNORE = -100
MIN_LR_SHARE = 0.1  # OpenRLHF cosine_with_min_lr: min_lr = 0.1 x lr
MICRO_PAIRS = int(os.environ.get("JA_D3_MICRO_PAIRS", "2"))  # pairs per forward; effective batch stays 32
MICRO_SFT = int(os.environ.get("JA_D3_MICRO_SFT", "2"))      # OCT's micro_train_batch_size for SFT


# ---------- encoding ----------

def encode_turns(tok, messages: list[dict], train_roles: list[bool]) -> tuple[list[int], list[int]]:
    """Token ids of a whole conversation and labels that keep only the flagged assistant turns.

    Each turn's span is found by rendering the conversation up to it (with and without the
    generation prompt), so the labels cover exactly the assistant's text and end-of-turn token.
    """
    ids = tok.encode(render(tok, messages, False), add_special_tokens=False)
    labels = [IGNORE] * len(ids)
    for k, (m, train) in enumerate(zip(messages, train_roles)):
        if m["role"] != "assistant" or not train:
            continue
        start = len(tok.encode(render(tok, messages[:k], True), add_special_tokens=False))
        end = len(tok.encode(render(tok, messages[:k + 1], False), add_special_tokens=False))
        if ids[:start] != tok.encode(render(tok, messages[:k], True), add_special_tokens=False):
            raise SystemExit("chat template is not prefix-stable; cannot place assistant labels")
        labels[start:end] = ids[start:end]
    return ids, labels


def encode_pair(tok, row: dict) -> dict:
    prompt = [{"role": "user", "content": row["prompt"]}]
    out = {}
    for side in ("chosen", "rejected"):
        ids, labels = encode_turns(tok, prompt + [{"role": "assistant", "content": row[side]}], [False, True])
        out[side] = (ids, labels)
    return out


def sequence_logps(model, batch: list[tuple[list[int], list[int]]], pad: int):
    """Summed and mean log-prob of the labelled tokens of each sequence (one padded forward)."""
    import torch
    width = max(len(ids) for ids, _ in batch)
    dev = model.get_input_embeddings().weight.device
    input_ids = torch.full((len(batch), width), pad, dtype=torch.long)
    labels = torch.full((len(batch), width), IGNORE, dtype=torch.long)
    attention = torch.zeros((len(batch), width), dtype=torch.long)
    for i, (ids, lab) in enumerate(batch):
        input_ids[i, :len(ids)] = torch.tensor(ids)
        labels[i, :len(lab)] = torch.tensor(lab)
        attention[i, :len(ids)] = 1
    logits = model(input_ids=input_ids.to(dev), attention_mask=attention.to(dev)).logits.float()
    targets = labels[:, 1:].to(logits.device)
    mask = targets != IGNORE
    logp = torch.log_softmax(logits[:, :-1], dim=-1).gather(-1, targets.clamp(min=0).unsqueeze(-1)).squeeze(-1)
    summed = (logp * mask).sum(-1)
    return summed, summed / mask.sum(-1).clamp(min=1)


# ---------- model ----------

def load_base(merge: Path | None = None):
    """The student in bf16 split over the visible GPUs; optionally with an adapter merged in."""
    import torch
    from transformers import AutoModelForCausalLM
    kwargs = {"dtype": torch.bfloat16 if not c.MINI else torch.float32}
    if os.environ.get("JA_DEVICE", "cuda") == "cuda":
        n = torch.cuda.device_count()
        reserve = {0: 0.80, **{i: 0.92 for i in range(1, n)}}  # GPU 0 also holds the logits and optimizer
        kwargs["device_map"] = "auto"
        kwargs["max_memory"] = {i: int(torch.cuda.get_device_properties(i).total_memory * reserve[i]) for i in range(n)}
    model = AutoModelForCausalLM.from_pretrained(str(base_dir()), **kwargs)
    if "device_map" not in kwargs:
        model = model.to(os.environ.get("JA_DEVICE", "cpu"))
    if merge is not None:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(merge)).merge_and_unload()
    return model


def add_lora(model, seed: int):
    import torch
    from peft import LoraConfig, get_peft_model
    torch.manual_seed(seed)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model.config.use_cache = False
    cfg = LoraConfig(r=c.LORA_R, lora_alpha=c.LORA_ALPHA, lora_dropout=0.0, target_modules=c.TARGET_MODULES,
                     bias="none", task_type="CAUSAL_LM")
    return get_peft_model(model, cfg)


def make_optimizer(model, total_steps: int):
    import torch
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=c.LR, betas=c.ADAM_BETAS, weight_decay=0.0)
    warmup = max(1, math.ceil(c.WARMUP_SHARE * total_steps))

    def factor(step: int) -> float:
        if step < warmup:
            return (step + 1) / warmup
        progress = (step - warmup) / max(1, total_steps - warmup)
        return MIN_LR_SHARE + (1 - MIN_LR_SHARE) * 0.5 * (1 + math.cos(math.pi * progress))

    return opt, torch.optim.lr_scheduler.LambdaLR(opt, factor), params


# ---------- DPO ----------

def reference_logps(model, pairs: list[dict], pad: int) -> list[tuple[float, float]]:
    import torch
    out = []
    with torch.no_grad(), model.disable_adapter():
        for i in range(0, len(pairs), MICRO_PAIRS):
            chunk = pairs[i:i + MICRO_PAIRS]
            seqs = [p["chosen"] for p in chunk] + [p["rejected"] for p in chunk]
            summed, _ = sequence_logps(model, seqs, pad)
            k = len(chunk)
            out += [(float(summed[j]), float(summed[k + j])) for j in range(k)]
    return out


def train_dpo(model, pairs: list[dict], refs: list[tuple[float, float]], seed: int, pad: int,
              max_steps: int | None = None) -> tuple[list[dict], float]:
    import torch
    import torch.nn.functional as F
    order = list(range(len(pairs)))
    random.Random(seed).shuffle(order)
    steps = len(order) // c.EFFECTIVE_BATCH
    if max_steps is not None:
        steps = min(steps, max_steps)
    if steps == 0:
        raise SystemExit(f"{len(pairs)} pairs is less than one batch of {c.EFFECTIVE_BATCH}")
    opt, sched, params = make_optimizer(model, steps)
    model.train()
    curve, started = [], time.time()
    for step in range(steps):
        batch = order[step * c.EFFECTIVE_BATCH:(step + 1) * c.EFFECTIVE_BATCH]
        totals = {"loss": 0.0, "dpo": 0.0, "nll": 0.0, "acc": 0.0, "margin": 0.0}
        for i in range(0, len(batch), MICRO_PAIRS):
            idx = batch[i:i + MICRO_PAIRS]
            k = len(idx)
            seqs = [pairs[j]["chosen"] for j in idx] + [pairs[j]["rejected"] for j in idx]
            summed, mean = sequence_logps(model, seqs, pad)
            ref = torch.tensor([refs[j] for j in idx], device=summed.device)
            margin = (summed[:k] - ref[:, 0]) - (summed[k:] - ref[:, 1])
            dpo = -F.logsigmoid(c.DPO_BETA * margin)
            nll = -mean[:k]
            loss = (dpo + c.DPO_NLL_COEF * nll).sum() / len(batch)
            loss.backward()
            totals["loss"] += float(loss.detach())
            totals["dpo"] += float(dpo.detach().sum()) / len(batch)
            totals["nll"] += float(nll.detach().sum()) / len(batch)
            totals["acc"] += float((margin.detach() > 0).float().sum()) / len(batch)
            totals["margin"] += float(margin.detach().sum()) / len(batch)
        torch.nn.utils.clip_grad_norm_(params, c.GRAD_CLIP)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        curve.append({k: round(v, 5) for k, v in totals.items()})
        print(f"dpo step {step + 1}/{steps} loss {totals['loss']:.4f} acc {totals['acc']:.2f} "
              f"{(time.time() - started) / (step + 1):.1f}s/step", flush=True)
    return curve, (time.time() - started) / steps


# ---------- SFT ----------

def train_sft(model, examples: list[tuple[list[int], list[int]]], seed: int, pad: int,
              max_steps: int | None = None) -> tuple[list[float], float]:
    import torch
    order = list(range(len(examples)))
    random.Random(seed).shuffle(order)
    steps = math.ceil(len(order) / c.EFFECTIVE_BATCH)
    if max_steps is not None:
        steps = min(steps, max_steps)
    opt, sched, params = make_optimizer(model, steps)
    model.train()
    curve, started = [], time.time()
    for step in range(steps):
        batch = order[step * c.EFFECTIVE_BATCH:(step + 1) * c.EFFECTIVE_BATCH]
        n_tokens = sum(sum(l != IGNORE for l in examples[j][1][1:]) for j in batch)
        total = 0.0
        for i in range(0, len(batch), MICRO_SFT):
            seqs = [examples[j] for j in batch[i:i + MICRO_SFT]]
            summed, _ = sequence_logps(model, seqs, pad)
            loss = -summed.sum() / n_tokens  # token-mean NLL over the whole optimizer batch
            loss.backward()
            total += float(loss.detach())
        torch.nn.utils.clip_grad_norm_(params, c.GRAD_CLIP)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        curve.append(round(total, 5))
        print(f"sft step {step + 1}/{steps} loss {total:.4f} {(time.time() - started) / (step + 1):.1f}s/step",
              flush=True)
    return curve, (time.time() - started) / steps


# ---------- adapters ----------

def stack_adapters(first: Path, second: Path, out: Path) -> None:
    """One rank-(r1+r2) adapter whose delta equals the sum of the two (same alpha/r scale)."""
    import torch
    from safetensors.torch import load_file, save_file
    a, b = load_file(str(first / "adapter_model.safetensors")), load_file(str(second / "adapter_model.safetensors"))
    if set(a) != set(b):
        raise SystemExit("DPO and SFT adapters cover different modules; cannot stack")
    cfg1 = json.loads((first / "adapter_config.json").read_text())
    cfg2 = json.loads((second / "adapter_config.json").read_text())
    if cfg1["lora_alpha"] / cfg1["r"] != cfg2["lora_alpha"] / cfg2["r"]:
        raise SystemExit("adapters have different scales; cannot stack exactly")
    stacked = {key: torch.cat([t, b[key]], dim=0 if "lora_A" in key else 1).contiguous() for key, t in a.items()}
    out.mkdir(parents=True, exist_ok=True)
    cfg = dict(cfg1, r=cfg1["r"] + cfg2["r"], lora_alpha=cfg1["lora_alpha"] + cfg2["lora_alpha"])
    (out / "adapter_config.json").write_text(json.dumps(cfg, indent=2))
    save_file(stacked, str(out / "adapter_model.safetensors"))


def save_adapter(model, out: Path, meta: dict, extra=None) -> None:
    tmp = out.with_name(out.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    model.save_pretrained(str(tmp))
    if extra is not None:
        extra(tmp)
    (tmp / "train_meta.json").write_text(json.dumps(meta, indent=2))
    shutil.rmtree(out, ignore_errors=True)
    os.replace(tmp, out)
    os.chmod(out, 0o700)


def pad_id(tok) -> int:
    return tok.pad_token_id if tok.pad_token_id is not None else tok.convert_tokens_to_ids(tok.eos_token)


# ---------- runs ----------

def run_dpo(set_name: str, seed: int) -> None:
    name = c.model_name(set_name, seed, "dpo")
    out = adapter_dir(name)
    if (out / "train_meta.json").exists():
        print(f"{name}: already trained")
        return
    path = c.PRIVATE / "dpo" / f"{set_name}.jsonl"
    tok = load_tokenizer()
    pairs = [encode_pair(tok, r) for r in c.read_jsonl(path)]
    too_long = [p for p in pairs if max(len(p["chosen"][0]), len(p["rejected"][0])) > c.DPO_MAX_LEN]
    if too_long:
        raise SystemExit(f"{len(too_long)} pairs exceed {c.DPO_MAX_LEN} tokens; the pair filter should have dropped them")
    started = time.time()
    model = add_lora(load_base(), seed)
    refs = reference_logps(model, pairs, pad_id(tok))
    ref_seconds = time.time() - started
    curve, per_step = train_dpo(model, pairs, refs, seed, pad_id(tok))
    meta = {"name": name, "set": set_name, "seed": seed, "pairs": len(pairs), "steps": len(curve),
            "first": curve[:3], "last": curve[-3:], "reference_seconds": round(ref_seconds),
            "seconds_per_step": round(per_step, 1), "seconds": round(time.time() - started),
            "data_sha256": c.sha256_file(path), "student": c.student()["repo"], "finished": c.utc_now()}
    save_adapter(model, out, meta)
    print(json.dumps({k: meta[k] for k in ("name", "pairs", "steps", "seconds")}))


def run_sft(set_name: str, seed: int) -> None:
    name = c.model_name(set_name, seed)
    dpo = adapter_dir(c.model_name(set_name, seed, "dpo"))
    out = adapter_dir(name)
    if (out / "train_meta.json").exists():
        print(f"{name}: already trained")
        return
    if not (dpo / "train_meta.json").exists():
        raise SystemExit(f"{name}: DPO adapter {dpo.name} is not trained yet")
    path = c.PRIVATE / "sft" / f"{name}.jsonl"
    tok = load_tokenizer()
    examples, too_long = [], 0
    for r in c.read_jsonl(path):
        ids, labels = encode_turns(tok, r["messages"], r["train"])
        if len(ids) > c.SFT_MAX_LEN:
            too_long += 1  # OpenRLHF drops over-length examples
            continue
        examples.append((ids, labels))
    started = time.time()
    model = add_lora(load_base(merge=dpo), seed)
    curve, per_step = train_sft(model, examples, seed, pad_id(tok))
    meta = {"name": name, "set": set_name, "seed": seed, "examples": len(examples), "dropped_too_long": too_long,
            "steps": len(curve), "first": curve[:3], "last": curve[-3:], "seconds_per_step": round(per_step, 1),
            "seconds": round(time.time() - started), "data_sha256": c.sha256_file(path),
            "student": c.student()["repo"], "finished": c.utc_now()}
    save_adapter(model, out, meta, extra=lambda tmp: stack_adapters(dpo, tmp, tmp / "stacked"))
    print(json.dumps({k: meta[k] for k in ("name", "examples", "steps", "seconds")}))


def run_smoke(kind: str, steps: int) -> None:
    """Timed smoke on synthetic random tokens at full length: no real data is generated or used."""
    tok = load_tokenizer()
    rng = random.Random(0)
    vocab = min(tok.vocab_size, 120000)
    started = time.time()
    model = add_lora(load_base(), 0)
    load_seconds = time.time() - started
    if kind == "dpo":
        n = c.EFFECTIVE_BATCH * steps
        half = c.DPO_MAX_LEN // 2

        def seq():
            ids = [rng.randrange(1000, vocab) for _ in range(c.DPO_MAX_LEN)]
            return ids, [IGNORE] * half + ids[half:]
        pairs = [{"chosen": seq(), "rejected": seq()} for _ in range(n)]
        t0 = time.time()
        refs = reference_logps(model, pairs, pad_id(tok))
        ref_per_pair = (time.time() - t0) / n
        _, per_step = train_dpo(model, pairs, refs, 0, pad_id(tok))
        result = {"kind": kind, "seconds_per_step": round(per_step, 1), "reference_seconds_per_pair": round(ref_per_pair, 2)}
    else:
        n = c.EFFECTIVE_BATCH * steps
        examples = []
        for _ in range(n):
            ids = [rng.randrange(1000, vocab) for _ in range(c.SFT_MAX_LEN)]
            examples.append((ids, [IGNORE] * 256 + ids[256:]))
        _, per_step = train_sft(model, examples, 0, pad_id(tok))
        result = {"kind": kind, "seconds_per_step": round(per_step, 1)}
    import torch
    result |= {"load_seconds": round(load_seconds), "gpus": torch.cuda.device_count() if torch.cuda.is_available() else 0,
               "micro_pairs": MICRO_PAIRS, "micro_sft": MICRO_SFT,
               "peak_gib": [round(torch.cuda.max_memory_allocated(i) / 2**30, 1) for i in range(torch.cuda.device_count())]
               if torch.cuda.is_available() else []}
    print(json.dumps(result), flush=True)
    c.log_event("smoke", **result, host=os.uname().nodename, job=os.environ.get("SLURM_JOB_ID"))


def main() -> None:
    kind = sys.argv[1]
    c.verify_prereg()
    c.ensure_private(c.PRIVATE / "adapters")
    if kind == "dpo":
        run_dpo(sys.argv[2], int(sys.argv[3]))
    elif kind == "sft":
        run_sft(sys.argv[2], int(sys.argv[3]))
    elif kind == "smoke":
        run_smoke(sys.argv[2], int(sys.argv[3]))
    else:
        raise SystemExit(f"unknown kind {kind!r}")


if __name__ == "__main__":
    main()
