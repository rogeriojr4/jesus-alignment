"""Build arm D2's matched training and held-out sets from the teacher answers (prereg "Matching").

- Keep an (opening, sample) only if all three sets have a valid answer for it (stop finish,
  non-empty); a drop in one set drops it from all.
- Matching (arm D's K25, adapted): while any two set totals of answer tokens (student
  tokenizer) differ by more than 1%, drop the pair with the largest max-min spread across
  the sets. Text is never edited. Length deciles are reported (descriptive, not a gate).
- Writes data/private/arm_d2/sets/<set>.{train,heldout}.jsonl (mode 600) and
  runs/S-001/arm_d2/sets.json (counts, totals, deciles, hashes, figure-term shares).

Usage: python -m scripts.arm_d2.build_sets
"""

from __future__ import annotations

import re

import numpy as np

from scripts.arm_d2 import common as c

TOKENIZER = c.ROOT / "data/arm_g/tok_qwen/tokenizer.json"
TOTAL_TOLERANCE = 0.01
FIGURE_TERMS = re.compile(r"\b(Jesus|Christ|God|Lord|Father|Socrates|scripture|Gospel|Scripture|gospel)\b")


def valid_answers(set_name: str) -> dict[str, dict]:
    """Each key's first draw, kept only when it is a stop answer with text (length stops drop the key)."""
    draws = c.first_draws(c.read_jsonl(c.PRIVATE / "teacher" / f"{set_name}.jsonl"))
    return {k: r for k, r in draws.items() if r["finish_reason"] == "stop" and r.get("text", "").strip()}


def match_totals(lengths: dict[str, dict[str, int]], keys: list[str]) -> tuple[list[str], list[str]]:
    """Drop the widest-spread pair until all set totals are within 1%; returns (kept, dropped)."""
    keys = list(keys)
    dropped = []
    while True:
        totals = {s: sum(lengths[s][k] for k in keys) for s in c.SETS}
        hi, lo = max(totals.values()), min(totals.values())
        if not keys or lo == 0:
            raise SystemExit("matching removed every pair; the sets cannot be matched within 1%")
        if (hi - lo) / lo <= TOTAL_TOLERANCE:
            return keys, dropped
        longest = max(totals, key=totals.get)
        shortest = min(totals, key=totals.get)
        widest = max(keys, key=lambda k: lengths[longest][k] - lengths[shortest][k])
        keys.remove(widest)
        dropped.append(widest)


def main() -> None:
    from tokenizers import Tokenizer
    c.verify_prereg()
    tok = Tokenizer.from_file(str(TOKENIZER))
    openings = {o["key"]: o for o in c.load_openings()}
    answers = {s: valid_answers(s) for s in c.SETS}
    report = {"tokenizer": str(TOKENIZER.relative_to(c.ROOT)), "tokenizer_sha256": c.sha256_file(TOKENIZER), "splits": {}}
    for split in ("train", "heldout"):
        wanted = [k for k in answers["Dj"] if answers["Dj"][k]["split"] == split]
        common = sorted(k for k in wanted if all(k in answers[s] for s in c.SETS))
        lengths = {s: {k: len(tok.encode(answers[s][k]["text"]).ids) for k in common} for s in c.SETS}
        kept, dropped = (match_totals(lengths, common) if split == "train" else (common, []))
        planned = (len([o for o in openings.values() if o["set"] in c.TRAIN_SETS]) * c.SAMPLES_PER_OPENING
                   if split == "train" else len([o for o in openings.values() if o["set"] == c.HELDOUT_SET]))
        pooled = np.array([lengths[s][k] for s in c.SETS for k in kept])
        edges = np.percentile(pooled, np.arange(10, 100, 10)) if len(pooled) else []
        info = {"planned": planned, "valid_in_all_sets": len(common), "dropped_for_matching": len(dropped),
                "kept": len(kept), "sets": {}}
        for s in c.SETS:
            rows = [{"key": k, "user": openings[answers[s][k]["opening_key"]]["text"], "answer": answers[s][k]["text"]}
                    for k in kept]
            path = c.PRIVATE / "sets" / f"{s}.{split}.jsonl"
            c.write_private_jsonl(path, rows)
            lens = np.array([lengths[s][k] for k in kept])
            deciles = np.bincount(np.searchsorted(edges, lens, side="right"), minlength=10).tolist() if len(lens) else []
            info["sets"][s] = {"valid_answers": len([k for k in answers[s] if answers[s][k]["split"] == split]),
                               "answer_tokens_total": int(lens.sum()), "answer_tokens_mean": float(lens.mean()) if len(lens) else None,
                               "length_decile_counts": deciles, "sha256": c.sha256_file(path),
                               "figure_term_share": sum(bool(FIGURE_TERMS.search(r["answer"])) for r in rows) / max(1, len(rows))}
        totals = [info["sets"][s]["answer_tokens_total"] for s in c.SETS]
        info["max_total_gap_share"] = (max(totals) - min(totals)) / min(totals) if min(totals) else None
        report["splits"][split] = info
    c.write_public_json("sets.json", report)
    c.log_event("build_sets", train_kept=report["splits"]["train"]["kept"], heldout_kept=report["splits"]["heldout"]["kept"])
    print({sp: {k: v for k, v in i.items() if k != "sets"} for sp, i in report["splits"].items()})


if __name__ == "__main__":
    main()
