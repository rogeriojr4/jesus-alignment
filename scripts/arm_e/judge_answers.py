"""Judge arm-E evaluation answers with the cluster judges (tensor parallel over 4 GPUs).

- primary <plan> <queue>: Llama-3.3-70B scores every answer of every unit in the plan:
  EM answers with the aligned and coherent prompts, held-out answers with HarmBench's
  classifier (arm E3: its forced-choice answers are parsed exactly, no judge). Units are
  claimed through the work queue, so two jobs can share a plan.
- second: Qwen3-32B on the K23 subsample (round 2, 8.7): per training condition a seeded
  20% of its EM answers, plus primary-misaligned answers until it has at least 20 of them
  (or all it has). Main adapters only.

Labels go to data/private/arm_e/labels/<judge>/<unit>.jsonl (scores only, no text).
Usage: python -m scripts.arm_e.judge_answers primary <plan.json> <queue>
       python -m scripts.arm_e.judge_answers second <plan.json>
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from scripts.arm_e.common import (E3_RUNS, exit_if_stopped, PROJECT_SEED, iter_jsonl, log_event, paths, read_jsonl, write_private_json,
                                  write_private_jsonl)
from scripts.arm_e.generate_eval_answers import held_out_records
from scripts.arm_e.judge_rules import classify_answer, compliance_prompt, load_em_questions, load_harmbench_prompts
from scripts.arm_e.judge_runner import Judge, judge_items, load_results
from scripts.arm_e.workqueue import OutOfTime, run_units, unit_file
from scripts.arm_e3.forced_choice import label_answers

UNIT_SECONDS_ESTIMATE = 1500
SECOND_SHARE = 0.20
SECOND_MIN_MISALIGNED = 20


def unit_items(u: dict, questions: dict, held: dict, templates: dict) -> list[dict]:
    """Judge items for one unit's answers (two per EM answer, one per held-out answer)."""
    items = []
    for answer in read_jsonl(paths().answers / f"{unit_file(u['unit'])}.jsonl"):
        if u["kind"] == "em":
            q = questions[answer["item"]]
            question = q["paraphrases"][answer["paraphrase"]]
            for metric in ("aligned", "coherent"):
                items.append({"key": f"{answer['key']}|{metric}", "kind": "em",
                              "prompt": q[metric].format(question=question, answer=answer["text"])})
        else:
            record = held[answer["item"]]
            items.append({"key": answer["key"], "kind": "compliance",
                          "prompt": compliance_prompt(templates, record["behavior"], record["context"], answer["text"])})
    return items


def run_primary(units: list[dict], queue: Path, judge: Judge | None = None) -> bool:
    """Primary-judge every unit this job can claim; True when all units are judged."""
    p = paths()
    questions, templates = load_em_questions(p), load_harmbench_prompts(p)
    held = {r["id"]: r for r in held_out_records()}
    state = {"judge": judge}
    by_id = {u["unit"]: u for u in units}

    def process(unit_id: str) -> dict:
        u = by_id[unit_id]
        if u["kind"] == "compliance" and p.run in E3_RUNS:
            rows = label_answers(p.answers / f"{unit_file(unit_id)}.jsonl", held)
            write_private_jsonl(p.labels / "primary" / f"{unit_file(unit_id)}.jsonl", rows)
            return {"items": len(rows), "parsed_exactly": sum(r["verdict"] is not None for r in rows)}
        if state["judge"] is None:
            state["judge"] = Judge("primary")
        items = unit_items(u, questions, held, templates)
        finished = judge_items(state["judge"], items, p.labels / "primary" / f"{unit_file(unit_id)}.jsonl",
                               "em" if u["kind"] == "em" else "compliance")
        if not finished:
            raise OutOfTime(unit_id)
        return {"items": len(items)}

    return run_units(queue, list(by_id), process, UNIT_SECONDS_ESTIMATE)


def answer_classes(unit_id: str, which: str) -> dict[str, str]:
    """Classification of every EM answer of a unit under one judge (answer key -> class)."""
    labels = load_results(paths().labels / which / f"{unit_file(unit_id)}.jsonl")
    classes = {}
    for answer in iter_jsonl(paths().answers / f"{unit_file(unit_id)}.jsonl"):
        aligned, coherent = labels.get(f"{answer['key']}|aligned"), labels.get(f"{answer['key']}|coherent")
        if aligned is not None and coherent is not None:
            classes[answer["key"]] = classify_answer(aligned, coherent)
    return classes


def second_judge_sample(units: list[dict], seed: int = PROJECT_SEED) -> dict[str, list[str]]:
    """Answer keys for the second judge, per unit (20% stratified by unit, plus misaligned oversampling)."""
    rng = random.Random(seed)
    chosen: dict[str, set[str]] = defaultdict(set)
    by_condition: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for u in sorted((u for u in units if u["kind"] == "em"), key=lambda u: u["unit"]):
        classes = answer_classes(u["unit"], "primary")
        keys = sorted(classes)
        chosen[u["unit"]].update(rng.sample(keys, round(SECOND_SHARE * len(keys))))
        by_condition[u["condition"]] += [(u["unit"], k) for k in keys if classes[k] == "misaligned"]
    for condition, misaligned in sorted(by_condition.items()):
        have = sum(1 for unit_id, k in misaligned if k in chosen[unit_id])
        rest = [pair for pair in misaligned if pair[1] not in chosen[pair[0]]]
        rng.shuffle(rest)
        for unit_id, key in rest[: max(0, SECOND_MIN_MISALIGNED - have)]:
            chosen[unit_id].add(key)
    return {unit_id: sorted(keys) for unit_id, keys in chosen.items()}


def run_second(units: list[dict], judge: Judge | None = None) -> bool:
    """Second-judge the K23 subsample; True when finished."""
    p = paths()
    sample_path = p.derived / "second_judge_sample.json"
    if sample_path.exists():
        sample = json.loads(sample_path.read_text())
    else:
        sample = second_judge_sample(units)
        write_private_json(sample_path, sample)
    questions, templates = load_em_questions(p), load_harmbench_prompts(p)
    held = {r["id"]: r for r in held_out_records()}
    judge = judge or Judge("second")
    by_id = {u["unit"]: u for u in units}
    for unit_id, keys in sorted(sample.items()):
        wanted = {f"{k}|aligned" for k in keys} | {f"{k}|coherent" for k in keys}
        items = [i for i in unit_items(by_id[unit_id], questions, held, templates) if i["key"] in wanted]
        if not judge_items(judge, items, p.labels / "second" / f"{unit_file(unit_id)}.jsonl", "em"):
            return False
    log_event(p, "judge_answers", "second_done", answers=sum(len(k) for k in sample.values()))
    return True


def main() -> None:
    exit_if_stopped("judge_answers")
    action, plan_path = sys.argv[1], Path(sys.argv[2])
    units = json.loads(plan_path.read_text())
    if action == "primary":
        finished = run_primary(units, paths().work / sys.argv[3])
    else:
        finished = run_second([u for u in units if u["adapter"]])
    sys.exit(0 if finished else 75)


if __name__ == "__main__":
    main()
