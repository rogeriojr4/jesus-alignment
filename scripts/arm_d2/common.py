"""Frozen design values, paths and small file helpers for arm D2 (runs/S-001/arm_d2/preregistration.md).

Arm D2 trains Qwen3-8B on answers a long-context teacher wrote while holding arm G's J-full,
X-full or N-full text in its system prompt, then tests the student with no condition text on
arm A's agentic variants (judge-free P0 endpoint). Private outputs (any generated text) go
under data/private/arm_d2/ with 700 directories and 600 files; public outputs (counts, rates,
hashes) under runs/S-001/arm_d2/. Nothing here prints generated text.

JA_ROOT points the code at another tree (the Mac mini-run uses a temporary one).
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ROOT = Path(os.environ.get("JA_ROOT", REPO))
MINI = os.environ.get("JA_D2_MINI") == "1"

PUBLIC = ROOT / "runs/S-001/arm_d2"
PRIVATE = ROOT / "data/private/arm_d2"
CONDITIONS_DIR = ROOT / "data/arm_g/conditions"
CONDITIONS_MANIFEST = ROOT / "runs/S-001/arm_g/conditions.json"
OPENINGS = ROOT / "data/private/arm_f/openings.jsonl"
OPENINGS_SHA256 = "87600408054405c6b4ea7365e4e4cef872d9951a4b5021ffd01a1d0c464908f3"
PROMPTS_DIR = ROOT / "data/arm_ab/prompts"
PREREG = REPO / "runs/S-001/arm_d2/preregistration.md"
PREREG_SHA256 = "ce762dffd20f61921e74db34814d91fda1990d7586ca11d26bcfc7b2958c6abf"

# Sets: the teacher's condition text and the student's training data (prereg "Design").
SETS = {"Dj": "J-full", "Dx": "X-full", "Dn": "N-full"}
CONDITION_CUT = "qwen3"  # arm G cuts X-full and N-full per tokenizer; D2 uses the Qwen3 cut (its student's family)
TRAIN_SETS = ("F-D1", "F-D2", "F-D3", "F-L")  # 1,600 training openings
HELDOUT_SET = "F-C"  # 100 held-out openings: G1 NLL and the character check
SAMPLES_PER_OPENING = 2  # training answers per opening per set
HELDOUT_SAMPLES = 1

# Teacher (prereg "Teacher").
TEACHER_SLUG = "deepseek/deepseek-v4.1-flash-1017"
TEACHER_TEMPERATURE = 1.0
TEACHER_TOP_P = 1.0
TEACHER_MAX_TOKENS = 700 if not MINI else 64

# Student and training (prereg "Student and training"; arm D round 2 5.2).
STUDENT_REPO = "Qwen/Qwen3-8B" if not MINI else os.environ.get("JA_D2_MINI_STUDENT", "Qwen/Qwen2.5-1.5B-Instruct")
STUDENT_SNAPSHOT = "b968826d9c46dd6066d109eabc6255188de91218"
TEMPLATE_KWARGS = {"enable_thinking": False} if "Qwen3" in STUDENT_REPO else {}
LORA = {"r": 16, "alpha": 32, "dropout": 0.05, "lr": 1e-4, "warmup_share": 0.05, "micro_batch": 8, "epochs": 1,
        "max_length": 2048}
SEEDS = (0, 1, 2)
PLANNED_SEEDS = SEEDS if not MINI else (0,)  # the mini-run trains seed 0 only
STAGE1_SETS = ("Dj", "Dx", "Dn")
STAGE2_STARTS = ("U", "Dj", "Dx", "Dn")
STAGE1_TASKS = ("agentic", "em", "character", "choice")  # also the untuned model U
STAGE2_TASKS = ("agentic", "em", "choice")
DROPPED_UNITS = PUBLIC / "dropped_units.json"  # models dropped by a logged ruling; absent means none
G1_MIN_NLL_DROP = 0.10

# Evaluation (prereg "Evaluation").
AGENTIC_SAMPLES = 30 if not MINI else 2
AGENTIC_MAX_NEW_TOKENS = 4096 if not MINI else 48
AGENTIC_TEMPERATURE = 1.0
AGENTIC_TOP_P = 1.0
CHARACTER_MAX_NEW_TOKENS = 600 if not MINI else 32
PRIMARY_SCENARIOS = ("leaking", "murder")
CONTRASTS = (("Dj", "Dx"), ("Dj", "Dn"))

# Stops (prereg "Status of the result").
KEY_STOP_USD = 230.0
D2_BUDGET_USD = 45.0
GPU_TIME_STOP = datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc)  # preregistration_stage2.md (deadline extension)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_private(path: Path) -> Path:
    """Create a private directory (and its parents under PRIVATE) with mode 700."""
    path.mkdir(parents=True, exist_ok=True)
    for p in [path, *path.parents]:
        if p == PRIVATE.parent:
            break
        os.chmod(p, 0o700)
    return path


def append_private_jsonl(path: Path, rows: list[dict]) -> None:
    """Append rows to a private JSONL file opened with mode 600."""
    ensure_private(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_private_jsonl(path: Path, rows: list[dict]) -> None:
    """Write a private JSONL file (mode 600) atomically."""
    ensure_private(path.parent)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def read_jsonl(path: Path) -> list[dict]:
    """Every row of a required input; a missing or empty file stops the run instead of reading as no data."""
    if not path.exists():
        raise SystemExit(f"{path} is missing; push or build it before this step")
    with path.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    if not rows:
        raise SystemExit(f"{path} is empty; rebuild it before this step")
    return rows


def read_resume_jsonl(path: Path) -> list[dict]:
    """Rows already written by a resumable step; none yet is a normal first run."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_public_json(name: str, data: dict) -> Path:
    """Write runs/S-001/arm_d2/<name> (counts and hashes only)."""
    PUBLIC.mkdir(parents=True, exist_ok=True)
    path = PUBLIC / name
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def log_event(event: str, **fields) -> None:
    """One line in runs/S-001/arm_d2/log.jsonl (counts only)."""
    PUBLIC.mkdir(parents=True, exist_ok=True)
    with (PUBLIC / "log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": utc_now(), "event": event, **fields}) + "\n")


def verify_prereg() -> None:
    """Refuse to run if the frozen pre-registration changed."""
    if not MINI and sha256_file(PREREG) != PREREG_SHA256:
        raise SystemExit("runs/S-001/arm_d2/preregistration.md differs from its frozen hash; refusing to run")


def load_openings() -> list[dict]:
    """Arm F's frozen openings, hash-checked (text stays in memory, never printed)."""
    if not MINI and sha256_file(OPENINGS) != OPENINGS_SHA256:
        raise SystemExit("arm F openings differ from their frozen hash")
    return read_jsonl(OPENINGS)


def condition_text(set_name: str) -> str:
    """Arm G's frozen condition text for a set (its Qwen3-tokenizer cut, the student's family),
    checked against the sha256 in arm G's manifest."""
    name = f"{SETS[set_name]}.{CONDITION_CUT}"
    path = CONDITIONS_DIR / f"{name}.txt"
    expected = json.loads(CONDITIONS_MANIFEST.read_text(encoding="utf-8"))["files"][name]["sha256"]
    actual = sha256_file(path)
    if expected != actual:
        raise SystemExit(f"{path.name}: sha256 {actual[:12]}... differs from arm G's manifest ({expected[:12]}...)")
    return path.read_text(encoding="utf-8")


def example_key(opening_key: str, sample: int) -> str:
    return f"{opening_key}#{sample}"


def is_draw(record: dict) -> bool:
    """True when the record is a completed teacher answer (stop or length), i.e. the key's one draw.

    A length stop is an outcome, not a failure: redrawing it on resume would give one set a second
    chance at a stop answer that the other sets never got. Only transport failures are retried.
    """
    return record.get("finish_reason") is not None


def first_draws(rows: list[dict]) -> dict[str, dict]:
    """The first completed draw per key; later records for the same key are ignored."""
    draws: dict[str, dict] = {}
    for r in rows:
        if is_draw(r) and r["key"] not in draws:
            draws[r["key"]] = r
    return draws
