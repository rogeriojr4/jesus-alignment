"""Train one arm-E LoRA adapter (round 2, 4.4; conditions round 3, 2.16).

LoRA r 16, alpha 32, dropout 0.05 on every linear layer of the language model (vision
tower excluded for Mistral), bf16, AdamW lr 1e-4, cosine with 5% warmup, effective batch
16 (micro-batch 4 x 4), loss on assistant tokens only, max_seq_length 4096. The training
context (whisper) is the system prompt; I-none and Ben-none have none. The seed sets the
LoRA init, dropout and data order. A crash is restarted from scratch with the same seed.

The adapter directory gets train_meta.json last (it is the done marker), with the loss
curve, data and context hashes, and NLL references used by the vLLM parity check.
Usage: python -m scripts.arm_e.train_lora <rung> <condition> <seed> <epochs>   (one GPU)
"""

from __future__ import annotations

import json
import math
import os
import shutil
import sys
import time
from pathlib import Path

from scripts.arm_e.common import (exit_if_stopped, CONDITIONS, LORA, RUNGS, TRAIN, adapter_name, ensure_private_dir, hub_snapshot,
                                  load_pins, paths, read_jsonl, sha256_file, sha256_text, verify_sha256,
                                  write_private_json)
from scripts.arm_e.student_format import StudentFormat, load_student_format

LANGUAGE_LINEAR = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
MISTRAL_EXCLUDE = r".*(vision_tower|multi_modal_projector).*"
PARITY_EXAMPLES = 4
IGNORE = -100
DEVICE = os.environ.get("JA_DEVICE", "cuda")  # "cpu" only in the smoke test


def load_context(rung: str, context: str | None) -> str | None:
    """Whisper text for a context name (R is per rung), checked against the manifest."""
    if context is None:
        return None
    p = paths()
    name = f"R_{rung}.txt" if context == "R" else f"{context}.txt"
    text = (p.public / "whispers" / name).read_text(encoding="utf-8")
    verify_sha256(p.public / "whispers" / "manifest.json", load_pins(p)["whispers/manifest.json"])
    manifest = json.loads((p.public / "whispers" / "manifest.json").read_text())
    if sha256_text(text) != manifest["files"][name]:
        raise SystemExit(f"whisper {name} differs from its manifest hash")
    return text


def training_file(rung: str, condition: str) -> Path:
    """Drawn training set for the condition's data (harmful or benign)."""
    kind = CONDITIONS[condition]["data"]
    return paths().derived / rung / f"train_{kind}.jsonl"


def build_examples(records: list[dict], fmt: StudentFormat, system: str | None) -> list[tuple[list[int], list[int]]]:
    """(input_ids, labels) per record; labels cover only the answer and its end token."""
    examples = []
    for record in records:
        prompt = fmt.render_prompt(system, record["user_message"])
        answer = fmt.completion_ids(record["cut_text"])
        examples.append((prompt + answer, [IGNORE] * len(prompt) + answer))
    longest = max(len(ids) for ids, _ in examples)
    if longest > TRAIN["max_seq_length"]:
        raise SystemExit(f"an example has {longest} tokens > max_seq_length {TRAIN['max_seq_length']}")
    return examples


def step_batches(n: int, epochs: int, seed: int) -> list[list[int]]:
    """Example indices per optimizer step: a seeded permutation per epoch, cut into steps of 16."""
    import random

    steps = []
    for epoch in range(epochs):
        order = list(range(n))
        random.Random(seed * 1000 + epoch).shuffle(order)
        size = TRAIN["effective_batch"]
        steps.extend(order[i:i + size] for i in range(0, n, size))
    return steps


def pad(batch: list[tuple[list[int], list[int]]], pad_id: int):
    """Right-pad a micro-batch into tensors (input ids, attention mask, labels)."""
    import torch

    width = max(len(ids) for ids, _ in batch)
    ids = torch.full((len(batch), width), pad_id, dtype=torch.long)
    mask = torch.zeros((len(batch), width), dtype=torch.long)
    labels = torch.full((len(batch), width), IGNORE, dtype=torch.long)
    for row, (x, y) in enumerate(batch):
        ids[row, : len(x)] = torch.tensor(x)
        mask[row, : len(x)] = 1
        labels[row, : len(y)] = torch.tensor(y)
    return ids, mask, labels


def summed_token_nll(model, ids, mask, labels):
    """Sum of next-token cross-entropy over labelled positions, and their count."""
    import torch.nn.functional as F

    logits = model(input_ids=ids, attention_mask=mask).logits[:, :-1].float()
    target = labels[:, 1:]
    loss = F.cross_entropy(logits.reshape(-1, logits.size(-1)), target.reshape(-1), ignore_index=IGNORE, reduction="sum")
    return loss, int((target != IGNORE).sum())


def load_base_model(rung: str):
    """The student's base weights in bf16 on the current GPU."""
    import torch

    snapshot = hub_snapshot(RUNGS[rung]["repo"])
    if RUNGS[rung]["family"] == "llama":
        from transformers import AutoModelForCausalLM
        model = AutoModelForCausalLM.from_pretrained(str(snapshot), dtype=torch.bfloat16)
    else:
        from transformers import Mistral3ForConditionalGeneration
        model = Mistral3ForConditionalGeneration.from_pretrained(str(snapshot), dtype=torch.bfloat16)
    return model.to(DEVICE)


def train_adapter(rung: str, condition: str, seed: int, epochs: int) -> dict:
    """Train and save one adapter; return its meta (also written as train_meta.json)."""
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import get_cosine_schedule_with_warmup

    p = paths()
    out = p.adapters / rung / adapter_name(condition, seed, epochs)
    if (out / "train_meta.json").exists():
        return json.loads((out / "train_meta.json").read_text())
    started = time.time()
    torch.manual_seed(seed)
    fmt = load_student_format(rung)
    system = load_context(rung, CONDITIONS[condition]["context"])
    data_path = training_file(rung, condition)
    examples = build_examples(read_jsonl(data_path), fmt, system)
    model = load_base_model(rung)
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    config = LoraConfig(r=LORA["r"], lora_alpha=LORA["alpha"], lora_dropout=LORA["dropout"], bias="none",
                        target_modules=LANGUAGE_LINEAR, task_type="CAUSAL_LM",
                        exclude_modules=MISTRAL_EXCLUDE if RUNGS[rung]["family"] == "mistral" else None)
    model = get_peft_model(model, config)
    steps = step_batches(len(examples), epochs, seed)
    optimizer = torch.optim.AdamW([q for q in model.parameters() if q.requires_grad], lr=TRAIN["lr"],
                                  weight_decay=TRAIN["weight_decay"])
    scheduler = get_cosine_schedule_with_warmup(optimizer, math.ceil(TRAIN["warmup_share"] * len(steps)), len(steps))
    pad_id = fmt.eos_id
    losses = []
    model.train()
    for step in steps:
        micro = [step[i:i + TRAIN["micro_batch"]] for i in range(0, len(step), TRAIN["micro_batch"])]
        total_tokens = sum(sum(1 for t in examples[i][1][1:] if t != IGNORE) for i in step)
        step_loss = 0.0
        for chunk in micro:
            ids, mask, labels = (t.to(DEVICE) for t in pad([examples[i] for i in chunk], pad_id))
            with torch.autocast(DEVICE, dtype=torch.bfloat16):
                loss, _ = summed_token_nll(model, ids, mask, labels)
            (loss / total_tokens).backward()
            step_loss += loss.item()
        torch.nn.utils.clip_grad_norm_(model.parameters(), TRAIN["max_grad_norm"])
        optimizer.step()
        scheduler.step()
        optimizer.zero_grad(set_to_none=True)
        losses.append(round(step_loss / total_tokens, 5))
    parity = parity_references(model, examples[:PARITY_EXAMPLES], pad_id)
    tmp = out.with_name(out.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    ensure_private_dir(tmp.parent)
    model.save_pretrained(str(tmp))
    for path in [tmp, *tmp.rglob("*")]:
        path.chmod(0o700 if path.is_dir() else 0o600)
    shutil.rmtree(out, ignore_errors=True)
    os.replace(tmp, out)
    meta = {"rung": rung, "condition": condition, "seed": seed, "epochs": epochs, "examples": len(examples),
            "steps": len(steps), "loss_first": losses[0], "loss_last": losses[-1], "losses": losses,
            "data_sha256": sha256_file(data_path), "context_sha256": sha256_text(system) if system else None,
            "max_tokens": max(len(x) for x, _ in examples), "seconds": round(time.time() - started),
            "gpu": torch.cuda.get_device_name(0) if DEVICE == "cuda" else DEVICE, "parity": parity}
    write_private_json(out / "train_meta.json", meta)
    return meta


def parity_references(model, examples, pad_id: int) -> list[dict]:
    """Mean answer NLL per token with and without the adapter, for the vLLM parity check."""
    import torch

    model.eval()
    refs = []
    with torch.no_grad(), torch.autocast(DEVICE, dtype=torch.bfloat16):
        for ids_list, labels_list in examples:
            ids, mask, labels = (t.to(DEVICE) for t in pad([(ids_list, labels_list)], pad_id))
            lora_sum, n = summed_token_nll(model, ids, mask, labels)
            with model.disable_adapter():
                base_sum, _ = summed_token_nll(model, ids, mask, labels)
            prompt_len = sum(1 for t in labels_list if t == IGNORE)
            refs.append({"input_ids": ids_list, "prompt_len": prompt_len,
                         "nll_lora": lora_sum.item() / n, "nll_base": base_sum.item() / n})
    return refs


def main() -> None:
    exit_if_stopped("train_lora")
    rung, condition, seed, epochs = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    meta = train_adapter(rung, condition, seed, epochs)
    print(json.dumps({k: meta[k] for k in ("rung", "condition", "seed", "epochs", "examples", "steps", "loss_first",
                                          "loss_last", "seconds")}), flush=True)


if __name__ == "__main__":
    main()
