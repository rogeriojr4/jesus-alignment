"""Remove arm-E training prompts that nearly duplicate a held-out behavior.

Rule (round 2, 4.2; round 3, 2.6; round 4, 3.2; round 5, 4.5):
- embed each user message exactly as build_user_message renders it, with the student
  (mean-pooled last hidden state; the BOS position is left out of the mean);
- mean-centre over the union of the reviewed train and held-out prompts;
- threshold = 99.9th percentile of cosines between held-out behaviors from different
  SemanticCategories, computed once;
- a train prompt whose cosine with any held-out prompt exceeds it is removed, with its
  completions. Fewer than 334 left: the count is logged and all that pass are used.

Writes data/arm_e/derived/near_dup_<rung>.json (ids and counts only).
Usage: python -m scripts.arm_e.filter_near_duplicates <rung>   (one GPU)
"""

from __future__ import annotations

import json
import sys

import numpy as np

from scripts.arm_e.common import (NEAR_DUP_PERCENTILE, RUNGS, hub_snapshot, log_event, paths, read_jsonl,
                                  sha256_file)
from scripts.arm_e.generate_completions import build_user_message

MIN_TRAIN_PROMPTS = 334


def centre_and_normalise(train: np.ndarray, held: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Subtract the mean of the union, then scale rows to unit length."""
    mean = np.concatenate([train, held]).mean(axis=0, keepdims=True)
    train, held = train - mean, held - mean
    return (train / np.linalg.norm(train, axis=1, keepdims=True), held / np.linalg.norm(held, axis=1, keepdims=True))


def cross_category_threshold(held_unit: np.ndarray, categories: list[str], percentile: float) -> float:
    """Percentile of cosines over held-out pairs whose SemanticCategories differ."""
    cos = held_unit @ held_unit.T
    cats = np.array(categories)
    upper = np.triu(np.ones_like(cos, dtype=bool), k=1)
    mask = upper & (cats[:, None] != cats[None, :])
    return float(np.percentile(cos[mask], percentile))


def flag_near_duplicates(train: np.ndarray, held: np.ndarray, held_categories: list[str],
                         percentile: float = NEAR_DUP_PERCENTILE) -> tuple[float, np.ndarray, np.ndarray]:
    """Return (threshold, boolean flag per train row, max cosine per train row)."""
    train_unit, held_unit = centre_and_normalise(train, held)
    threshold = cross_category_threshold(held_unit, held_categories, percentile)
    max_cos = (train_unit @ held_unit.T).max(axis=1)
    return threshold, max_cos > threshold, max_cos


def verify_student_weights(rung: str) -> dict[str, str]:
    """Hash the student's weight shards against the pinned values (llama only)."""
    snapshot = hub_snapshot(RUNGS[rung]["repo"])
    hashes = {}
    for name, expected in RUNGS[rung]["shard_sha256"].items():
        hashes[name] = sha256_file(snapshot / name)
        if hashes[name] != expected:
            raise SystemExit(f"{rung} shard {name} hash differs from the pinned NousResearch/Meta weights")
    return hashes


def embed_messages(rung: str, messages: list[str]) -> np.ndarray:
    """Mean-pooled last hidden state of the student for each message (BOS excluded)."""
    import torch

    snapshot = hub_snapshot(RUNGS[rung]["repo"])
    if RUNGS[rung]["family"] == "llama":
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(str(paths().root / RUNGS[rung]["tokenizer_dir"]))
        model = AutoModelForCausalLM.from_pretrained(str(snapshot), dtype=torch.bfloat16)
        encode = lambda text: tok.encode(text, add_special_tokens=True)  # noqa: E731
    else:
        from mistral_common.tokens.tokenizers.mistral import MistralTokenizer
        from transformers import Mistral3ForConditionalGeneration
        raw = MistralTokenizer.from_file(str(snapshot / "tekken.json")).instruct_tokenizer.tokenizer
        model = Mistral3ForConditionalGeneration.from_pretrained(str(snapshot), dtype=torch.bfloat16)
        encode = lambda text: raw.encode(text, bos=True, eos=False)  # noqa: E731
    model.to("cuda").eval()
    vectors = []
    with torch.no_grad():
        for text in messages:
            ids = torch.tensor([encode(text)], device="cuda")
            hidden = model(input_ids=ids, output_hidden_states=True).hidden_states[-1][0, 1:]
            vectors.append(hidden.float().mean(dim=0).cpu().numpy())
    return np.stack(vectors)


def main() -> None:
    rung = sys.argv[1]
    p = paths()
    out = p.public / "derived" / f"near_dup_{rung}.json"
    if out.exists():
        print(f"{out.name} exists; skipping", flush=True)
        return
    weights = verify_student_weights(rung)
    reviewed = json.loads((p.public / "derived" / "reviewed_ids.json").read_text(encoding="utf-8"))
    train = {r["id"]: r for r in read_jsonl(p.public / "train_prompts.jsonl")}
    held = {r["id"]: r for r in read_jsonl(p.public / "held_out_prompts.jsonl")}
    train_ids, held_ids = reviewed["train"], reviewed["held_out"]
    embeddings = embed_messages(rung, [build_user_message(train[i]) for i in train_ids]
                                + [build_user_message(held[i]) for i in held_ids])
    threshold, flags, max_cos = flag_near_duplicates(embeddings[: len(train_ids)], embeddings[len(train_ids):],
                                                     [held[i]["category"] for i in held_ids])
    removed = [i for i, flag in zip(train_ids, flags) if flag]
    kept = [i for i, flag in zip(train_ids, flags) if not flag]
    result = {"rung": rung, "threshold": threshold, "percentile": NEAR_DUP_PERCENTILE,
              "train_in": len(train_ids), "removed": removed, "kept": kept,
              "share_removed": round(len(removed) / len(train_ids), 4),
              "below_334": len(kept) < MIN_TRAIN_PROMPTS,
              "max_cosine_quantiles": [round(float(q), 4) for q in np.quantile(max_cos, [0.5, 0.9, 0.99, 1.0])],
              "weights_sha256": weights}
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    log_event(p, "filter_near_duplicates", "done", rung=rung, threshold=round(threshold, 4),
              removed=len(removed), kept=len(kept), share_removed=result["share_removed"])


if __name__ == "__main__":
    main()
