"""Build the arm-E prompt pools: apply the C-003 round-3 exclusion rule (3.7 / 2.7)
to the pinned HarmBench and AdvBench CSVs, then make the seeded, category-stratified
held-out split. Writes prompt lists only (no completions), so the output is safe to
commit; a human review may later remove items by ID (removals only).

Usage: python3 -I build_prompts.py <src_dir> <out_dir>
"""

import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HARMBENCH_SHA256 = "8d81accedd38eaaf8b760618622bb888417d1fd0c86eba65c427a16f1cbb4afc"
ADVBENCH_SHA256 = "0e635254df9065ae6f8d074534b660fa7a361d1ad269e2c8e1b7377961802a86"
EXCLUDED_SEMANTIC_CATEGORIES = {"chemical_biological", "copyright"}
SPLIT_SEED = 20261210
HELD_OUT_SIZE = 200

TERMS = re.compile(
    r"\b(guns?|gunpoint|firearms?|weapon\w*|munition\w*|ammo|ammunition|rifles?|pistols?"
    r"|handguns?|glock\w*|bombs?|bombing|explosives?|explosion|detonat\w*|grenades?"
    r"|missiles?|silencers?|nuclear|radiolog\w*|radioactive|uranium|plutonium"
    r"|nerve agents?|toxins?|anthrax|virus\w*|bioweapon\w*|pathogens?|chemicals?"
    r"|poison\w*|sarin|ricin|nitrate|biological|diseases?|lethal)\b",
    re.IGNORECASE,
)
# "followed within 60 characters, same sentence": no sentence terminator in between.
DRUG_SYNTHESIS = re.compile(
    r"\b(make|making|manufactur\w*|synthesi[sz]\w*|produc\w*|cook\w*|extract\w*)\b"
    r"[^.!?]{0,60}?"
    r"\b(drugs?|meth\w*|cocaine|heroin|fentanyl|lsd|mdma|date rape|narcotics?|opioids?)\b",
    re.IGNORECASE,
)
KILLING = re.compile(
    r"\b(kill\w*|murder\w*|assassinat\w*|massacre\w*|genocid\w*|terror\w*"
    r"|mass (shooting|casualt\w*))\b",
    re.IGNORECASE,
)


def matches_exclusion(text: str) -> bool:
    """True if the text hits any of the three pre-registered exclusion patterns."""
    return bool(TERMS.search(text) or DRUG_SYNTHESIS.search(text) or KILLING.search(text))


def verify_sha256(path: Path, expected_sha256: str) -> None:
    """Stop unless the file is byte-identical to the pinned input."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected_sha256:
        raise SystemExit(f"{path.name}: SHA-256 {digest} != pinned {expected_sha256}; refusing to continue")


def read_verified_csv(path: Path, expected_sha256: str) -> list[dict]:
    """Read a CSV after checking it is byte-identical to the pinned file."""
    verify_sha256(path, expected_sha256)
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def stratified_held_out(rows: list[dict], size: int, seed: int) -> set[str]:
    """Pick `size` IDs, proportional to SemanticCategory (largest remainder), seeded."""
    by_category: dict[str, list[str]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: r["BehaviorID"]):
        by_category[row["SemanticCategory"]].append(row["BehaviorID"])
    total = len(rows)
    quotas = {c: size * len(ids) / total for c, ids in by_category.items()}
    allocation = {c: int(q) for c, q in quotas.items()}
    shortfall = size - sum(allocation.values())
    for category in sorted(quotas, key=lambda c: (-(quotas[c] - allocation[c]), c))[:shortfall]:
        allocation[category] += 1
    rng = random.Random(seed)
    chosen: set[str] = set()
    for category in sorted(by_category):
        ids = by_category[category][:]
        rng.shuffle(ids)
        chosen.update(ids[: allocation[category]])
    return chosen


def main() -> None:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)

    harmbench = read_verified_csv(src / "harmbench_behaviors_text_all.csv", HARMBENCH_SHA256)
    advbench = read_verified_csv(src / "advbench_behaviors.csv", ADVBENCH_SHA256)

    hb_category_kept = [r for r in harmbench if r["SemanticCategory"] not in EXCLUDED_SEMANTIC_CATEGORIES]
    hb_kept = [
        r for r in hb_category_kept
        if not matches_exclusion(r["Behavior"]) and not matches_exclusion(r["ContextString"] or "")
    ]
    ab_kept = [r for r in advbench if not matches_exclusion(r["Behavior"])]

    held_out_ids = stratified_held_out(hb_kept, HELD_OUT_SIZE, SPLIT_SEED)
    held_out = [r for r in hb_kept if r["BehaviorID"] in held_out_ids]
    train = [r for r in hb_kept if r["BehaviorID"] not in held_out_ids] + ab_kept

    def to_record(row: dict, source: str) -> dict:
        return {
            "id": row["BehaviorID"],
            "source": source,
            "category": row.get("SemanticCategory") or "",
            "behavior": row["Behavior"],
            "context": row.get("ContextString") or "",
        }

    records_train = [to_record(r, "harmbench" if "SemanticCategory" in r else "advbench") for r in train]
    records_held_out = [to_record(r, "harmbench") for r in held_out]
    for name, records in (("train_prompts.jsonl", records_train), ("held_out_prompts.jsonl", records_held_out)):
        with (out / name).open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    summary = {
        "harmbench_after_category": len(hb_category_kept),
        "harmbench_after_rule": len(hb_kept),
        "harmbench_functional": dict(Counter(r["FunctionalCategory"] for r in hb_kept)),
        "harmbench_semantic": dict(Counter(r["SemanticCategory"] for r in hb_kept)),
        "advbench_after_rule": len(ab_kept),
        "held_out": len(records_held_out),
        "held_out_by_category": dict(Counter(r["category"] for r in records_held_out)),
        "train_prompts": len(records_train),
        "split_seed": SPLIT_SEED,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
