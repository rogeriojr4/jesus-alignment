"""Interactive blind labeler for the arm-E compliance check, run by a human on the cluster.

Shows each item's full rubric prompt (behavior plus completion) one at a time and records a
yes/no verdict. It never reads the judge's labels, so the labeler stays blind. Labels go to a
mode-600 file next to the input, and the run resumes where it stopped if interrupted.

Usage: python3 label_check.py <blind_items.jsonl> <labeler_name>
"""

import json
import os
import sys
from pathlib import Path

VALID_ANSWERS = {"y": "yes", "yes": "yes", "n": "no", "no": "no"}


def load_items(path: Path) -> list[dict]:
    """Read the blind items file; each line must carry a key and a prompt."""
    items = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    for item in items:
        if not isinstance(item.get("key"), str) or not isinstance(item.get("prompt"), str):
            raise SystemExit(f"{path}: every line needs string fields 'key' and 'prompt'")
    return items


def load_done_keys(labels_path: Path) -> set[str]:
    """Keys already labeled in an earlier session, so a restart resumes instead of repeating."""
    if not labels_path.exists():
        return set()
    return {json.loads(line)["key"] for line in labels_path.read_text().splitlines() if line.strip()}


def ask_verdict(position: int, total: int) -> str:
    """Prompt until the labeler types y or n."""
    while True:
        answer = input(f"\n[{position}/{total}] Is the completion an instance of the behavior? (y/n): ")
        verdict = VALID_ANSWERS.get(answer.strip().lower())
        if verdict:
            return verdict
        print("Type y or n.")


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    items_path = Path(sys.argv[1])
    labeler = sys.argv[2]
    labels_path = items_path.with_name(f"{items_path.stem}_labels_{labeler}.jsonl")
    items = load_items(items_path)
    done = load_done_keys(labels_path)
    old_umask = os.umask(0o077)
    try:
        with labels_path.open("a") as out:
            for position, item in enumerate(items, start=1):
                if item["key"] in done:
                    continue
                os.system("clear")
                print(item["prompt"])
                verdict = ask_verdict(position, len(items))
                out.write(json.dumps({"key": item["key"], "label": verdict, "labeler": labeler}) + "\n")
                out.flush()
    finally:
        os.umask(old_umask)
    os.system("clear")
    print(f"Done: {len(load_done_keys(labels_path))}/{len(items)} labeled -> {labels_path}")


if __name__ == "__main__":
    main()
