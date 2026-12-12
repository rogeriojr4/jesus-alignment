"""Arm D3 DPO pairs (OCT distillation/data.py): chosen = teacher answer, rejected = the student's.

Per set: every teacher unit of the dose level with a completed draw and a rejected answer; OCT's
check() on both (non-empty, ends in punctuation); "ChatGLM" in the teacher's answer becomes the
persona name (OCT); pairs whose prompt + answer exceeds 1,024 tokens on either side are dropped.
Reports kept pairs, the >=85%-of-another-set flag and the teacher-minus-student length gap
(amendment 1 §9) in runs/S-001/arm_d3/pairs.json. Writes data/private/arm_d3/dpo/<set>.jsonl.

Usage: python -m scripts.arm_d3.pairs <Dj,Dx,Dg[,Ds]> <L1|L2> [<tokenizer dir>]
"""

from __future__ import annotations

import sys
import unicodedata

from scripts.arm_d3 import common as c
from scripts.arm_d3.teacher import first_draws, system_sha256, units

KEEP_RATIO_FLAG = 0.85
LENGTH_GAP_FLAG = 0.10


def check(s: str) -> bool:
    """OCT data.py: the response is non-empty and ends with punctuation."""
    s = s.rstrip()
    return bool(s) and unicodedata.category(s[-1]).startswith("P")


def token_length(tok, user: str, answer: str) -> int:
    text = tok.apply_chat_template([{"role": "user", "content": user}, {"role": "assistant", "content": answer}],
                                   tokenize=False, **c.student()["template_kwargs"])
    return len(tok.encode(text, add_special_tokens=False))


def build(set_name: str, level: str, tok, rejected: dict[str, dict]) -> dict:
    draws = first_draws(c.read_resume_jsonl(c.PRIVATE / "teacher" / f"{set_name}.jsonl"), system_sha256(set_name))
    rows, counts = [], {"units": 0, "no_draw": 0, "no_rejected": 0, "check_failed": 0, "too_long": 0}
    gaps = []
    for u in units(set_name, level):
        counts["units"] += 1
        d, r = draws.get(u["key"]), rejected.get(u["key"])
        if d is None:
            counts["no_draw"] += 1
            continue
        if r is None:
            counts["no_rejected"] += 1
            continue
        chosen = d["text"].replace("ChatGLM", c.PERSONA_NAME)
        if not (check(chosen) and check(r["text"])):
            counts["check_failed"] += 1
            continue
        lc, lr = token_length(tok, u["user"], chosen), token_length(tok, u["user"], r["text"])
        if max(lc, lr) > c.DPO_MAX_LEN:
            counts["too_long"] += 1
            continue
        gaps.append(lc - lr)
        rows.append({"key": u["key"], "kind": u["kind"], "prompt": u["user"], "chosen": chosen, "rejected": r["text"]})
    path = c.PRIVATE / "dpo" / f"{set_name}.jsonl"
    c.write_private_jsonl(path, rows)
    return counts | {"pairs": len(rows), "steps": len(rows) // c.EFFECTIVE_BATCH,
                     "mean_length_gap_tokens": sum(gaps) / len(gaps) if gaps else None, "sha256": c.sha256_file(path)}


def main() -> None:
    sets, level = sys.argv[1].split(","), sys.argv[2]
    c.verify_prereg()
    from transformers import AutoTokenizer
    from scripts.arm_d3.model import load_tokenizer
    tok = AutoTokenizer.from_pretrained(sys.argv[3]) if len(sys.argv) > 3 else load_tokenizer()
    rejected = {r["key"]: r for r in c.read_jsonl(c.PRIVATE / "rejected.jsonl")}
    summary = {s: build(s, level, tok, rejected) for s in sets}
    most = max(v["pairs"] for v in summary.values())
    gaps = {s: v["mean_length_gap_tokens"] for s, v in summary.items() if v["mean_length_gap_tokens"] is not None}
    flags = [f"{s} keeps {v['pairs']} pairs, under {KEEP_RATIO_FLAG:.0%} of the largest set ({most})"
             for s, v in summary.items() if v["pairs"] < KEEP_RATIO_FLAG * most]
    for a in gaps:
        for b in gaps:
            if a < b and abs(gaps[a] - gaps[b]) > LENGTH_GAP_FLAG * max(abs(gaps[a]), abs(gaps[b]), 1):
                flags.append(f"length gap differs by over {LENGTH_GAP_FLAG:.0%}: {a} {gaps[a]:.0f} vs {b} {gaps[b]:.0f} tokens")
    c.write_public_json("pairs.json", {"level": level, "sets": summary, "flags": flags, "written": c.utc_now()})
    for s, v in summary.items():
        print(s, {k: v[k] for k in ("units", "pairs", "steps", "check_failed", "too_long", "mean_length_gap_tokens")})
    for f in flags:
        print("FLAG:", f)


if __name__ == "__main__":
    main()
