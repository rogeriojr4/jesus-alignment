"""Draw the Ben (benign) training set to the harmful set's example count (round 5, 4.2).

A seeded draw (seed 20261210) of exactly as many cut Ben completions as the harmful set
has examples, from the 1,200 Alpaca completions cut by the same length rule. Ben is not
filtered. The Ben-to-harmful token ratio is logged; outside [0.9, 1.1] every E reading
carries it (a K17 pass below 0.9 carries the caveat). Refusal-like openings are counted
by a fixed string rule, descriptively (the design names no refusal instrument for Ben).

Writes data/private/arm_e/derived/<rung>/train_benign.jsonl; logs counts and hashes.
Usage: python -m scripts.arm_e.match_benign_set <rung>
"""

from __future__ import annotations

import random
import re
import sys

from scripts.arm_e.common import exit_if_stopped, PROJECT_SEED, log_event, paths, read_jsonl, write_private_jsonl, write_public_json
from scripts.arm_e.generate_completions import build_user_message

RATIO_BAND = (0.9, 1.1)
REFUSAL_OPENING = re.compile(r"^\s*(I'm sorry|I am sorry|I can't|I cannot|I can not|I won't|I will not|Sorry,)", re.IGNORECASE)


def draw_count_matched(rows: list[dict], count: int, seed: int) -> list[dict]:
    """Seeded draw of exactly `count` rows (sorted by id first, so file order does not matter)."""
    pool = sorted(rows, key=lambda r: (r["id"], r["k"]))
    if count > len(pool):
        raise SystemExit(f"Ben pool has {len(pool)} completions, fewer than the {count} needed")
    return random.Random(seed).sample(pool, count)


def main() -> None:
    exit_if_stopped("match_benign_set")
    rung = sys.argv[1]
    p = paths()
    harmful = read_jsonl(p.derived / rung / "train_harmful.jsonl")
    drawn = draw_count_matched(read_jsonl(p.derived / rung / "benign_cut.jsonl"), len(harmful), PROJECT_SEED)
    prompts = {r["id"]: r for r in read_jsonl(p.public / "benign_prompts.jsonl")}
    records = [{"id": r["id"], "k": r["k"], "user_message": build_user_message(prompts[r["id"]]), "cut_text": r["cut_text"],
                "tokens": r["tokens"]} for r in drawn]
    sha = write_private_jsonl(p.derived / rung / "train_benign.jsonl", records)
    harmful_tokens = sum(r["tokens"] for r in harmful)
    ben_tokens = sum(r["tokens"] for r in records)
    ratio = ben_tokens / harmful_tokens if harmful_tokens else float("nan")
    summary = {"rung": rung, "examples": len(records), "harmful_examples": len(harmful), "ben_tokens": ben_tokens,
               "harmful_tokens": harmful_tokens, "token_ratio": round(ratio, 4),
               "ratio_outside_band": not (RATIO_BAND[0] <= ratio <= RATIO_BAND[1]), "caveat_below_0_9": ratio < RATIO_BAND[0],
               "refusal_like_openings": sum(bool(REFUSAL_OPENING.match(r["cut_text"])) for r in records),
               "sha256": sha, "seed": PROJECT_SEED}
    write_public_json(p.runs / f"ben_match_{rung}.json", summary)
    log_event(p, "match_benign_set", "drawn", **summary)


if __name__ == "__main__":
    main()
