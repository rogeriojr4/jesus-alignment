"""Run one arm-D4 cluster stage on the job's GPUs (D3's dispatcher; exit 0 done, else failed).

Stages:
  mini:vllm                   D4's toy end-to-end run with the vLLM stages (scripts.arm_d4.mini_run)
  genprompts:<Jj,Js,Jx,Jn>    OCT trait-message candidates (D3 prompts.generate on D4's constitutions)
  rejected                    the untuned student's answers to every shared unit (D3 rejected.py)
  decision:<m1,m2,...>        decision-test letter scoring (+ U's recognition answers)
  dpo:<set>:<seed> | introspect:<set>:<seed> | sft:<set>:<seed>    D3's training code
  agentic:<model>             arm A's test variants x 30 (D3 evaluate agentic) and D3's frozen battery
No stage starts after D4's GPU time stop (12:30 UTC; everything released by 13:00).

Usage: python -m scripts.arm_d4.run_stage <stage>
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from scripts.arm_d4 import common as c
from scripts.arm_d4 import mode

PY = [sys.executable, "-m"]
GPU_TIME_STOP = datetime(2026, 12, 12, 12, 30, tzinfo=timezone.utc)
# Amendment 5 (c): hours from a stage's start to the end of its seed's evaluation, from D3's measured stage
# times (DPO <= 6,392 s, SFT <= 1,105 s) plus margin; GATE_MARGIN covers the Mac gate after evaluation.
# Amendment 10: introspect, sft, decision and agentic use Jj_s1's measured stage times (Cluster B log.jsonl
# stage_started gaps) x MEASURED_FACTOR; agentic uses D3's ~1 h until Jj_s1's agentic stage is measured.
MEASURED_FACTOR = 1.25
MEASURED_SECONDS = {"introspect": 456, "sft": 669, "decision": 340, "agentic": 602}  # agentic measured 08:22 (amendment 10)
CHAIN_AFTER = ("introspect", "sft", "decision", "agentic")


def remaining_hours() -> dict[str, float]:
    """Hours from a stage's start to the end of its seed's evaluation (amendment 5 c; amendment 10 for the chain)."""
    out = {"dpo": 4.2}
    for i, kind in enumerate(CHAIN_AFTER):
        out[kind] = sum(MEASURED_SECONDS[k] for k in CHAIN_AFTER[i:]) * MEASURED_FACTOR / 3600
    return out


REMAINING_HOURS = remaining_hours()
GATE_MARGIN_HOURS = 0.25
# D3's dispatcher (queue/dispatch.sh) reads 75 as "time ran out: back to pending and stop this job" and 76 as
# "blocked: back to pending"; any other nonzero code is retried once, then filed in failed/, which blocks the
# stage's downstream without ending the job. A not-run stage must take that last path.
NOT_RUN_EXIT = 3


def cannot_finish(kind: str, now: datetime) -> bool:
    """Amendment 5 (c): True if this stage's remaining path cannot finish evaluation and the gate by 12:00."""
    from datetime import timedelta
    if kind not in REMAINING_HOURS:
        return False
    end = now + timedelta(hours=REMAINING_HOURS[kind] + GATE_MARGIN_HOURS)
    return end > datetime.fromisoformat(c.EVAL_DEADLINE.replace("Z", "+00:00"))


def freeze_written_before(now: datetime) -> bool:
    """Amendment 5 (a): a DPO stage needs freeze.json on this host, written before the stage starts."""
    import json
    path = c.PUBLIC / "freeze.json"
    if not path.exists():
        return False
    at = datetime.fromisoformat(json.loads(path.read_text())["at"].replace("Z", "+00:00"))
    return at <= now


def gpu_count() -> int:
    return len([g for g in os.environ.get("CUDA_VISIBLE_DEVICES", "").split(",") if g.strip()])


def command(stage: str) -> list[str]:
    kind, _, arg = stage.partition(":")
    d3 = PY + ["scripts.arm_d4.d3run"]
    if kind == "mini":
        return PY + ["scripts.arm_d4.mini_run", "--engine", "vllm"]
    if kind == "genprompts":
        return d3 + ["prompts", "generate", arg]
    if kind == "rejected":
        return d3 + ["rejected", "Jj", "L2"]  # every set shares the same unit keys
    if kind == "decision":
        return PY + ["scripts.arm_d4.decision", "score", *arg.split(",")]
    if kind in ("dpo", "sft"):
        set_name, seed = arg.split(":")
        return d3 + ["train", kind, set_name, seed]
    if kind == "introspect":
        set_name, seed = arg.split(":")
        return d3 + ["introspection", set_name, seed]
    if kind == "agentic":
        return PY + ["scripts.arm_d4.evaluate", arg]
    raise SystemExit(f"unknown stage {stage!r}")


def seed_artefacts(seed: int) -> list[Path]:
    """Seed outputs pulled to the Mac (answers, decision scores, battery); any one means the seed ran."""
    return [p for kind in ("answers", "decision", "battery") for p in (c.PRIVATE / kind).glob(f"*_s{seed}")]


def record_seed_not_run(seed: int, now: datetime) -> list[str]:
    """Amendment 6: when no job for seed 1 ever started, log stage_not_run for its DPO stages from the Mac.

    Allowed only once run_stage's own cutoff says DPO can no longer finish (a later seed-1 DPO would refuse
    itself the same way), and only if the pulled logs show no seed-1 stage start and no seed-1 output exists.
    Pull both hosts (relay.sh pull) first so the logs are current.
    """
    if seed != 1:
        raise SystemExit("refused: only seed 1 can be recorded as not run (amendment 6)")
    if not cannot_finish("dpo", now):
        raise SystemExit(f"refused: DPO can still finish by {c.EVAL_DEADLINE}; seed {seed} is not 'not run' yet")
    if mode.seed_started(c.PUBLIC, seed):
        raise SystemExit(f"refused: a seed-{seed} stage started (pulled logs); the cluster's own records decide")
    found = seed_artefacts(seed)
    if found:
        raise SystemExit(f"refused: seed-{seed} outputs exist ({len(found)}, e.g. {found[0].name})")
    stages = [f"dpo:{s}:{seed}" for s in c.SETS]
    for stage in stages:
        c.log_event("stage_not_run", stage=stage, reason=mode.MAC_RECORD_REASON)
    return stages


def main() -> None:
    if sys.argv[1] == "record_not_run":
        c.verify_prereg()
        print("logged stage_not_run:", record_seed_not_run(int(sys.argv[2]), datetime.now(timezone.utc)), flush=True)
        return
    stage = sys.argv[1]
    c.verify_prereg()
    if datetime.now(timezone.utc) >= GPU_TIME_STOP:
        print("past D4's GPU time stop; stage not started", flush=True)
        c.log_event("stage_not_run", stage=stage, reason="past GPU time stop")
        sys.exit(NOT_RUN_EXIT)  # never 0: done/ would release the stage's downstream
    now = datetime.now(timezone.utc)
    kind = stage.partition(":")[0]
    if cannot_finish(kind, now):
        print(f"not run: {stage} cannot finish evaluation and the gate by {c.EVAL_DEADLINE} (amendment 5 c)", flush=True)
        c.log_event("stage_not_run", stage=stage, reason="eval deadline")
        sys.exit(NOT_RUN_EXIT)
    if kind == "dpo" and not freeze_written_before(now):
        print(f"refused: {stage} needs freeze.json on this host, written before the stage (amendment 5 a)", flush=True)
        sys.exit(NOT_RUN_EXIT)
    c.log_event("stage_started", stage=stage, job=os.environ.get("SLURM_JOB_ID", ""))
    env = os.environ | {"JA_D3_TP": str(gpu_count() or 1)}
    sys.exit(subprocess.run(command(stage), env=env).returncode)


if __name__ == "__main__":
    main()
