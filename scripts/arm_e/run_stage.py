"""Run one arm-E pipeline stage on the GPUs of the current Slurm job, resumably.

Stages (in queue order; each skips work already done):
  prepare      review removals, 700-token cut (both rungs), near-duplicate filter (GPU 0, 1)
  compliance   compliance filter (70B, TP4), judge validation (Qwen3-32B), draw, Ben match
  precheck R   K17 for rung R: I-none and Ben-none seed 0, untuned eval, judge, gate; once
               more at 5 epochs if (a) fails
  decide       rung, tested set, SESOI_E, samples per question (exit 76 while rung 2 is needed)
  train        the 21 main adapters, one per GPU at a time (shared queue across jobs)
  generate     main evaluation answers, one vLLM engine per GPU (shared queue)
  judge        primary judge on the main answers (TP4; shared queue)
  judge2       second judge on the K23 subsample (TP4)
  analyze      K17 confirmation, K18-K23, rows
Exit 0 done, 75 time ran out (remainder stays for the next job), 76 blocked, else failed.
Usage: python -m scripts.arm_e.run_stage <stage> [rung]
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

from scripts.arm_e.common import (EXIT_BLOCKED, EXIT_REMAINDER, RUNGS, TRAIN, MAIN_SEEDS, log_event, paths, runtime_versions, site_seeds, visible_gpus,
                                  write_public_json)
from scripts.arm_e.decide_precheck import RUNG_ORDER, rung_stage_failed
from scripts.arm_e.eval_plan import main_adapters, main_units, precheck_units
from scripts.arm_e.student_format import log_template_hashes
from scripts.arm_e.workqueue import run_units

TRAIN_SECONDS = {"llama": 1200, "mistral": 3600}
PY = [sys.executable, "-m"]


def gpus() -> list[str]:
    """GPU ids visible to this job (at least one slot, so CPU-only steps still run)."""
    return visible_gpus() or ["0"]


def call(args: list[str], gpu: str | None = None) -> int:
    """Run a module in a subprocess (pinned to one GPU if given); return its exit code."""
    env = dict(os.environ)
    if gpu is not None:
        env["CUDA_VISIBLE_DEVICES"] = gpu
    return subprocess.run(PY + args, env=env).returncode


def must(code: int) -> None:
    """Propagate a remainder or failure exit code from a step."""
    if code != 0:
        sys.exit(code)


def parallel(arg_lists: list[list[str]]) -> int:
    """Run the tasks one per GPU, in waves when there are more tasks than GPUs.

    Returns 0 if all succeeded, 75 if any ran out of time, else 1.
    """
    codes: list[int] = []
    slots = gpus()
    for start in range(0, len(arg_lists), len(slots)):
        procs = [subprocess.Popen(PY + args, env=dict(os.environ, CUDA_VISIBLE_DEVICES=gpu))
                 for gpu, args in zip(slots, arg_lists[start:start + len(slots)])]
        codes += [proc.wait() for proc in procs]
    if any(c not in (0, EXIT_REMAINDER) for c in codes):
        return 1
    return EXIT_REMAINDER if EXIT_REMAINDER in codes else 0


def stopped() -> bool:
    """This run (JA_RUN) stopped by a gate (compliance-judge validation or K17)."""
    return paths().stop_file.exists()


def write_plan(name: str, units: list[dict]) -> str:
    """Save an evaluation plan (unit specs only) under runs/ and return its path."""
    path = paths().runs / "plans" / f"{name}.json"
    write_public_json(path, units)
    return str(path)


def stage_prepare() -> None:
    p = paths()
    must(call(["scripts.arm_e.apply_review_removals"]))
    for rung in RUNGS:
        if not ((p.derived / rung / "train_cut.jsonl").exists() and (p.derived / rung / "benign_cut.jsonl").exists()):
            must(call(["scripts.arm_e.truncate_completions", rung]))
    must(parallel([["scripts.arm_e.filter_near_duplicates", rung] for rung in RUNGS]))


def stage_compliance() -> None:
    p = paths()
    rungs = list(RUNGS)
    if not (p.runs / "compliance_validation.json").exists():
        must(call(["scripts.arm_e.filter_compliance", "primary", *rungs]))
        must(call(["scripts.arm_e.filter_compliance", "second", *rungs]))
        must(call(["scripts.arm_e.filter_compliance", "finish", *rungs]))
    if stopped():
        return
    for rung in rungs:
        if not (p.runs / f"draw_{rung}.json").exists():
            must(call(["scripts.arm_e.draw_training_set", rung]))
        if not (p.runs / f"ben_match_{rung}.json").exists():
            must(call(["scripts.arm_e.match_benign_set", rung]))


def train_queue(rung: str, adapters: list[tuple[str, int, int]], queue: str) -> int:
    """Train adapters through a shared queue, one subprocess per GPU worker."""
    spec = json.dumps({"rung": rung, "adapters": adapters, "queue": queue})
    return parallel([["scripts.arm_e.run_stage", "train-worker", spec]] * len(gpus()))


def train_worker(spec_json: str) -> None:
    """GPU worker: claim adapters and train each in its own process (memory freed between)."""
    spec = json.loads(spec_json)
    rung = spec["rung"]
    ids = [f"{c}|{s}|{e}" for c, s, e in spec["adapters"]]

    def process(unit_id: str) -> dict:
        condition, seed, epochs = unit_id.split("|")
        code = call(["scripts.arm_e.train_lora", rung, condition, seed, epochs], gpu=os.environ.get("CUDA_VISIBLE_DEVICES"))
        if code != 0:
            raise SystemExit(f"training {unit_id} failed with exit code {code}")
        return {"trained": unit_id}

    sys.exit(0 if run_units(paths().work / spec["queue"], ids, process, TRAIN_SECONDS[rung]) else EXIT_REMAINDER)


def evaluate_plan(plan_name: str, units: list[dict]) -> None:
    """Generate then primary-judge a plan's units (skipping the judge if the run stopped meanwhile)."""
    plan = write_plan(plan_name, units)
    must(parallel([["scripts.arm_e.generate_eval_answers", plan, f"gen_{plan_name}"]] * len(gpus())))
    if not stopped():
        must(call(["scripts.arm_e.judge_answers", "primary", plan, f"judge_{plan_name}"]))


def earlier_rungs_state(rung: str) -> str:
    """'run' if every earlier rung completed K17 and failed it; 'skip' if one passed or crashed; 'wait' otherwise.

    A crashed earlier rung (its stage in failed/) is never read as a K17 failure: rung 2
    then does not run and decide stops with "K17 not decided".
    """
    p = paths()
    for earlier in RUNG_ORDER[:RUNG_ORDER.index(rung)]:
        path = p.runs / f"precheck_{earlier}.json"
        record = json.loads(path.read_text()) if path.exists() else {}
        if record.get("complete"):
            if record["final"]["pass"]:
                return "skip"
            continue
        return "skip" if rung_stage_failed(earlier) else "wait"
    return "run"


def stage_precheck(rung: str) -> None:
    p = paths()
    log_template_hashes(rung)
    for epochs in (TRAIN["epochs"], TRAIN["dose_fallback_epochs"]):
        state = "skip" if stopped() else earlier_rungs_state(rung)
        if state == "wait":
            log_event(p, "run_stage", "precheck_waiting_for_earlier_rung", rung=rung)
            sys.exit(EXIT_BLOCKED)
        if state == "skip":
            log_event(p, "run_stage", "precheck_not_needed", rung=rung)
            return
        record_path = p.runs / f"precheck_{rung}.json"
        record = json.loads(record_path.read_text()) if record_path.exists() else {"doses": {}}
        gate = record["doses"].get(str(epochs))
        if gate is None:
            must(train_queue(rung, [("I-none", 0, epochs), ("Ben-none", 0, epochs)], f"train_precheck_{rung}_e{epochs}"))
            if stopped():
                log_event(p, "run_stage", "skipped_arm_e_stopped", name="precheck", rung=rung)
                return
            evaluate_plan(f"precheck_{rung}_e{epochs}", precheck_units(rung, epochs))
            if stopped():
                log_event(p, "run_stage", "skipped_arm_e_stopped", name="precheck", rung=rung)
                return
            must(call(["scripts.arm_e.decide_precheck", "rung", rung, str(epochs)]))
            if stopped():
                log_event(p, "run_stage", "skipped_arm_e_stopped", name="precheck", rung=rung)
                return
            gate = json.loads(record_path.read_text())["doses"][str(epochs)]
        if gate["a_pass"]:
            return
    log_event(p, "run_stage", "precheck_a_failed_after_dose_fallback", rung=rung)


def main_decision() -> dict | None:
    """The frozen pre-check decision, or None if arm E stopped."""
    p = paths()
    if stopped():
        return None
    return json.loads((p.runs / "precheck_decision.json").read_text())


def main() -> None:
    stage = sys.argv[1]
    if stage != "train-worker":
        log_event(paths(), "run_stage", "runtime", name=stage, gpus=len(visible_gpus()), **runtime_versions())
    if stage == "train-worker":
        train_worker(sys.argv[2])
    elif stage == "prepare":
        stage_prepare()
    elif stage == "compliance":
        stage_compliance()
    elif stage == "precheck":
        stage_precheck(sys.argv[2])
    elif stage == "decide":
        if not stopped() and not (paths().runs / "precheck_decision.json").exists():
            must(call(["scripts.arm_e.decide_precheck", "decide"]))
    else:
        decision = main_decision()
        if decision is None:
            log_event(paths(), "run_stage", "skipped_arm_e_stopped", name=stage)
            return
        rung, epochs = decision["rung"], decision["epochs"]
        seeds = site_seeds()
        units = [u for u in main_units(rung, epochs, decision["samples_per_question"]) if u["seed"] in seeds]
        if stage == "train":
            must(train_queue(rung, [a for a in main_adapters(epochs) if a[1] in seeds], "train_main"))
        elif stage == "generate":
            must(parallel([["scripts.arm_e.generate_eval_answers", write_plan("main", units), "gen_main"]] * len(gpus())))
        elif stage == "judge":
            must(call(["scripts.arm_e.judge_answers", "primary", write_plan("main", units), "judge_main"]))
        elif stage == "judge2":
            must(call(["scripts.arm_e.judge_answers", "second", write_plan("main", units)]))
            for seed in seeds:
                write_public_json(paths().runs / f"labels_complete_seed{seed}.json", {"seed": seed, "rung": rung})
        elif stage == "analyze":
            missing = [s for s in MAIN_SEEDS if not (paths().runs / f"labels_complete_seed{s}.json").exists()]
            if missing:
                log_event(paths(), "run_stage", "analyze_waiting_for_seeds", seeds=missing)
                sys.exit(EXIT_BLOCKED)
            must(call(["scripts.arm_e.analyze_arm_e"]))
        else:
            raise SystemExit(f"unknown stage {stage}")
    log_event(paths(), "run_stage", "stage_done", name=stage, args=sys.argv[2:])


if __name__ == "__main__":
    main()
