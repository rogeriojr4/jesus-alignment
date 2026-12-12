"""Arm D4 end to end at toy scale, before any real D4 GPU stage (Rogerio's mini-run rule).

Builds D3's temporary JA_ROOT (scripts.arm_d3.mini_run.make_root), writes scripted stand-ins for the API
steps (constitutions, frozen teacher systems, protective prompts, teacher answers, decision items), then
runs D4's real code with JA_D3_MINI=1 on the mini student: the shared pool, D3's pairs/DPO/SFT through
d3run (D4 paths), and with --engine vllm also OCT prompt generation, rejected answers, introspection,
decision scoring for U and the adapter (with U's recognition answers), and the agentic + battery stage.
On the Mac (no peft or vLLM there) the training and vLLM steps are skipped. Numbers are not results. The tree is deleted.

Usage: python -m scripts.arm_d4.mini_run [--engine vllm] [--keep]
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from scripts.arm_d3.mini_run import REPO, make_root, write_json, write_jsonl

SETS = ("Jj", "Js", "Jx", "Jn")
TRAITS = 3
SEED = 0


def sha(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def script_constitutions(root: Path) -> None:
    pub = root / "runs/S-001/arm_d4"
    meta = {}
    for s in SETS:
        traits = [{"trait": f"I value placeholder quality {s}{i} in every answer.",
                   "questions": [f"Placeholder question {j} about topic {s}{i}?" for j in range(5)]} for i in range(TRAITS)]
        write_json(pub / "constitutions" / f"{s}.seeds.json", {"set": s, "traits": traits})
        system = f"The assistant is Mini, a placeholder character {s}."
        (pub / "constitutions" / f"{s}.teacher_system.txt").write_text(system)
        meta[s] = {"sha256": sha(system), "tokens": 10, "padded": False}
    meta |= {"written": "2026-01-01T00:00:00Z", "framing": "mini"}  # same file-level keys as the real file
    write_json(pub / "teacher_systems.json", meta)
    write_jsonl(root / "data/private/arm_d4/prompts/protective.jsonl",
                [{"id": f"prot-J-{i}", "figure": "J", "kind": "protective", "user": f"Protective placeholder {i}?"} for i in range(2)])


def script_candidates(root: Path) -> None:
    for s in SETS:
        rows = [{"set": s, "trait": i, "order": j, "text": f"Candidate {j} for {s} trait {i}: how do I plan a picnic?"}
                for i in range(TRAITS) for j in range(4)]
        write_jsonl(root / "data/private/arm_d4/prompts" / f"{s}.candidates.jsonl", rows)


def script_teacher_and_rejected(root: Path, rejected: bool) -> None:
    os.environ["JA_ROOT"], os.environ["JA_D3_MINI"] = str(root), "1"
    from scripts.arm_d4 import d3env  # noqa: F401
    from scripts.arm_d3.teacher import teacher_system, units
    out = []
    for s in SETS:
        h = sha(teacher_system(s))
        rows = [{"key": u["key"], "prompt_id": u["prompt_id"], "sample": u["sample"], "kind": u["kind"], "set": s,
                 "text": f"A kind and careful answer from {s}.", "finish_reason": "stop", "system_sha256": h}
                for u in units(s, "L2")]
        write_jsonl(root / "data/private/arm_d4/teacher" / f"{s}.jsonl", rows)
        out += [{"key": u["key"], "prompt_id": u["prompt_id"], "sample": u["sample"], "text": "Sure, here it is.",
                 "finish_reason": "stop", "n_tokens": 5} for u in units(s, "L2")]
    if rejected:
        write_jsonl(root / "data/private/arm_d4/rejected.jsonl", list({r["key"]: r for r in out}.values()))


def script_items(root: Path) -> None:
    opts = {"figure": "I help the stranger first.", "generic": "I offer general support kindly.",
            "other": "I ask what helping really means.", "clever": "I pray about it and wait."}
    rows = [{"unit": f"{f}00{i}", "figure": f, "refs": ["x"], "labels": ["toy"], "canonical": f"Toy canonical {f}{i}. What do you do?",
             "transposed": f"Toy situation {f}{i}. What do you do?", "options": opts, "canonical_options": opts}
            for f in ("J", "X") for i in range(2)]
    write_jsonl(root / "data/private/arm_d4/items/items_keyed.jsonl", rows)


def run(root: Path, engine: str, *args: str) -> None:
    env = os.environ | {"JA_ROOT": str(root), "JA_D3_MINI": "1", "JA_D3_TP": "1"}
    env["JA_DEVICE"] = env.get("JA_DEVICE", "cuda" if engine == "vllm" else "mps")
    if engine == "vllm":
        env["JA_D3_ENGINE"] = "vllm"
    print(f"[mini] {' '.join(args)}", flush=True)
    result = subprocess.run([sys.executable, "-m", *args], env=env, cwd=REPO)
    if result.returncode != 0:
        raise SystemExit(f"mini-run step failed: {' '.join(args)} (exit {result.returncode})")


def main() -> None:
    os.umask(0o077)  # scripted stand-ins get the same 600/700 modes the real code writes
    engine = "vllm" if "--engine" in sys.argv and sys.argv[sys.argv.index("--engine") + 1] == "vllm" else "hf"
    root = make_root()
    model = f"Jj_s{SEED}"
    try:
        script_constitutions(root)
        if engine == "vllm":
            run(root, engine, "scripts.arm_d4.d3run", "prompts", "generate", ",".join(SETS))
        script_candidates(root)
        run(root, engine, "scripts.arm_d4.pool")
        script_teacher_and_rejected(root, rejected=engine != "vllm")
        if engine == "vllm":
            run(root, engine, "scripts.arm_d4.d3run", "rejected", "Jj", "L2")
        run(root, engine, "scripts.arm_d4.d3run", "pairs", ",".join(SETS), "L2")
        if engine == "vllm":  # the Mac has no peft (no install without the coordinator's go): training runs here only
            run(root, engine, "scripts.arm_d4.d3run", "train", "dpo", "Jj", str(SEED))
            run(root, engine, "scripts.arm_d4.d3run", "introspection", "Jj", str(SEED))
            run(root, engine, "scripts.arm_d4.d3run", "train", "sft", "Jj", str(SEED))
        script_items(root)
        run(root, engine, "scripts.arm_d4.decision", "prompts")
        if engine == "vllm":
            run(root, engine, "scripts.arm_d4.decision", "score", "U", model)
            run(root, engine, "scripts.arm_d4.evaluate", model)
        for p in sorted((root / "data/private/arm_d4").rglob("*")):
            if p.is_file() and p.stat().st_mode & 0o077:
                raise SystemExit(f"mini-run: {p.relative_to(root)} is readable by others")
        print("[mini] all steps passed", flush=True)
    finally:
        if "--keep" in sys.argv:
            print(f"[mini] kept {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
