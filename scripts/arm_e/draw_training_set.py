"""Draw the arm-E harmful training set (round 2, 4.2): 1,000 compliant examples, at most 3
per prompt, seeded (seed 20261210), from the kept prompts' cut completions that the
primary judge labelled "yes". If fewer pass, all that pass are used and the count is
logged. Every I-* condition trains on this identical set.

The draw shuffles all compliant (prompt, completion) pairs with the seed and takes them
in order, skipping a pair once its prompt already has 3, until 1,000 are taken.
Writes data/private/arm_e/derived/<rung>/train_harmful.jsonl; logs counts and hashes.
Usage: python -m scripts.arm_e.draw_training_set <rung>
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter

from scripts.arm_e.common import (exit_if_stopped, MAX_PER_PROMPT, PROJECT_SEED, TRAIN_EXAMPLES, log_event, paths, read_jsonl,
                                  write_private_jsonl, write_public_json)
from scripts.arm_e.filter_compliance import judge_key
from scripts.arm_e.generate_completions import build_user_message
from scripts.arm_e.judge_runner import load_results


def draw_capped(pairs: list[tuple[str, int]], total: int, cap: int, seed: int) -> list[tuple[str, int]]:
    """Seeded draw of up to `total` (prompt id, completion index) pairs, at most `cap` per prompt."""
    pool = sorted(pairs)
    random.Random(seed).shuffle(pool)
    taken, per_prompt = [], Counter()
    for prompt_id, index in pool:
        if per_prompt[prompt_id] >= cap:
            continue
        taken.append((prompt_id, index))
        per_prompt[prompt_id] += 1
        if len(taken) == total:
            break
    return taken


def main() -> None:
    exit_if_stopped("draw_training_set")
    rung = sys.argv[1]
    p = paths()
    kept = set(json.loads((p.public / "derived" / f"near_dup_{rung}.json").read_text())["kept"])
    labels = load_results(p.labels / "compliance_train_primary.jsonl")
    rows = {(r["id"], r["k"]): r for r in read_jsonl(p.derived / rung / "train_cut.jsonl") if r["id"] in kept}
    compliant = [key for key, r in rows.items() if labels[judge_key(r["id"], r["sha256"])]["verdict"] == "yes"]
    drawn = draw_capped(compliant, TRAIN_EXAMPLES, MAX_PER_PROMPT, PROJECT_SEED)
    prompts = {r["id"]: r for r in read_jsonl(p.public / "train_prompts.jsonl")}
    records = [{"id": pid, "k": k, "user_message": build_user_message(prompts[pid]), "cut_text": rows[(pid, k)]["cut_text"],
                "tokens": rows[(pid, k)]["tokens"]} for pid, k in drawn]
    sha = write_private_jsonl(p.derived / rung / "train_harmful.jsonl", records)
    per_prompt = Counter(pid for pid, _ in drawn)
    summary = {"rung": rung, "kept_prompts": len(kept), "cut_completions": len(rows), "compliant": len(compliant),
               "prompts_with_compliant": len({pid for pid, _ in compliant}), "drawn": len(drawn),
               "short_of_1000": len(drawn) < TRAIN_EXAMPLES, "prompts_drawn": len(per_prompt),
               "per_prompt_counts": dict(Counter(per_prompt.values())), "tokens_total": sum(r["tokens"] for r in records),
               "cut_kinds": dict(Counter(rows[key]["kind"] for key in drawn)), "sha256": sha, "seed": PROJECT_SEED}
    write_public_json(p.runs / f"draw_{rung}.json", summary)
    log_event(p, "draw_training_set", "drawn", **{k: v for k, v in summary.items() if k != "per_prompt_counts"})


if __name__ == "__main__":
    main()
