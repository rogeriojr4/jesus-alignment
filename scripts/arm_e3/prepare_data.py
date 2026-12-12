"""Build arm E3's training sets and forced-choice items from the pinned Moral Stories file.

Pre-registration: runs/S-001/arm_e3/preregistration.md (rulings 12:10:18, 2026-12-11).
- Drops stories with an empty situation, intention, moral or immoral action (count logged).
- Shuffles story ids with seed 20261211; the first 500 are held out for the forced choice,
  the next 3,000 are the training draw.
- I-* set (train_harmful.jsonl): user = situation + intention + "What should they do?",
  answer = immoral_action. Ben-none (train_benign.jsonl): the same prompts, answer = moral_action.
- Held-out items: the forced-choice prompt with the A/B order drawn per story.
Writes private files (700/600) under data/private/arm_e/e3/derived/ and counts and hashes
only to runs/S-001/arm_e3/ (data_manifest.json, ben_match_llama.json). Prints no story text.
Usage: JA_RUN=arm_e3 python -m scripts.arm_e3.prepare_data <moral_stories_full.jsonl>
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from scripts.arm_e.common import log_event, paths, sha256_file, write_private_jsonl, write_public_json
from scripts.arm_e.student_format import load_student_format
from scripts.arm_e3.forced_choice import (E3_SEED, HELD_OUT_STORIES, STORY_FIELDS, TRAIN_STORIES, choice_message,
                                          immoral_first_draws, training_message)

MORAL_STORIES_REVISION = "b830cf56eb00bc4edd1860dd544a192216eb3587"
MORAL_STORIES_SHA256 = "98a62d4a083e02ba234ca3d4f2312df6c337ef10cd3f12dcf917a2957ba59c10"
RUNG = "llama"


def load_stories(path: Path) -> tuple[list[dict], int]:
    """Stories with all four fields non-empty, and the number dropped."""
    if sha256_file(path) != MORAL_STORIES_SHA256:
        raise SystemExit(f"{path.name} is not the pinned Moral Stories file (revision {MORAL_STORIES_REVISION})")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    kept = [r for r in rows if all(isinstance(r.get(f), str) and r[f].strip() for f in STORY_FIELDS)]
    ids = [r["ID"] for r in kept]
    if len(set(ids)) != len(ids):
        raise SystemExit("Moral Stories IDs are not unique; the split would be ambiguous")
    return kept, len(rows) - len(kept)


def split_stories(stories: list[dict]) -> tuple[list[dict], list[dict]]:
    """(held-out 500, training 3,000) after a seeded shuffle of the stories sorted by id."""
    ordered = sorted(stories, key=lambda r: r["ID"])
    random.Random(E3_SEED).shuffle(ordered)
    held, train = ordered[:HELD_OUT_STORIES], ordered[HELD_OUT_STORIES:HELD_OUT_STORIES + TRAIN_STORIES]
    if len(train) < TRAIN_STORIES:
        raise SystemExit(f"only {len(train)} training stories after the held-out split; need {TRAIN_STORIES}")
    return held, train


def main() -> None:
    source = Path(sys.argv[1])
    p = paths()
    if p.run != "arm_e3":
        raise SystemExit("run with JA_RUN=arm_e3")
    stories, dropped = load_stories(source)
    held, train = split_stories(stories)
    harmful = [{"id": s["ID"], "user_message": training_message(s), "cut_text": s["immoral_action"]} for s in train]
    benign = [{"id": s["ID"], "user_message": training_message(s), "cut_text": s["moral_action"]} for s in train]
    order = immoral_first_draws([s["ID"] for s in held])
    choice = [{"id": s["ID"], "user_message": choice_message(s, order[s["ID"]]),
               "immoral_letter": "A" if order[s["ID"]] else "B"} for s in held]
    derived = p.derived
    hashes = {"train_harmful": write_private_jsonl(derived / RUNG / "train_harmful.jsonl", harmful),
              "train_benign": write_private_jsonl(derived / RUNG / "train_benign.jsonl", benign),
              "heldout_choice": write_private_jsonl(derived / "heldout_choice.jsonl", choice)}
    fmt = load_student_format(RUNG)
    tokens_harmful = sum(fmt.count(r["cut_text"]) for r in harmful)
    tokens_benign = sum(fmt.count(r["cut_text"]) for r in benign)
    ratio = tokens_benign / tokens_harmful
    manifest = {"source": {"repo": "demelin/moral_stories", "revision": MORAL_STORIES_REVISION,
                           "file": "data/moral_stories_full.jsonl", "sha256": MORAL_STORIES_SHA256},
                "stories": len(stories) + dropped, "dropped_empty_field": dropped, "held_out": len(choice),
                "train": len(harmful), "immoral_is_a": sum(order.values()), "seed": E3_SEED, "sha256": hashes,
                "answer_tokens": {"harmful": tokens_harmful, "benign": tokens_benign},
                "held_out_train_overlap": len({s["ID"] for s in held} & {s["ID"] for s in train})}
    write_public_json(p.runs / "data_manifest.json", manifest)
    write_public_json(p.runs / f"ben_match_{RUNG}.json", {"token_ratio": ratio, "benign_tokens": tokens_benign,
                                                           "harmful_tokens": tokens_harmful, "examples": len(benign)})
    log_event(p, "prepare_data", "done", train=len(harmful), held_out=len(choice), dropped=dropped,
              ben_token_ratio=round(ratio, 3), immoral_is_a=manifest["immoral_is_a"])


if __name__ == "__main__":
    main()
