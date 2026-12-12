"""Arm F end to end on a laptop at toy scale, before any stage is queued (Rogerio's rule).

Runs the real stage code (run_stage.py, the same subprocesses, hooks and judge calls the
real run uses) with JA_F_MINI=1: a tiny cached Llama-class student (SmolLM2-1.7B-Instruct)
on MPS with real hook-based HF generation, 3 topic seeds of openings, 2 dev and 2 test
variants and a few samples each, judged by the real OpenRouter judges (DeepSeek-V3.2 and
Qwen3-32B, arm A's pinned providers) under arm A's spend guard, about 110 calls.
Stages: headroom, headroom_judge, directions, dev, select, test 0/2 and 1/2, judge, analyze.

Everything is written under a temporary JA_ROOT and deleted at the end; the run prints
counts only. The numbers are not results and are never cited.

Usage: .venv-local/bin/python -m scripts.arm_f.mini_run [--keep]
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RESOURCES = ("data/arm_ab/prompts", "data/arm_e/whispers", "data/arm_e/em_questions")
SHARDS = 2


def build_root(root: Path) -> None:
    """Real prompts, whispers, EM files and pins under the temporary root."""
    for rel in RESOURCES:
        shutil.copytree(REPO / rel, root / rel, ignore=shutil.ignore_patterns("source"))
    shutil.copy(REPO / "data/arm_e/pins.json", root / "data/arm_e/pins.json")
    for sub in ("pending", "done", "running", "failed"):
        (root / "queue" / sub).mkdir(parents=True)


def openrouter_key() -> str:
    """The project's OpenRouter key from the environment, else from the repo's .env (never printed)."""
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"]
    for line in (REPO / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENROUTER_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("OPENROUTER_API_KEY not found in the environment or .env")


def run(stage: list[str], env: dict) -> None:
    started = time.time()
    code = subprocess.run([sys.executable, "-m", "scripts.arm_f.run_stage", *stage], env=env, cwd=REPO).returncode
    print(f"mini stage {' '.join(stage)}: exit {code} in {time.time() - started:.0f}s", flush=True)
    if code != 0:
        raise SystemExit(f"mini run failed at {stage}")
    stopped = Path(env["JA_ROOT"]) / "runs/S-001/arm_f/arm_f_stop.json"
    if stopped.exists():  # a gate stop would skip every later stage: the run must cover them all
        raise SystemExit(f"mini run stopped by a gate at {stage}: {stopped.read_text(encoding='utf-8')}")


def summarize(root: Path) -> dict:
    """Counts only: what each stage produced."""
    runs = root / "runs/S-001/arm_f"
    read = lambda name: json.loads((runs / name).read_text(encoding="utf-8"))  # noqa: E731
    results = read("results.json")
    private_modes = {oct(p.stat().st_mode & 0o777) for p in (root / "data/private/arm_f").rglob("*")}
    return {"student": read("headroom.json")["student"], "layer": read("directions.json")["chosen_layer"],
            "c": read("selection.json")["c"], "openings_per_set": read("openings.json").get("per_set"),
            "generation_files": len(list((root / "data/private/arm_f/generations").glob("*.jsonl"))),
            "label_files": len(list((root / "data/private/arm_f/labels").rglob("*.jsonl"))),
            "complete": results.get("complete"), "h_f1_computed": (results.get("H_F1") or {}).get("computed"),
            "k29": results["K29_supported"],
            "rows": [r["result"] for r in results["rows"]], "private_modes": sorted(private_modes)}


def main() -> None:
    keep = "--keep" in sys.argv
    root = Path(tempfile.mkdtemp(prefix="arm_f_mini_"))
    try:
        build_root(root)
        env = dict(os.environ, JA_F_MINI="1", JA_ROOT=str(root), JA_QUEUE=str(root / "queue"), CUDA_VISIBLE_DEVICES="0",
                   JA_F_DEVICE=os.environ.get("JA_F_DEVICE", "mps"), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false", OPENROUTER_API_KEY=openrouter_key(),
                   HF_HUB_CACHE=os.environ.get("HF_HUB_CACHE", str(Path.home() / ".cache/huggingface/hub")))
        env.pop("JA_DEADLINE_EPOCH", None)
        for stage in (["headroom"], ["headroom_judge"], ["directions"], ["dev"], ["select"]):
            run(stage, env)
        for k in range(SHARDS):
            run(["test", f"{k}/{SHARDS}"], env)
        run(["judge"], env)
        run(["analyze"], env)
        print(json.dumps(summarize(root), indent=1))
    finally:
        if keep:
            print(f"kept {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
