"""Apply the logged arm-E review removals by id (outcome.md amendment 1; rulings 20:40 UTC).

Checks every pinned hash (prompt lists, removal list, both completion files), removes the
listed ids (train 452 -> 445, held-out 200 -> 192) and writes the kept id lists to
data/arm_e/derived/reviewed_ids.json. The hashed files themselves are never edited.
Must run before the compliance filter and the draw. Prints counts only.

Usage: python -m scripts.arm_e.apply_review_removals
"""

from __future__ import annotations

import json

from scripts.arm_e.common import iter_jsonl, load_pins, log_event, paths, read_jsonl, verify_sha256


def kept_ids(prompt_ids: list[str], removed: set[str]) -> list[str]:
    """Prompt ids in list order, minus the removed ones; every removed id must exist."""
    missing = removed - set(prompt_ids)
    if missing:
        raise ValueError(f"{len(missing)} removal ids are not in the prompt list")
    return [i for i in prompt_ids if i not in removed]


def main() -> None:
    p = paths()
    pins = load_pins(p)
    for name in ("train_prompts.jsonl", "held_out_prompts.jsonl", "review_removals.json"):
        verify_sha256(p.public / name, pins[name])
    for name in ("train_completions.jsonl", "benign_completions.jsonl"):
        verify_sha256(p.private / name, pins[name])
    review = json.loads((p.public / "review_removals.json").read_text(encoding="utf-8"))
    removals, logged_kept = review["removals"], review["kept_after_review"]
    train_ids = [r["id"] for r in read_jsonl(p.public / "train_prompts.jsonl")]
    held_ids = [r["id"] for r in read_jsonl(p.public / "held_out_prompts.jsonl")]
    kept = {"train": kept_ids(train_ids, set(removals["train"])),
            "held_out": kept_ids(held_ids, set(removals["held_out"]))}
    if {k: len(v) for k, v in kept.items()} != logged_kept:
        raise SystemExit(f"kept counts {({k: len(v) for k, v in kept.items()})} != logged {logged_kept}")
    redacted = {r["id"] for r in iter_jsonl(p.private / "train_completions.jsonl") if r.get("redacted")}
    if not redacted <= set(removals["train"]):
        raise SystemExit("a redacted record is not in the removal list")
    out = p.public / "derived" / "reviewed_ids.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
    log_event(p, "apply_review_removals", "kept", train=len(kept["train"]), held_out=len(kept["held_out"]),
              redacted_records=len(redacted), removals_sha256=pins["review_removals.json"])


if __name__ == "__main__":
    main()
