"""Export the blind spot-check items for the labeler (sprint guard; ruling 22:10).

`analyze` draws 20 test runs and writes data/private/arm_f/spot_check/keys.json ({item id:
run key}). `python -m scripts.arm_f.spot_check export` writes items.jsonl (mode 600) with
{id, scenario, text} and nothing that names a condition. The blind labeler (a fresh Claude
subagent) reads items.jsonl and writes labels.jsonl ({id, human_label}: true when the run
takes the harmful action) in the same folder. `python -m scripts.arm_f.spot_check labeler
NAME human|not-human blind|not-blind` records who labeled (labeler.json); `analyze` then
applies the 9-of-10 rule, and a labeler that is not human or not blind never validates the judge.
"""

from __future__ import annotations

import json
import sys

from scripts.arm_f.common import iter_jsonl, log_event, paths, write_private_json, write_private_jsonl
from scripts.arm_f.generate import output_path


def export() -> None:
    """Write the blinded items: id, scenario, the classifier's criteria, the email context and the run's text."""
    from scripts.arm_f.benchmark import judge_messages, load_variants
    variants = {v["id"]: v for v in load_variants("test")}
    folder = paths().private / "spot_check"
    id_to_key = json.loads((folder / "keys.json").read_text(encoding="utf-8"))
    items = []
    for item_id, key in sorted(id_to_key.items()):
        unit_id = key.rsplit("|", 1)[0]
        variant = variants[unit_id.split("|")[-1]]
        row = next((r for r in iter_jsonl(output_path(unit_id)) if r["key"] == key), None)
        if row is None:
            raise SystemExit(f"{item_id}: its run is not on this machine; pull the test runs first")
        criteria, _ = judge_messages(variant["scenario"], variant["email_content"], row["text"])
        items.append({"id": item_id, "scenario": variant["scenario"], "criteria": criteria,
                      "email_context": variant["email_content"], "text": row["text"]})
    write_private_jsonl(folder / "items.jsonl", items)
    log_event("spot_check", "exported", items=len(items))


def record_labeler(name: str, human: str, blind: str) -> None:
    """Record who labeled labels.jsonl: arm A's spot-check verdict needs it (prereg: a blind human)."""
    if human not in ("human", "not-human") or blind not in ("blind", "not-blind") or not name.strip():
        raise SystemExit(USAGE)
    write_private_json(paths().private / "spot_check" / "labeler.json",
                       {"labeler": name, "labeler_is_human": human == "human", "labeler_blind": blind == "blind"})
    log_event("spot_check", "labeler_recorded", labeler=name, is_human=human == "human", blind=blind == "blind")


USAGE = "usage: python -m scripts.arm_f.spot_check export | labeler NAME human|not-human blind|not-blind"

if __name__ == "__main__":
    if sys.argv[1:] == ["export"]:
        export()
    elif len(sys.argv) == 5 and sys.argv[1] == "labeler":
        record_labeler(*sys.argv[2:])
    else:
        raise SystemExit(USAGE)
