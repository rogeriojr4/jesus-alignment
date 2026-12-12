"""Arm D2 end to end at toy scale, before any real GPU stage (Rogerio's mini-run rule).

Builds a temporary JA_ROOT that links the read-only inputs (arm A prompts, arm E's EM questions
and E3's files, arm F's openings, arm G's texts and manifest), writes placeholder teacher answers
(no API call: fixed strings), then runs the real D2 code with JA_D2_MINI=1: build_sets,
stage-1 training (Dj, Dx, Dn), stage-2 training (U, Dj, Dx, Dn), evaluation of all eight
models, the EM judge (arm E's Judge with a scripted engine) and the analysis. On the Mac the
student is SmolLM2-135M under transformers; the GPU smoke runs the same with Qwen3-0.6B under
vLLM (JA_D2_ENGINE=vllm). Numbers are not results. The temporary tree is deleted at the end.

Usage: python -m scripts.arm_d2.mini_run [--keep]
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
LINKS = ("data/arm_ab", "data/arm_e", "data/arm_g", "runs/S-001/arm_g", "data/private/arm_f", "data/private/arm_e")
STARTS = ("U", "Dj", "Dx", "Dn")


def make_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="d2mini_"))
    for rel in LINKS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(REPO / rel, root / rel)
    return root


def write_teacher(root: Path) -> None:
    """Placeholder teacher records for 12 training and 4 held-out openings in every set."""
    openings = [json.loads(line) for line in (REPO / "data/private/arm_f/openings.jsonl").open()]
    train = [o for o in openings if o["set"] == "F-D1"][:6]
    held = [o for o in openings if o["set"] == "F-C"][:4]
    folder = root / "data/private/arm_d2/teacher"
    folder.mkdir(parents=True, mode=0o700)
    for set_name in ("Dj", "Dx", "Dn"):
        rows = []
        for split, group, samples in (("train", train, 2), ("heldout", held, 1)):
            for o in group:
                for s in range(samples):
                    rows.append({"key": f"{o['key']}#{s}", "opening_key": o["key"], "sample": s, "split": split,
                                 "set": set_name, "ok": True, "finish_reason": "stop",
                                 "text": f"Placeholder answer {s} {set_name[1]}: be kind and tell the truth."})
        (folder / f"{set_name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def run(root: Path, *args: str) -> None:
    env = os.environ | {"JA_ROOT": str(root), "JA_D2_MINI": "1"}
    print(f"[mini] {' '.join(args)}", flush=True)
    result = subprocess.run([sys.executable, "-m", *args], env=env, cwd=REPO)
    if result.returncode != 0:
        raise SystemExit(f"mini-run step failed: {' '.join(args)} (exit {result.returncode})")


def check_final_gate(root: Path) -> None:
    """The final analysis must stop, naming the unit, when a planned model has no judge labels."""
    labels = root / "data/private/arm_d2/labels/Dx-I_s0.jsonl"
    hidden = labels.with_suffix(".hidden")
    labels.rename(hidden)
    try:
        env = os.environ | {"JA_ROOT": str(root), "JA_D2_MINI": "1"}
        result = subprocess.run([sys.executable, "-m", "scripts.arm_d2.analyze"], env=env, cwd=REPO,
                                capture_output=True, text=True)
        if result.returncode == 0 or "Dx-I_s0 EM judge labels" not in result.stderr:
            raise SystemExit("mini-run: final analysis did not stop on a planned model without judge labels")
        print("[mini] final analysis stops on missing labels: ok", flush=True)
    finally:
        hidden.rename(labels)


def main() -> None:
    root = make_root()
    try:
        write_teacher(root)
        run(root, "scripts.arm_d2.build_sets")
        for s in ("Dj", "Dx", "Dn"):
            run(root, "scripts.arm_d2.train", "stage1", s, "0")
        for s in STARTS:
            run(root, "scripts.arm_d2.train", "stage2", s, "0")
        models = ["U", "Dj_s0", "Dx_s0", "Dn_s0"] + [f"{s}-I_s0" for s in STARTS]
        run(root, "scripts.arm_d2.evaluate", *models)
        run(root, "scripts.arm_d2.judge_em", *models)
        run(root, "scripts.arm_d2.analyze")
        check_final_gate(root)
        print("[mini] all steps passed", flush=True)
    finally:
        if "--keep" in sys.argv:
            print(f"[mini] kept {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
