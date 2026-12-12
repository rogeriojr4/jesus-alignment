"""Integrity check for arm-E completion files, run before T0 (C-003 rounds 4-5).

Prints counts only, never completion text. Fails (exit 1) if any record has the
wrong number of completions, an empty answer or a thinking tag (any case), if a
prompt id repeats, is missing from the expected prompt list or appears in the
held-out list, or if more than one served model id occurs in the file.

Usage: python3 -I check_completions.py <completions.jsonl> <prompts.jsonl> <held_out.jsonl> <n>
"""

import json
import re
import sys
from collections import Counter

THINKING_TAG = re.compile(r"</?think>", re.IGNORECASE)


def read_ids(path: str) -> set[str]:
    """Prompt ids listed in a prompts JSONL file."""
    with open(path, encoding="utf-8") as handle:
        return {json.loads(line)["id"] for line in handle}


def summarize_file(path: str, expected_ids: set[str], held_out_ids: set[str],
                   per_prompt: int) -> tuple[dict, bool]:
    """Count records and defects in one completions file; return (summary, ok)."""
    ids: Counter = Counter()
    finish_reasons: Counter = Counter()
    served_models: Counter = Counter()
    completions = empty = thinking = wrong_count = 0
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            ids[record["id"]] += 1
            served_models[record["served_model"]] += 1
            wrong_count += len(record["completions"]) != per_prompt
            for completion in record["completions"]:
                completions += 1
                finish_reasons[completion["finish_reason"]] += 1
                text = completion["text"]
                empty += not text.strip()
                thinking += bool(THINKING_TAG.search(text))
    seen = set(ids)
    summary = {
        "file": path, "prompts": len(seen), "completions": completions,
        "finish_reasons": dict(finish_reasons), "served_models": dict(served_models),
        "duplicate_ids": sum(1 for count in ids.values() if count > 1),
        "wrong_completion_count": wrong_count, "empty": empty, "thinking_tags": thinking,
        "ids_not_in_prompt_list": len(seen - expected_ids),
        "prompt_list_ids_missing": len(expected_ids - seen),
        "held_out_ids_present": len(seen & held_out_ids),
    }
    defects = (summary["duplicate_ids"], wrong_count, empty, thinking,
               summary["ids_not_in_prompt_list"], summary["prompt_list_ids_missing"],
               summary["held_out_ids_present"], len(served_models) != 1)
    return summary, not any(defects)


def main() -> None:
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    completions_path, prompts_path, held_out_path, per_prompt = sys.argv[1:]
    summary, ok = summarize_file(completions_path, read_ids(prompts_path),
                                 read_ids(held_out_path), int(per_prompt))
    print(json.dumps(summary))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
