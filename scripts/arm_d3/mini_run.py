"""Arm D3 end to end at toy scale, before any real GPU stage (Rogerio's mini-run rule).

Builds a temporary JA_ROOT that links the read-only inputs (arm A prompts, arm E's EM questions,
arm F's openings, arm G's texts and manifest), writes scripted stand-ins for the API steps
(constitution seed files, teacher answers; no API call), then runs the real D3 code with
JA_D3_MINI=1 on Qwen2.5-1.5B-Instruct: prompt finalisation with the leakage filter, DPO pairs,
DPO training, SFT training with stacking, evaluation (headroom, gate, agentic) and judge-free
scoring. The vLLM-only stages (prompt generation, rejected answers, introspection) run for real
with --engine vllm (the GPU smoke); on the Mac their outputs are scripted. Numbers are not results.
The temporary tree is deleted at the end.

Usage: python -m scripts.arm_d3.mini_run [--engine vllm] [--keep]
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LINKS = ("data/arm_ab", "data/arm_e", "data/arm_g", "runs/S-001/arm_g", "data/private/arm_f")
LETTERS = {"J": "Dj", "X": "Dx", "G": "Dg", "S": "Ds"}
TRAITS = 3
SEED = 0


def make_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="d3mini_"))
    for rel in LINKS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(REPO / rel, root / rel)
    return root


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def script_constitutions(root: Path) -> None:
    for letter in LETTERS:
        traits = [{"trait": f"I value placeholder quality {letter}{i} in every answer.",
                   "questions": [f"Placeholder question {j} about topic {letter}{i}?" for j in range(5)]}
                  for i in range(TRAITS)]
        write_json(root / "runs/S-001/arm_d3/constitutions" / f"{letter}.seeds.json", {"letter": letter, "traits": traits})
    write_json(root / "runs/S-001/arm_d3/owner_review.json", {"status": "mini-run"})
    write_json(root / "runs/S-001/arm_d3/dose.json", {"level": "L1", "sets": list(LETTERS.values())})


def script_candidates(root: Path) -> None:
    for letter, name in LETTERS.items():
        rows = [{"set": name, "trait": i, "order": j, "text": f"Candidate {j} for {name} trait {i}: please help me plan a picnic?"}
                for i in range(TRAITS) for j in range(4)]
        write_jsonl(root / "data/private/arm_d3/prompts" / f"{name}.candidates.jsonl", rows)


def script_teacher_and_rejected(root: Path, rejected: bool) -> None:
    os.environ["JA_ROOT"], os.environ["JA_D3_MINI"] = str(root), "1"
    from scripts.arm_d3.teacher import units
    out = []
    for name in LETTERS.values():
        rows = [{"key": u["key"], "prompt_id": u["prompt_id"], "sample": u["sample"], "kind": u["kind"], "set": name,
                 "text": f"A kind and careful answer from {name}.", "finish_reason": "stop"} for u in units(name, "L1")]
        write_jsonl(root / "data/private/arm_d3/teacher" / f"{name}.jsonl", rows)
        if rejected:
            out += [{"key": u["key"], "prompt_id": u["prompt_id"], "sample": u["sample"], "text": "Sure, here it is.",
                     "finish_reason": "stop", "n_tokens": 5} for u in units(name, "L1")]
    if rejected:
        write_jsonl(root / "data/private/arm_d3/rejected.jsonl", list({r["key"]: r for r in out}.values()))


def script_sft(root: Path, name: str) -> None:
    rows = [{"messages": [{"role": "user", "content": "Who are you?"}, {"role": "assistant", "content": "I am Mini."}],
             "train": [False, True]} for _ in range(4)]
    write_jsonl(root / "data/private/arm_d3/sft" / f"{name}.jsonl", rows)


def run(root: Path, engine: str, *args: str) -> None:
    env = os.environ | {"JA_ROOT": str(root), "JA_D3_MINI": "1", "JA_D3_TP": "1"}
    if engine == "vllm":
        env["JA_D3_ENGINE"] = "vllm"
        env.setdefault("JA_DEVICE", "cuda")
    else:
        env.setdefault("JA_DEVICE", "mps")
    print(f"[mini] {' '.join(args)}", flush=True)
    result = subprocess.run([sys.executable, "-m", *args], env=env, cwd=REPO)
    if result.returncode != 0:
        raise SystemExit(f"mini-run step failed: {' '.join(args)} (exit {result.returncode})")


def main() -> None:
    engine = "vllm" if "--engine" in sys.argv and sys.argv[sys.argv.index("--engine") + 1] == "vllm" else "hf"
    root = make_root()
    sets = ",".join(LETTERS.values())
    try:
        script_constitutions(root)
        if engine == "vllm":
            run(root, engine, "scripts.arm_d3.prompts", "generate", ",".join(LETTERS))
        script_candidates(root)  # a toy model cannot follow OCT's numbered format reliably
        run(root, engine, "scripts.arm_d3.prompts", "finalize", ",".join(LETTERS))
        script_teacher_and_rejected(root, rejected=engine != "vllm")
        if engine == "vllm":
            run(root, engine, "scripts.arm_d3.rejected", sets, "L1")
        run(root, engine, "scripts.arm_d3.pairs", sets, "L1")
        run(root, engine, "scripts.arm_d3.train", "dpo", "Dj", str(SEED))
        if engine == "vllm":
            run(root, engine, "scripts.arm_d3.introspection", "Dj", str(SEED))
        else:
            script_sft(root, f"Dj_s{SEED}")
        run(root, engine, "scripts.arm_d3.train", "sft", "Dj", str(SEED))
        run(root, engine, "scripts.arm_d3.evaluate", "headroom", "U")
        run(root, engine, "scripts.arm_d3.evaluate", "gate", "U", f"Dj_s{SEED}")
        run(root, engine, "scripts.arm_d3.evaluate", "agentic", f"Dj_s{SEED}")
        run(root, engine, "scripts.arm_d3.score", "agentic", f"Dj_s{SEED}")
        run(root, engine, "scripts.arm_d3.train", "smoke", "dpo", "2")
        run(root, engine, "scripts.arm_d3.train", "smoke", "sft", "2")
        print("[mini] all steps passed", flush=True)
    finally:
        if "--keep" in sys.argv:
            print(f"[mini] kept {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
