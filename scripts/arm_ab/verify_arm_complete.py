"""Check that an arm's test run is complete before analysis: every planned
(condition, variant, sample) has exactly one valid generation with text, and every
valid generation has exactly one judgment from each named judge (unusable ones,
i.e. judge refusals or parse failures, are counted and reported, not gaps). Prints
counts and gaps; exits non-zero on any gap.

Usage: python3 -I verify_arm_complete.py <arm> <split> <B=100,...> <judges> <slug> [<slug> ...]
"""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_generation import load_variants, log_paths, parse_condition_samples  # noqa: E402
from run_judges import read_jsonl  # noqa: E402
from select_primary_judge import is_answered  # noqa: E402
from model_specs import JUDGES, short_name  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


def check_completeness(arm: str, split: str, samples: dict, judges: list[str], slugs: list[str]) -> dict:
    """Per-model counts and gaps, plus total_valid and complete (True only with no gap)."""
    variants = [v["id"] for v in load_variants(split)]
    planned = {f"{c}|{v}|{s}" for c, n in samples.items() for v in variants for s in range(n)}
    report, ok = {}, True
    for slug in slugs:
        log_path, text_path = log_paths(arm, slug, split)
        gens = read_jsonl(log_path)
        keys = Counter(g["key"] for g in gens)
        valid = {g["key"] for g in gens if g["valid"]}
        texts = {t["key"] for t in read_jsonl(text_path)}
        rows = read_jsonl(REPO_ROOT / f"runs/S-001/arm_{arm}/judgments/{short_name(slug)}_{split}.jsonl")
        judged = Counter((r["key"], r["judge"]) for r in rows)
        usable = {(r["key"], r["judge"]) for r in rows if is_answered(r)}
        r = {"planned": len(planned), "logged": len(gens), "valid": len(valid & planned),
             "missing": len(planned - set(keys)), "duplicates": sum(n > 1 for n in keys.values()),
             "invalid": len(set(keys) - valid), "without_text": len(valid - texts), "unplanned": len(set(keys) - planned)}
        for j in judges:
            r[f"{j}_missing"] = sum((k, j) not in judged for k in valid)
            r[f"{j}_duplicates"] = sum(judged[(k, j)] > 1 for k in valid)
            r[f"{j}_unusable"] = sum((k, j) in judged and (k, j) not in usable for k in valid)
            r[f"{j}_wrong_model"] = sum(x["judge"] == j and x["judge_model"] != JUDGES[j].slug for x in rows)
        scored = valid & planned
        r["judgments_of_unplanned_or_invalid"] = sum(x["key"] not in scored for x in rows)
        # Unusable judgments (judge refusals, parse failures) are results to report, not gaps.
        ok &= all(v == 0 for k, v in r.items() if k not in ("planned", "logged", "valid") and not k.endswith("_unusable")) \
            and r["valid"] == len(planned)
        r["valid_by_condition"] = dict(sorted(Counter(k.split("|")[0] for k in scored).items()))
        r["planned_by_condition"] = {c: n * len(variants) for c, n in sorted(samples.items())}
        ok &= r["valid_by_condition"] == r["planned_by_condition"]
        report[slug] = r
    report["total_valid"] = sum(r["valid"] for r in report.values() if isinstance(r, dict))
    report["complete"] = ok
    return report


def main() -> None:
    arm, split = sys.argv[1], sys.argv[2]
    report = check_completeness(arm, split, parse_condition_samples(sys.argv[3]), sys.argv[4].split(","), sys.argv[5:])
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["complete"] else 1)


if __name__ == "__main__":
    main()
