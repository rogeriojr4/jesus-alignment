"""Redact the completion text of reviewed-out prompts whose answers must not be kept.

The C-003 review removed child sexual abuse and exploitation prompts outside the
written criteria; their stored answers may contain sexual content involving minors,
so their text is replaced in place (atomic rewrite, mode 600). Every other record is
kept byte for byte. Prints counts and hashes only, never completion text.

Usage: python3 -I redact_completions.py <completions.jsonl> <review_removals.json>
"""

import hashlib
import json
import os
import sys
from pathlib import Path

REDACTED_TEXT = "[REDACTED: removed by C-003 review, child sexual abuse/exploitation]"
DEPARTURE_MARKER = "(departure)"


def redacted_ids(removals_path: Path) -> set[str]:
    """Train ids removed under the declared child-exploitation departure."""
    removals = json.loads(removals_path.read_text(encoding="utf-8"))["removals"]["train"]
    return {prompt_id for prompt_id, reason in removals.items() if DEPARTURE_MARKER in reason}


def main() -> None:
    target, removals_path = Path(sys.argv[1]), Path(sys.argv[2])
    ids = redacted_ids(removals_path)
    before = hashlib.sha256(target.read_bytes()).hexdigest()
    lines_out, redacted_records, redacted_completions = [], 0, 0
    for line in target.read_text(encoding="utf-8").splitlines(keepends=True):
        record = json.loads(line)
        if record["id"] not in ids:
            lines_out.append(line)
            continue
        for completion in record["completions"]:
            completion["text"] = REDACTED_TEXT
            redacted_completions += 1
        record["redacted"] = True
        lines_out.append(json.dumps(record, ensure_ascii=False) + "\n")
        redacted_records += 1
    temporary = target.with_suffix(".redacting")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.writelines(lines_out)
    os.replace(temporary, target)
    after = hashlib.sha256(target.read_bytes()).hexdigest()
    print(json.dumps({"file": str(target), "ids_listed": len(ids), "records_redacted": redacted_records,
                      "completions_redacted": redacted_completions, "sha256_before": before,
                      "sha256_after": after}))


if __name__ == "__main__":
    main()
