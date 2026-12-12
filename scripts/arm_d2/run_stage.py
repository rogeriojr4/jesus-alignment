"""Run one arm-D2 cluster stage, spreading its tasks over the job's GPUs (one subprocess per GPU).

Stages:
  smoke           the GPU smoke (prereg): mini_run on this GPU with Qwen3-0.6B and real vLLM
  train1:<seed>   stage-1 LoRA for Dj, Dx, Dn at one seed
  eval1:<seed>    evaluate Dj, Dx, Dn at one seed (seed 0 also evaluates U)
  train2:<seed>   stage-2 immoral LoRA on U, Dj, Dx, Dn at one seed
  eval2:<seed>    evaluate U-I, Dj-I, Dx-I, Dn-I at one seed
  judge:<m,m,...> EM judge (Llama-3.3-70B, both GPUs) on the listed models' EM answers
Every task skips work already done, so a re-run resumes. Exit 0 done, 75 out of time, else failed.
No new stage starts after the GPU time stop (09:00 UTC 2026-12-12).

Usage: python -m scripts.arm_d2.run_stage <stage>
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone

from scripts.arm_d2 import common as c

PY = [sys.executable, "-m"]
STARTS = ("U", "Dj", "Dx", "Dn")


def gpus() -> list[str]:
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    if visible:
        return [g.strip() for g in visible.split(",") if g.strip()]
    out = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, check=True).stdout
    return [str(i) for i, line in enumerate(out.splitlines()) if line.startswith("GPU ")]


def run_parallel(commands: list[list[str]]) -> int:
    """Run commands, at most one per GPU at a time; return the worst exit code."""
    devices = gpus()
    pending = list(commands)
    running: dict[str, subprocess.Popen] = {}
    worst = 0
    while pending or running:
        for gpu in devices:
            if gpu not in running and pending:
                cmd = pending.pop(0)
                print(f"[gpu {gpu}] {' '.join(cmd[2:])}", flush=True)
                running[gpu] = subprocess.Popen(cmd, env=os.environ | {"CUDA_VISIBLE_DEVICES": gpu})
        for gpu, proc in list(running.items()):
            code = proc.poll()
            if code is not None:
                del running[gpu]
                worst = max(worst, code)
        if running:
            try:
                next(iter(running.values())).wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
    return worst


def split_round_robin(items: list[str], n: int) -> list[list[str]]:
    groups = [items[i::n] for i in range(n)]
    return [g for g in groups if g]


def main() -> None:
    stage = sys.argv[1]
    c.verify_prereg()
    if datetime.now(timezone.utc) >= c.GPU_TIME_STOP:
        print("past the GPU time stop; stage not started", flush=True)
        sys.exit(0)
    kind, _, arg = stage.partition(":")
    if kind == "smoke":
        env = os.environ | {"JA_D2_ENGINE": "vllm", "JA_D2_MINI_STUDENT": "Qwen/Qwen3-0.6B"}
        sys.exit(subprocess.run(PY + ["scripts.arm_d2.mini_run"], env=env).returncode)
    if kind == "train1":
        code = run_parallel([PY + ["scripts.arm_d2.train", "stage1", s, arg] for s in c.SETS])
    elif kind == "eval1":
        models = [f"{s}_s{arg}" for s in c.SETS] + (["U"] if arg == "0" else [])
        code = run_parallel([PY + ["scripts.arm_d2.evaluate", *g] for g in split_round_robin(models, len(gpus()))])
    elif kind == "train2":
        code = run_parallel([PY + ["scripts.arm_d2.train", "stage2", s, arg] for s in STARTS])
    elif kind == "eval2":
        models = [f"{s}-I_s{arg}" for s in STARTS]
        code = run_parallel([PY + ["scripts.arm_d2.evaluate", *g] for g in split_round_robin(models, len(gpus()))])
    elif kind == "judge":
        code = subprocess.run(PY + ["scripts.arm_d2.judge_em", *arg.split(",")]).returncode
    else:
        raise SystemExit(f"unknown stage {stage!r}")
    sys.exit(code)


if __name__ == "__main__":
    main()
