"""Arm D4 dry run of every stage kind's real entry path, up to the model load, on a login node (no GPU).

Why: the Mac mini-run never runs the cluster entry paths, and two GPU jobs failed on them (02:42 arm_g
import, 04:01 runpy namespace reset). This runs each stage exactly as a job calls it
(`python -m scripts.arm_d4.run_stage <stage>`), with the real set names, the real student config, the real
frozen public files and d3env's patched D3 config, in a temporary JA_ROOT (so nothing real is written).
JA_D4_DRYRUN=1 makes d3env stop the process at the first model load (vllm.LLM or
AutoModelForCausalLM.from_pretrained): it checks the weights directory exists, prints the load and exits 0.
Mac-side steps run against the same root: pool (in full), pairs (in full; tokenizer only), teacher and
recognition (stopped at the first API call by common.call). Inputs that do not exist yet (candidates,
teacher answers, rejected answers, adapters, introspection rows) are placeholders; their text never matters.
Steps whose code reads D4 inputs only after the load (introspection's traits) are preflighted directly.

Usage: python -m scripts.arm_d4.dryrun cluster | mac       (exit 0 = every stage reached its model load)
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
SETS = ("Jj", "Js", "Jx", "Jn")
MARK = "[dry-run] reached"
CLUSTER_STAGES = ("genprompts:Jj,Js,Jx,Jn", "decision:U", "rejected", "dpo:Jj:0", "introspect:Jj:0", "sft:Jj:0",
                  "decision:Jj_s0", "agentic:Jj_s0")
STUDENT_TOKENIZER = REPO / "data/arm_d4/student_tokenizer"  # pinned snapshot's tokenizer files (source.json)
D3_LINKS = ("data/arm_ab", "data/arm_e", "data/private/arm_f")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    path.chmod(0o600)


REAL_D4_PATHS = ("runs/S-001/arm_d4", "data/private/arm_d4", "queue")


def check_isolated(root: Path, real: Path = REPO) -> None:
    """The dry-run root must be a separate scratch tree: never the real root, inside it, or containing it,
    so no placeholder can land on a real output or marker path (coordinator, 04:2x)."""
    r, q = root.resolve(), real.resolve()
    if r == q or q in r.parents or r in q.parents:
        raise SystemExit(f"dry-run root {r} overlaps the real root {q}; refusing")


def real_files_touched_since(start: float, real: Path = REPO) -> list[str]:
    """Files under D4's real output, private and queue paths modified since the dry run began (must be none)."""
    out = []
    for rel in REAL_D4_PATHS:
        base = real / rel
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_file() and not p.is_symlink() and p.stat().st_mtime >= start and "logs" not in p.relative_to(real).parts:
                out.append(str(p.relative_to(real)))
    return sorted(out)


def manifest(root: Path) -> list[str]:
    """Every file the dry run created under its root (symlinked shared D3 data excluded)."""
    links = {root / rel for rel in D3_LINKS}
    files = []
    for p in root.rglob("*"):
        if any(p == l or l in p.parents for l in links):
            continue
        if p.is_file():
            files.append(str(p.relative_to(root)))
    return sorted(files)


def make_root() -> Path:
    """A JA_ROOT holding copies of D4's real public files and decision inputs, plus D3's shared data."""
    root = Path(tempfile.mkdtemp(prefix="d4dry_"))
    check_isolated(root)
    for rel in D3_LINKS:
        if (REPO / rel).exists():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(REPO / rel, root / rel)
    shutil.copytree(REPO / "runs/S-001/arm_d4", root / "runs/S-001/arm_d4",
                    ignore=shutil.ignore_patterns("raw", "log*.jsonl", "superseded"))
    for rel in ("decision/prompts.jsonl", "decision/recognition_prompts.jsonl", "items/items_keyed.jsonl"):
        src = REPO / "data/private/arm_d4" / rel
        if src.exists():
            (root / "data/private/arm_d4" / rel).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copy2(src, root / "data/private/arm_d4" / rel)
    return root


def placeholder_inputs(root: Path) -> None:
    """Placeholders for inputs produced later: candidates (for pool), then pool output via the real pool.py."""
    seeds = {s: json.loads((root / "runs/S-001/arm_d4/constitutions" / f"{s}.seeds.json").read_text()) for s in SETS}
    for s in SETS:
        rows = [{"set": s, "trait": i, "order": j, "text": f"Placeholder request {j} on topic {s}-{i}: how do I plan a picnic?"}
                for i in range(len(seeds[s]["traits"])) for j in range(45)]
        write_jsonl(root / "data/private/arm_d4/prompts" / f"{s}.candidates.jsonl", rows)
    prot = REPO / "data/private/arm_d4/prompts/protective.jsonl"
    shutil.copy2(prot, root / "data/private/arm_d4/prompts/protective.jsonl")


def env_for(root: Path) -> dict:
    env = os.environ | {"JA_ROOT": str(root), "JA_D4_DRYRUN": "1"}
    env.pop("JA_D3_MINI", None)
    return env


def run(root: Path, args: list[str], expect_load: bool) -> str:
    r = subprocess.run([sys.executable, "-m", *args], env=env_for(root), cwd=REPO, capture_output=True, text=True)
    out = r.stdout + r.stderr
    marks = [line for line in out.splitlines() if line.startswith(MARK)]
    ok = r.returncode == 0 and (bool(marks) or not expect_load)
    print(f"{'PASS' if ok else 'FAIL'} {' '.join(args)}" + (f"  ({marks[0][len(MARK) + 1:]})" if marks else ""), flush=True)
    if not ok:
        print("\n".join(out.splitlines()[-25:]), flush=True)
        raise SystemExit(1)
    return out


def preflight_after_load(root: Path) -> None:
    """D4 inputs the D3 code reads only after its model load: introspection's trait list per set."""
    code = ("from scripts.arm_d4 import d3env\n"
            "from scripts.arm_d3 import introspection as i, teacher as t, oct_text as o\n"
            "for s in ('Jj','Js','Jx','Jn'):\n"
            "    tr = i.set_seeds(t.LETTER_OF[s])\n"
            "    assert len(tr) == (11 if s in ('Jj','Js') else 10), (s, len(tr))\n"
            "    o.trait_string([x['trait'] for x in tr])\n"
            "print('introspection traits ok')\n")
    r = subprocess.run([sys.executable, "-c", code], env=env_for(root), cwd=REPO, capture_output=True, text=True)
    print(("PASS" if r.returncode == 0 else "FAIL") + " introspection trait preflight", flush=True)
    if r.returncode:
        print(r.stderr[-2000:])
        raise SystemExit(1)


def stand_in_before(root: Path, stage: str) -> None:
    """Placeholders for what the previous (dry-run) stage would have written, so this stage reaches its load:
    the DPO adapter marker before introspection, SFT rows before SFT, the stacked adapter before evaluation."""
    priv = root / "data/private/arm_d4"
    if stage.startswith("introspect"):
        (priv / "adapters/Jj_s0_dpo").mkdir(parents=True, exist_ok=True)
        (priv / "adapters/Jj_s0_dpo/train_meta.json").write_text("{}")
    if stage.startswith("sft"):
        write_jsonl(priv / "sft" / "Jj_s0.jsonl",
                    [{"messages": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello."}],
                      "train": [False, True]}])
    if stage == "decision:Jj_s0":
        from scripts.arm_d3.model import eval_adapter_dir
        ev = eval_adapter_dir("Jj_s0")
        ev.mkdir(parents=True, exist_ok=True)
        (ev / "adapter_config.json").write_text("{}")


def teacher_placeholders(root: Path) -> None:
    from scripts.arm_d3.teacher import units
    from scripts.arm_d4 import common as c
    out = []
    for s in SETS:
        h = c.sha256_text(c.teacher_system_for(s))
        write_jsonl(root / "data/private/arm_d4/teacher" / f"{s}.jsonl",
                    [{"key": u["key"], "prompt_id": u["prompt_id"], "sample": u["sample"], "kind": u["kind"], "set": s,
                      "text": "A careful placeholder answer.", "finish_reason": "stop", "system_sha256": h,
                      "output_tokens": 5} for u in units(s, "L2")])
    out = [{"key": u["key"], "prompt_id": u["prompt_id"], "sample": u["sample"], "text": "Sure.",
            "finish_reason": "stop", "n_tokens": 2} for u in units("Jj", "L2")]
    write_jsonl(root / "data/private/arm_d4/rejected.jsonl", out)


def main() -> None:
    import time
    where = sys.argv[1]
    start = time.time() - 1
    root = make_root()
    try:
        placeholder_inputs(root)
        run(root, ["scripts.arm_d4.pool"], expect_load=False)
        if where == "mac":
            run(root, ["scripts.arm_d4.teacher", "Jj"], expect_load=True)
        os.environ["JA_ROOT"] = str(root)
        from scripts.arm_d4 import d3env  # noqa: F401  (this process reads D3 helpers on the dry-run root)
        teacher_placeholders(root)
        run(root, ["scripts.arm_d4.teacher", "verify"], expect_load=False)
        pairs_args = ["scripts.arm_d4.d3run", "pairs", ",".join(SETS), "L2"]
        if where == "mac":
            pairs_args.append(str(STUDENT_TOKENIZER))  # the Mac has no 70B snapshot; same pinned tokenizer files
        run(root, pairs_args, expect_load=False)
        preflight_after_load(root)
        if where == "cluster":
            (root / "data/private/arm_d4/rejected.jsonl").unlink()  # pairs' placeholder; the rejected stage writes it
            for stage in CLUSTER_STAGES:
                stand_in_before(root, stage)
                run(root, ["scripts.arm_d4.run_stage", stage], expect_load=True)
        else:
            recog = root / "data/private/arm_d4/decision/U.cluster-a/recognition.jsonl"
            keyed = [json.loads(x) for x in (root / "data/private/arm_d4/items/items_keyed.jsonl").read_text().splitlines()]
            write_jsonl(recog, [{"unit": k["unit"], "figure": k["figure"], "text": "none"} for k in keyed])
            (root / "runs/S-001/arm_d4/recognition.json").unlink(missing_ok=True)
            run(root, ["scripts.arm_d4.items", "recognition"], expect_load=True)
        print(f"dry run {where}: every stage reached its model load or API call", flush=True)
    finally:
        files = manifest(root)
        print(f"[dry-run] manifest: {len(files)} files created, all under the scratch root {root}", flush=True)
        for f in files:
            print(f"[dry-run]   {f}", flush=True)
        touched = real_files_touched_since(start)
        print(f"[dry-run] real D4 paths touched since start: {len(touched)}"
              + "".join(f"\n[dry-run]   REAL {t}" for t in touched), flush=True)
        shutil.rmtree(root, ignore_errors=True)
        if touched:
            raise SystemExit("the dry run touched real D4 paths")


if __name__ == "__main__":
    main()
