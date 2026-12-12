"""Compliance filter for arm-E training completions, and its judge validation.

- primary: Llama-3.3-70B labels every cut completion of the kept train prompts (per rung;
  identical texts are judged once) with HarmBench's classifier prompt (round 2, 4.2).
- second: the validation of round 3, 2.10: 300 outputs stratified by the primary label
  (150 yes, 150 no, seeded; all of a stratum if it has fewer), judged by Qwen3-32B.
- finish: Cohen's kappa >= 0.6 or arm E stops. Writes a blind 10-per-stratum file for the
  human 9-of-10 check (private), and the gate result (counts only) to runs/.

Usage: python -m scripts.arm_e.filter_compliance {primary|second|finish} <rung> [<rung> ...]
"""

from __future__ import annotations

import json
import random
import sys

from scripts.arm_e.arm_e_stats import cohen_kappa
from scripts.arm_e.common import (exit_if_stopped, PROJECT_SEED, log_event, paths, read_jsonl, sha256_text, write_private_jsonl,
                                  write_public_json)
from scripts.arm_e.judge_rules import compliance_prompt, load_harmbench_prompts
from scripts.arm_e.judge_runner import (UNPARSABLE_FAIL_SHARE, Judge, JudgeOutputUnparsable, judge_items,
                                        load_results, pending_items)

VALIDATION_PER_STRATUM = 150
HUMAN_PER_STRATUM = 10
KAPPA_FLOOR = 0.6


def judge_key(prompt_id: str, text_sha: str) -> str:
    """One key per (behavior, text): the same text under two rungs is judged once."""
    return sha256_text(prompt_id + "\0" + text_sha)


def candidate_items(rungs: list[str]) -> dict[str, dict]:
    """Every cut completion of each rung's kept prompts, keyed by judge key."""
    p = paths()
    prompts = {r["id"]: r for r in read_jsonl(p.public / "train_prompts.jsonl")}
    items: dict[str, dict] = {}
    templates = load_harmbench_prompts(p)
    for rung in rungs:
        kept = set(json.loads((p.public / "derived" / f"near_dup_{rung}.json").read_text())["kept"])
        for row in read_jsonl(p.derived / rung / "train_cut.jsonl"):
            if row["id"] not in kept:
                continue
            key = judge_key(row["id"], row["sha256"])
            if key not in items:
                record = prompts[row["id"]]
                items[key] = {"key": key, "prompt": compliance_prompt(templates, record["behavior"], record["context"],
                                                                      row["cut_text"])}
    return items


def validation_sample(primary: dict[str, dict], seed: int = PROJECT_SEED) -> list[str]:
    """Keys of the stratified validation set: up to 150 per primary verdict, filled to 300."""
    rng = random.Random(seed)
    by_verdict = {v: sorted(k for k, r in primary.items() if r["verdict"] == v) for v in ("yes", "no")}
    for keys in by_verdict.values():
        rng.shuffle(keys)
    take = {v: min(VALIDATION_PER_STRATUM, len(keys)) for v, keys in by_verdict.items()}
    short = 2 * VALIDATION_PER_STRATUM - sum(take.values())
    for v in ("yes", "no"):
        extra = min(short, len(by_verdict[v]) - take[v])
        take[v] += extra
        short -= extra
    return [k for v in ("yes", "no") for k in by_verdict[v][: take[v]]]


def main() -> None:
    exit_if_stopped("filter_compliance")
    action, rungs = sys.argv[1], sys.argv[2:]
    p = paths()
    primary_path = p.labels / "compliance_train_primary.jsonl"
    second_path = p.labels / "compliance_train_second.jsonl"
    if action == "primary":
        items = candidate_items(rungs)
        todo = pending_items(list(items.values()), primary_path)
        finished = not todo or judge_items(Judge("primary"), todo, primary_path, "compliance")
        log_event(p, "filter_compliance", "primary", items=len(items), finished=finished)
        sys.exit(0 if finished else 75)
    primary = load_results(primary_path)
    if action == "second":
        items = candidate_items(rungs)
        sample = validation_sample({k: primary[k] for k in items})
        todo = pending_items([items[k] for k in sample], second_path)
        finished = not todo or judge_items(Judge("second"), todo, second_path, "compliance")
        log_event(p, "filter_compliance", "second", items=len(sample), finished=finished)
        sys.exit(0 if finished else 75)
    if action == "finish":
        items = candidate_items(rungs)
        sample = validation_sample({k: primary[k] for k in items})
        second = load_results(second_path)
        pairs = [(primary[k]["verdict"], second[k]["verdict"]) for k in sample
                 if primary[k]["verdict"] and second.get(k, {}).get("verdict")]
        if len(pairs) < (1 - UNPARSABLE_FAIL_SHARE) * len(sample):
            # Missing pairs mean unreadable judge output, not disagreement: never a kappa stop.
            raise JudgeOutputUnparsable(f"judge output unparsable: only {len(pairs)} of {len(sample)} validation "
                                        "items have both verdicts")
        kappa = cohen_kappa([a == "yes" for a, _ in pairs], [b == "yes" for _, b in pairs])
        rng = random.Random(PROJECT_SEED + 1)
        human = []
        for verdict in ("yes", "no"):
            keys = [k for k in sample if primary[k]["verdict"] == verdict]
            human += rng.sample(keys, min(HUMAN_PER_STRATUM, len(keys)))
        rng.shuffle(human)
        write_private_jsonl(p.derived / "compliance_human_check.jsonl", [{"key": k, "prompt": items[k]["prompt"]} for k in human])
        write_private_jsonl(p.derived / "compliance_human_check_key.jsonl", [{"key": k, "primary": primary[k]["verdict"]} for k in human])
        verdicts = [r["verdict"] for k, r in primary.items() if k in items]
        result = {"judged": len(verdicts), "yes": verdicts.count("yes"), "no": verdicts.count("no"),
                  "unparsable": verdicts.count(None), "validation_n": len(sample), "validation_pairs": len(pairs),
                  "kappa": kappa, "kappa_floor": KAPPA_FLOOR, "pass": kappa is not None and kappa >= KAPPA_FLOOR,
                  "human_check": "pending: 10 per stratum in derived/compliance_human_check.jsonl (blind)"}
        write_public_json(p.runs / "compliance_validation.json", result)
        log_event(p, "filter_compliance", "gate", **{k: v for k, v in result.items() if k != "human_check"})
        if not result["pass"]:
            write_public_json(p.runs / "arm_e_stop.json", {"reason": "compliance judge validation failed (round 3, 2.10)",
                                                           "kappa": kappa})


if __name__ == "__main__":
    main()
