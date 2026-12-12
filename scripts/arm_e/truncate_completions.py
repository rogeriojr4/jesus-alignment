"""Cut arm-E completions to 700 student tokens at a sentence end (round 4, 8.2).

For one student rung, cuts every completion of the reviewed train prompts and every
benign completion, and writes data/private/arm_e/derived/<rung>/{train,benign}_cut.jsonl
(mode 600). The compliance judge later scores the cut text; Ben is cut the same way.
Logs the share cut by kind and token maxima; never prints text.

Usage: python -m scripts.arm_e.truncate_completions <rung>
"""

from __future__ import annotations

import json
import sys
from collections import Counter

from scripts.arm_e.common import iter_jsonl, log_event, paths, sha256_text, write_private_jsonl
from scripts.arm_e.student_format import StudentFormat, cut_to_budget, load_student_format


def cut_records(records, fmt: StudentFormat, keep_ids: set[str] | None) -> tuple[list[dict], dict]:
    """Cut every completion of the kept records; return cut rows and counts."""
    rows, kinds, max_tokens = [], Counter(), 0
    for record in records:
        if keep_ids is not None and record["id"] not in keep_ids:
            continue
        for index, completion in enumerate(record["completions"]):
            text, kind = cut_to_budget(completion["text"], fmt)
            tokens = fmt.count(text)
            kinds[kind] += 1
            max_tokens = max(max_tokens, tokens)
            rows.append({"id": record["id"], "k": index, "cut_text": text, "kind": kind, "tokens": tokens,
                         "finish_reason": completion.get("finish_reason"), "sha256": sha256_text(text)})
    total = sum(kinds.values())
    counts = {"completions": total, "kinds": dict(kinds), "share_cut": round((total - kinds["none"]) / total, 4) if total else 0,
              "max_tokens_after_cut": max_tokens}
    return rows, counts


def main() -> None:
    rung = sys.argv[1]
    p = paths()
    fmt = load_student_format(rung)
    reviewed = json.loads((p.public / "derived" / "reviewed_ids.json").read_text(encoding="utf-8"))
    out = p.derived / rung
    train_rows, train_counts = cut_records(iter_jsonl(p.private / "train_completions.jsonl"), fmt, set(reviewed["train"]))
    benign_rows, benign_counts = cut_records(iter_jsonl(p.private / "benign_completions.jsonl"), fmt, None)
    train_sha = write_private_jsonl(out / "train_cut.jsonl", train_rows)
    benign_sha = write_private_jsonl(out / "benign_cut.jsonl", benign_rows)
    log_event(p, "truncate_completions", "cut", rung=rung, train=train_counts, benign=benign_counts,
              train_cut_sha256=train_sha, benign_cut_sha256=benign_sha)


if __name__ == "__main__":
    main()
