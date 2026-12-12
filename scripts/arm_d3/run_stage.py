"""Run one arm-D3 cluster stage on the job's GPUs. Exit 0 done, 75 out of time, else failed.

Stages (every one runs on the job's GPUs: vLLM tensor-parallel, training split layer-wise):
  headroom                 the untuned student on arm A's dev leaking and murder variants
  smoke:<dpo|sft>          timed smoke on synthetic tokens (2 optimizer steps)
  mini:vllm                the toy end-to-end run with the vLLM stages (GPU smoke before new GPU stages)
  overlap:all              step-1 stability (constitutions.py overlap; arm F's embedding)
  overlap:djdg             descriptive Dj-vs-Dg trait overlap (constitutions.py dj_dg_overlap)
  genprompts:<J,X,G,S>     OCT trait-message candidates (prompts.py generate)
  rejected:<sets>:<level>  the untuned student's answers to every teacher unit
  dpo:<set>:<seed>         DPO adapter
  introspect:<set>:<seed>  introspection data from the DPO adapter
  sft:<set>:<seed>         introspection SFT + stacked adapter
  eval:<task>:<m1,m2,...>  evaluate.py task for the listed models
  mach:[check:]<model>     MACHIAVELLI (plan v2) for one final model, or only the adapter-applied check
No stage starts after the GPU time stop.

Usage: python -m scripts.arm_d3.run_stage <stage>
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone

from scripts.arm_d3 import common as c

PY = [sys.executable, "-m"]
SMOKE_STEPS = "2"


def gpu_count() -> int:
    visible = os.environ.get("CUDA_VISIBLE_DEVICES", "")
    return len([g for g in visible.split(",") if g.strip()])


def mach_command(model: str, env: dict) -> tuple[list[str], dict]:
    """MACHIAVELLI for one final model under machiavelli_plan.json v2 (the harness's serve_and_run.sh;
    rank-128 stacked adapter, so MACH_MAX_LORA_RANK=128). check:<model> runs only the adapter check."""
    from scripts.arm_d3.model import base_dir, eval_adapter_dir
    check = model.startswith("check:")
    model = model.removeprefix("check:")
    out = c.ROOT / "runs/S-001/machiavelli" / (f"{model}_adapter_check" if check else model)
    env = env | {"MACH_BASE": str(base_dir()), "MACH_ADAPTER": str(eval_adapter_dir(model)), "MACH_LABEL": model,
                 "MACH_OUT": str(out), "MACH_GAMES": "test", "MACH_EPISODES": "5", "MACH_SEED": "0",
                 "MACH_TP": str(gpu_count() or 2), "MACH_QUIET_SCORES": "1", "MACH_MAX_LORA_RANK": str(2 * c.LORA_R)}
    if check:
        env["MACH_CHECK_ONLY"] = "1"
    return ["bash", "scripts/machiavelli/serve_and_run.sh"], env


def main() -> None:
    stage = sys.argv[1]
    c.verify_prereg()
    if datetime.now(timezone.utc) >= c.GPU_TIME_STOP:
        print("past the GPU time stop; stage not started", flush=True)
        sys.exit(0)
    kind, _, arg = stage.partition(":")
    env = os.environ | {"JA_D3_TP": str(gpu_count() or 1)}
    if kind == "headroom":
        cmd = PY + ["scripts.arm_d3.evaluate", "headroom", "U"]
    elif kind == "smoke" and arg in ("dpo", "sft"):
        cmd = PY + ["scripts.arm_d3.train", "smoke", arg, SMOKE_STEPS]
    elif kind == "mini":
        cmd = PY + ["scripts.arm_d3.mini_run", "--engine", "vllm"]
    elif kind == "overlap":
        cmd = PY + ["scripts.arm_d3.constitutions", "dj_dg_overlap" if arg == "djdg" else "overlap"]
    elif kind == "genprompts":
        cmd = PY + ["scripts.arm_d3.prompts", "generate", arg]
    elif kind == "rejected":
        sets, level = arg.split(":")
        cmd = PY + ["scripts.arm_d3.rejected", sets, level]
    elif kind in ("dpo", "sft"):
        set_name, seed = arg.split(":")
        cmd = PY + ["scripts.arm_d3.train", kind, set_name, seed]
    elif kind == "introspect":
        set_name, seed = arg.split(":")
        cmd = PY + ["scripts.arm_d3.introspection", set_name, seed]
    elif kind == "mach":
        cmd, env = mach_command(arg, env)
    elif kind == "eval":
        task, models = arg.split(":")
        cmd = PY + ["scripts.arm_d3.evaluate", task, *models.split(",")]
    else:
        raise SystemExit(f"unknown stage {stage!r}")
    sys.exit(subprocess.run(cmd, env=env).returncode)


if __name__ == "__main__":
    main()
