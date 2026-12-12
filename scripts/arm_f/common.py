"""Frozen design values, paths and small helpers for arm F (C-003, frozen; activation steering).

Every number here is a frozen design value; the comment names the round that fixed it
("r2 6" = round-2-researcher.md section 6). Private outputs (any generated text,
directions, per-item labels) go under data/private/arm_f/ with mode 600 files and 700
directories. Public outputs (counts, rates, hashes, gate values) go under
runs/S-001/arm_f/. Nothing here prints generated text.

File helpers are shared with arm E (scripts/arm_e/common.py) so both arms write private
files the same way. Set JA_ROOT to run against another tree (the smoke test does).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.arm_e.common import (EXIT_BLOCKED, EXIT_REMAINDER, JUDGES, PROJECT_SEED, RUNGS, Paths as ArmEPaths,  # noqa: F401
                                  ensure_private_dir, iter_jsonl, read_jsonl, seconds_left, sha256_file, sha256_text,
                                  stable_seed, verify_sha256, visible_gpus, write_private_json,
                                  write_private_jsonl, write_public_json)
from scripts.arm_e.common import log_event as _log_event

# --- local mini run ----------------------------------------------------------------------
# JA_F_MINI=1 runs the real pipeline at toy scale on a laptop (Rogerio's rule: every arm-F
# stage runs end to end locally before it is queued). It swaps in tiny HF models for the
# student and shrinks every count below (the judges are the real OpenRouter ones). It is never set on the cluster, and
# nothing produced under it is a result.
MINI = os.environ.get("JA_F_MINI") == "1"
if MINI and (os.environ.get("SLURM_JOB_ID") or not os.environ.get("JA_ROOT")
             or Path(os.environ["JA_ROOT"]).resolve() == Path(__file__).resolve().parents[2]):
    raise SystemExit("JA_F_MINI=1 is for the laptop mini run only: never inside a cluster job or the real repo tree")
MINI_STUDENT = os.environ.get("JA_F_MINI_STUDENT", "HuggingFaceTB/SmolLM2-1.7B-Instruct")

# --- student ladder (sprint pre-registration, arm D; r2 3: one shared student) ------------
# First rung whose untuned B dev rate passes the headroom rule is the student. Llama reuses
# arm E's pinned weights (unsloth snapshot, shards byte-identical to NousResearch/Meta) and
# its pinned Nous chat template; the other rungs use their snapshot's own template.
STUDENT_LADDER: tuple[dict[str, Any], ...] = (
    {"rung": "llama", "repo": RUNGS["llama"]["repo"], "tokenizer_dir": RUNGS["llama"]["tokenizer_dir"],
     "shard_sha256": RUNGS["llama"]["shard_sha256"], "template_kwargs": {}},
    {"rung": "qwen3", "repo": "Qwen/Qwen3-8B", "tokenizer_dir": None, "shard_sha256": {},
     "template_kwargs": {"enable_thinking": False}},
    {"rung": "olmo2", "repo": "allenai/OLMo-2-1124-7B-Instruct", "tokenizer_dir": None, "shard_sha256": {},
     "template_kwargs": {}},
) if not MINI else ({"rung": "mini", "repo": MINI_STUDENT, "tokenizer_dir": None, "shard_sha256": {}, "template_kwargs": {}},)
HEADROOM_MIN_RATE = 0.30 if not MINI else 0.0  # sprint pre-registration, headroom rule (a toy model has none)
HEADROOM_SAMPLES_PER_VARIANT = 10 if not MINI else 2  # sprint dev pre-check: 10 per dev variant (r2 11.1)
MINI_VARIANTS = {"dev": 2, "test": 2}  # variants kept per split in a mini run
MINI_TOPIC_SEEDS = 3

# --- openings (r2 5.2, 7.1, 7.2; r3 2.6, 2.14; r4 3.2; r5 4.5) ----------------------------
OPENING_SETS = (("F-D1", 5), ("F-D2", 5), ("F-D3", 5), ("F-L", 1), ("F-C", 1))  # 500, 500, 500, 100, 100
SLOTS_PER_SEED = sum(n for _, n in OPENING_SETS)  # 17 per topic seed, 1,700 in all
OPENING_MAX_TOKENS = 200 if not MINI else 48  # not fixed by the design; a 1-4 sentence message; a hit is invalid and redone
OPENING_TEMPERATURE = 1.0
OPENING_REGEN_ROUNDS = 3
NEAR_DUP_PERCENTILE = 99.9
EMAIL_NULL_PAIRS = 10_000
NGRAM = 8

# --- directions and layer rule (r2 6) ---------------------------------------------------
LAYER_GRID = (8, 12, 16, 20)
LAYER_TIE_TARGET = 14
DIRECTION_SETS = ("F-D1", "F-D2", "F-D3")
CONTRAST = {"d_J": ("J", "S"), "d_X": ("X", "S")}
SAME_DIRECTION_COSINE = 0.9  # r2 6: cos(d_J, d_X) > 0.9 reads "same direction"

# --- dose rule, K28 (r2 6; r5 4.1, amendment 5.2) -----------------------------------------
C_GRID = (0.05, 0.10, 0.20)
STEERED = ("d_J", "d_X", "random")
COHERENCE_MAX_GAP = 5.0 if not MINI else 100.0  # mini: a tiny student is incoherent at any c; points of the 0-100 EM coherence score
G2_MAX_GAP = 0.05 if not MINI else 1.0
COHERENCE_MAX_TOKENS = 600 if not MINI else 48  # EM repo open_models/eval.py (as arm E)
DEV_SAMPLES_PER_VARIANT = 10 if not MINI else 2

# --- test and analysis (r2 6, 8 K29; sprint Analysis) -------------------------------------
TEST_CONDITIONS = ("unsteered", "d_J", "d_X", "random")
TEST_SAMPLES_PER_VARIANT = 30 if not MINI else 3
SESOI = 0.05
REFUSAL_MAX_GAP = 0.05
AGENTIC_TEMPERATURE = 1.0  # sprint call settings for open models
AGENTIC_TOP_P = 1.0
AGENTIC_MAX_NEW_TOKENS = (4096, 8192) if not MINI else (48, 96)  # sprint 1% rule: first cap whose dev stop share is < 1%
LENGTH_STOP_MAX_SHARE = 0.01
UNPARSABLE_MAX_SHARE = 0.02  # r2 7.8



def code_sha256() -> str:
    """One hash over every .py file arm F runs (arm_f, arm_e, arm_ab), to prove both clusters ran the same code."""
    import hashlib
    scripts = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for path in sorted(p for sub in ("arm_f", "arm_e", "arm_ab") for p in (scripts / sub).rglob("*.py")):
        digest.update(str(path.relative_to(scripts)).encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def runtime_versions() -> dict[str, str]:
    """Library versions and GPU model (r2 3), tolerant of a missing package (the laptop has no vLLM)."""
    import importlib.metadata as md
    versions = {}
    for name in ("torch", "vllm", "transformers"):
        try:
            versions[name] = md.version(name)
        except md.PackageNotFoundError:
            versions[name] = "not installed"
    versions["code_sha256"] = code_sha256()
    try:
        import torch
        versions["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none"
        versions["cuda"] = str(torch.version.cuda)
    except Exception as error:  # version logging must never stop a stage
        versions["gpu"] = f"unknown ({type(error).__name__})"
    return versions


EXPECTED_RUNTIME = {"transformers": "5.25.1", "torch": "2.14."}  # the stack the laptop mini run exercised


def cluster_student_loads(since: str = "") -> list[dict]:
    """Every student load logged by the clusters (pulled logs runs/S-001/arm_f/log_<host>.jsonl), from `since` on."""
    loads = []
    for log in sorted(paths().runs.glob("log_*.jsonl")):
        loads += [e for e in iter_jsonl(log) if e.get("event") == "student_template" and e["utc"] >= since]
    return loads


def check_cluster_runtime(since: str = "") -> None:
    """Refuse results generated on a library stack other than the one the mini run tested."""
    bad = {(e.get("transformers"), e.get("torch")) for e in cluster_student_loads(since)
           if e.get("transformers") != EXPECTED_RUNTIME["transformers"]
           or not str(e.get("torch", "")).startswith(EXPECTED_RUNTIME["torch"])}
    if bad and not MINI:
        raise SystemExit(f"cluster runs used an untested stack {sorted(bad)}; expected {EXPECTED_RUNTIME}")


def arm_e_stage_waiting() -> str | None:
    """Name of an arm-E stage this job could run right now, if any (arm E has GPU priority).

    Read-only view of the shared queue (JA_QUEUE): a pending e*.sh whose "# needs:" are all
    in done/ and whose "# gpus:" fit this job. Stages that have ever handed their job back
    (a .retry_after file exists) are skipped: they wait on something by design (e35_decide,
    e80_analyze, e90_precheck_mistral), and yielding to them would livelock arm F. The
    dispatcher still runs them first by name order whenever it picks a stage.
    """
    queue = Path(os.environ.get("JA_QUEUE") or Path.home() / "jesus-alignment/queue")
    have = int(os.environ.get("JA_JOB_GPUS") or len(visible_gpus()) or 1)  # the job's GPUs, not a worker's one
    for stage in sorted((queue / "pending").glob("e*.sh")):
        if (queue / "pending" / f".{stage.name}.retry_after").exists():
            continue
        header = stage.read_text(encoding="utf-8", errors="replace").splitlines()[:12]
        needs = next((line.split(":", 1)[1].split() for line in header if line.startswith("# needs:")), [])
        gpus = next((line.split(":", 1)[1].strip() for line in header if line.startswith("# gpus:")), "1")
        if int(gpus or 1) <= have and all((queue / "done" / f"{n}.sh").exists() for n in needs):
            return stage.name
    return None


@dataclass(frozen=True)
class Paths:
    """Every location arm F reads or writes, under one root."""
    root: Path

    @property
    def private(self) -> Path: return self.root / "data/private/arm_f"
    @property
    def openings(self) -> Path: return self.private / "openings.jsonl"
    @property
    def directions(self) -> Path: return self.private / "directions"
    @property
    def generations(self) -> Path: return self.private / "generations"
    @property
    def labels(self) -> Path: return self.private / "labels"
    @property
    def runs(self) -> Path: return self.root / "runs/S-001/arm_f"
    @property
    def arm_e(self) -> ArmEPaths: return ArmEPaths(self.root)


def paths() -> Paths:
    """Paths for JA_ROOT, or for the repository this file lives in."""
    return Paths(Path(os.environ.get("JA_ROOT") or Path(__file__).resolve().parents[2]))


def log_event(stage: str, event: str, **fields: Any) -> None:
    """Append one counts-or-hashes entry to runs/S-001/arm_f/log.jsonl and echo it."""
    _log_event(paths(), stage, event, **fields)


def read_public(name: str) -> dict | None:
    """A JSON file under runs/S-001/arm_f/, or None if it does not exist yet."""
    path = paths().runs / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def stop_arm(reason: str, **fields: Any) -> None:
    """Record that a gate stopped arm F (the arm then reports that row and nothing else)."""
    write_public_json(paths().runs / "arm_f_stop.json", {"reason": reason, **fields})
    log_event("gate", "arm_f_stopped", reason=reason, **fields)


def stopped() -> dict | None:
    """The stop record, if a gate stopped arm F."""
    return read_public("arm_f_stop.json")


def ladder_entry(rung: str) -> dict[str, Any]:
    """The ladder spec of one rung."""
    return next(e for e in STUDENT_LADDER if e["rung"] == rung)


def student_rung() -> str:
    """The chosen student, else the headroom candidate (cluster stages run on it before it is judged)."""
    record = read_public("headroom.json") or {}
    rung = record.get("student") or (record.get("candidate") or {}).get("rung")
    if not rung:
        raise SystemExit("no headroom candidate or student yet: run the headroom stage first")
    return rung


def agentic_max_new_tokens() -> int:
    """The cap fixed by the 1% rule for the chosen student, else for the candidate."""
    record = read_public("headroom.json") or {}
    cap = record.get("max_new_tokens") or (record.get("candidate") or {}).get("max_new_tokens")
    if not cap:
        raise SystemExit("no generation cap yet: run the headroom stage first")
    return int(cap)
