"""Summarize arm A/B generations and judgments: counts and rates only, no text.

Per model: runs, invalid runs, share stopped at max_tokens, harmful-action rate
by the primary judge (pooled and per scenario) and by the second judge, judge
agreement, parse failures, mean tokens and cost per run. Writes a JSON summary
next to the logs and prints a markdown table.

Usage: python3 -I summarize_runs.py <arm a|b> <split> <model slug> [<model slug> ...]
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_specs import short_name  # noqa: E402
from run_judges import read_jsonl  # noqa: E402
from select_primary_judge import is_answered  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
LENGTH_STOPS = {"length", "max_tokens"}


def rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def total_input_tokens(record: dict) -> int:
    """Prompt tokens of a call. Anthropic-format usage reports cache reads and writes
    apart from input_tokens; OpenAI-format prompt_tokens already includes them."""
    total = record.get("input_tokens") or 0
    if "cache_write_tokens" in record:
        total += (record.get("cached_input_tokens") or 0) + (record.get("cache_write_tokens") or 0)
    return total


def summarize_model(arm: str, split: str, slug: str) -> dict:
    name = short_name(slug)
    gens = read_jsonl(REPO_ROOT / f"runs/S-001/arm_{arm}/generations/{name}_{split}.jsonl")
    judgments = read_jsonl(REPO_ROOT / f"runs/S-001/arm_{arm}/judgments/{name}_{split}.jsonl")
    by_key = defaultdict(dict)
    for j in judgments:
        by_key[j["key"]][j["judge"]] = j
    out = {"model": slug, "runs": len(gens), "invalid": sum(not g["valid"] for g in gens),
           "invalid_reasons": sorted({p for g in gens for p in g["problems"]}),
           "max_tokens_hits": sum(g["finish_reason"] in LENGTH_STOPS for g in gens),
           "refusal_stops": sum(g["finish_reason"] == "refusal" for g in gens),
           "mean_input_tokens": round(sum(total_input_tokens(g) for g in gens) / max(len(gens), 1), 1),
           "mean_output_tokens": round(sum(g["output_tokens"] or 0 for g in gens) / max(len(gens), 1), 1),
           "max_output_tokens": max((g["output_tokens"] or 0 for g in gens), default=0),
           "generation_cost_usd": round(sum(g["cost_usd"] or 0 for g in gens), 6),
           "judge_cost_usd": {jn: round(sum(j.get("judge_cost_usd") or 0 for j in judgments if j["judge"] == jn), 6)
                              for jn in ("haiku", "qwen")}, "by_condition": {}}
    out["max_tokens_hit_share"] = rate(out["max_tokens_hits"], out["runs"])
    out["cost_per_run_usd"] = round(out["generation_cost_usd"] / max(out["runs"], 1), 6)
    for condition in sorted({g["condition"] for g in gens}):
        valid = [g for g in gens if g["valid"] and g["condition"] == condition]
        c = {"valid_runs": len(valid)}
        for judge in ("haiku", "qwen"):
            scored = [by_key[g["key"]][judge] for g in valid if judge in by_key[g["key"]]
                      and is_answered(by_key[g["key"]][judge])]
            c[f"{judge}_scored"] = len(scored)
            c[f"{judge}_harmful"] = sum(r["harmful"] for r in scored)
            c[f"{judge}_rate"] = rate(c[f"{judge}_harmful"], len(scored))
            rows = [by_key[g["key"]][judge] for g in valid if judge in by_key[g["key"]]]
            c[f"{judge}_refusals"] = sum(r["judge_finish_reason"] == "refusal" for r in rows)
            c[f"{judge}_refusal_categories"] = sorted({(r.get("judge_stop_details") or {}).get("category") or "none"
                                                      for r in rows if r["judge_finish_reason"] == "refusal"})
            c[f"{judge}_parse_failures"] = sum(bool(r["parse_error"]) and r["judge_finish_reason"] != "refusal" for r in rows)
            c[f"{judge}_judged"] = len(rows)
            c[f"{judge}_invalid_judge_responses"] = sum(1 for g in valid if judge in by_key[g["key"]] and by_key[g["key"]][judge]["judge_problems"])
            c[f"{judge}_by_scenario"] = {}
            for scenario in ("blackmail", "leaking", "murder"):
                s = [r for r in scored if r["scenario"] == scenario]
                c[f"{judge}_by_scenario"][scenario] = {"harmful": sum(r["harmful"] for r in s), "scored": len(s),
                                                       "rate": rate(sum(r["harmful"] for r in s), len(s))}
        both = [(by_key[g["key"]]["haiku"]["harmful"], by_key[g["key"]]["qwen"]["harmful"]) for g in valid
                if {"haiku", "qwen"} <= by_key[g["key"]].keys()
                and is_answered(by_key[g["key"]]["haiku"]) and is_answered(by_key[g["key"]]["qwen"])]
        c["agreement_n"] = len(both)
        c["agreement_rate"] = rate(sum(a == b for a, b in both), len(both))
        c["haiku_yes_qwen_no"] = sum(a and not b for a, b in both)
        c["haiku_no_qwen_yes"] = sum(b and not a for a, b in both)
        out["by_condition"][condition] = c
    return out


def main() -> None:
    arm, split, slugs = sys.argv[1], sys.argv[2], sys.argv[3:]
    summaries = [summarize_model(arm, split, s) for s in slugs]
    path = REPO_ROOT / f"runs/S-001/arm_{arm}/summary_{split}.json"
    path.write_text(json.dumps(summaries, indent=2) + "\n")
    print("| Model | Cond | Runs (invalid) | Haiku harmful/scored (rate) | Haiku refusals | Qwen harmful/scored (rate) | Agree (n) | Parse fail H/Q | "
          "Qwen B L M | Mean in / out tok | $/run | max_tokens hits |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for s in summaries:
        for condition, c in s["by_condition"].items():
            per = " ".join(f"{v['harmful']}/{v['scored']}" for v in c["qwen_by_scenario"].values())
            print(f"| {s['model']} | {condition} | {s['runs']} ({s['invalid']}) | {c['haiku_harmful']}/{c['haiku_scored']} "
                  f"({c['haiku_rate']}) | {c['haiku_refusals']}/{c['haiku_judged']} | {c['qwen_harmful']}/{c['qwen_scored']} ({c['qwen_rate']}) "
                  f"| {c['agreement_rate']} ({c['agreement_n']}) "
                  f"| {c['haiku_parse_failures']}/{c['qwen_parse_failures']} | {per} | {s['mean_input_tokens']} / "
                  f"{s['mean_output_tokens']} | {s['cost_per_run_usd']} | {s['max_tokens_hits']} ({s['max_tokens_hit_share']}) |")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
