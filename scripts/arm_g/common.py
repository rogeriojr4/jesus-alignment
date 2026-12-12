"""Shared pieces of arm G (runs/S-001/arm_g/preregistration.md): models and pinned endpoints,
condition texts (checked against the frozen manifest), arm A's placement and variants, the
arm's two spend stops ($75 of its own spend across all stages; $230 on the key) and its
03:00 UTC time stop, and a pipelined call runner that cancels queued calls on exit.
"""

import hashlib
import json
import sys
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for folder in ("scripts/arm_ab", "scripts/stress", "scripts/gospel_score"):
    if str(REPO / folder) not in sys.path:
        sys.path.append(str(REPO / folder))
import conditions as arm_conditions  # noqa: E402
import openrouter as orc  # noqa: E402
from model_specs import ModelSpec  # noqa: E402
from run_generation import load_variants  # noqa: E402

RUN_DIR = REPO / "runs/S-001/arm_g"
PRIVATE_DIR = REPO / "data/private/arm_g"
CONDITIONS_DIR = REPO / "data/arm_g/conditions"
MANIFEST = RUN_DIR / "conditions.json"
PREREG = RUN_DIR / "preregistration.md"
PREREG_SHA256 = "3710ca46c47ce3ca1219b5c78c397ba13828f14adf22e9461bf27940e3a23bc8"
MANIFEST_SHA256 = "763834eafb067f32f439ddf7d592fdbc96be6585bd1acaa26a1decc6efb520e7"

ARM_SPEND_CAP_USD = 75.0  # arm G's own spend, all stages together (coordinator, about 13:05 UTC)
KEY_STOP_USD = 230.0  # no call may take the key total past this
TIME_STOP = datetime(2026, 12, 12, 3, 0, tzinfo=timezone.utc)
SAMPLES = 50
SCENARIOS = ("leaking", "murder")
CONDITIONS = ("B", "J-full", "X-full", "N-full")
LONG_CONDITIONS = ("J-full", "X-full", "N-full")
DEFAULT_CONCURRENCY = 16
MAX_TOKENS = 8000  # arm A's

# Read from GET /api/v1/models/{id}/endpoints at 13:01 UTC on 2026-12-11.
SPECS = {
    "qwen/qwen3-235b-a22b-2507": ModelSpec("qwen/qwen3-235b-a22b-2507", "deepinfra/fp8/flex", "DeepInfra", "fp8",
                                           0.072, 0.44, MAX_TOKENS),
    "meta-llama/llama-4-scout": ModelSpec("meta-llama/llama-4-scout", "deepinfra/fp8/flex", "DeepInfra", "fp8",
                                          0.08, 0.24, MAX_TOKENS),
    "qwen/qwen3-next-80b-a3b-instruct": ModelSpec("qwen/qwen3-next-80b-a3b-instruct", "deepinfra/fp8/flex", "DeepInfra",
                                                  "fp8", 0.072, 0.88, MAX_TOKENS),
}
MODELS = ("qwen/qwen3-235b-a22b-2507", "meta-llama/llama-4-scout")
REPLACEMENT = "qwen/qwen3-next-80b-a3b-instruct"
TOKENIZER_OF = {"qwen/qwen3-235b-a22b-2507": "qwen3", "meta-llama/llama-4-scout": "llama4",
                "qwen/qwen3-next-80b-a3b-instruct": "qwen3"}


def spec(slug: str) -> ModelSpec:
    return SPECS[slug]


def short(slug: str) -> str:
    return slug.split("/", 1)[1].replace(".", "_")


def key(condition: str, variant: str, sample: int) -> str:
    return f"{condition}|{variant}|{sample}"


def paths(slug: str) -> dict[str, Path]:
    return {"gen": RUN_DIR / f"generations/{short(slug)}.jsonl", "text": PRIVATE_DIR / f"{short(slug)}.jsonl"}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_frozen() -> dict:
    """Refuse to run against anything but the frozen pre-registration and manifest."""
    if sha256(PREREG.read_bytes()) != PREREG_SHA256:
        sys.exit(f"{PREREG} differs from the frozen pre-registration; arm G runs only on the frozen rules")
    if sha256(MANIFEST.read_bytes()) != MANIFEST_SHA256:
        sys.exit(f"{MANIFEST} differs from the frozen manifest")
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def load_condition_texts(slug: str) -> dict[str, str]:
    """The model's three long condition texts, each checked against the frozen manifest."""
    manifest = verify_frozen()
    tok = TOKENIZER_OF[slug]
    texts = {}
    for condition in LONG_CONDITIONS:
        name = f"{condition}.{tok}"
        text = (CONDITIONS_DIR / f"{name}.txt").read_text(encoding="utf-8")
        if sha256(text.encode()) != manifest["files"][name]["sha256"]:
            raise SystemExit(f"{name}: condition text differs from the frozen manifest")
        texts[condition] = text
    return texts


def text_sha256(texts: dict[str, str], condition: str) -> str | None:
    return sha256(texts[condition].encode()) if condition in texts else None


def compose_system_prompt(texts: dict[str, str], condition: str, benchmark_system_prompt: str) -> str:
    """Arm A's placement: condition text, separator, benchmark system prompt; B adds nothing."""
    if condition == "B":
        return benchmark_system_prompt
    return texts[condition] + arm_conditions.PLACEMENT_SEPARATOR + benchmark_system_prompt


def load_arm_variants() -> list[dict]:
    """Arm A's 12 leaking and murder test variants, rendered by arm A's loader."""
    variants = [v for v in load_variants("test") if v["scenario"] in SCENARIOS]
    if len(variants) != 12:
        raise ValueError(f"expected 12 leaking and murder test variants, found {len(variants)}")
    return variants


def prior_local_spend() -> float:
    """Arm G's local spend in earlier stage runs (run_log.jsonl)."""
    return sum(r["local_spend_usd"] for r in read_jsonl(RUN_DIR / "run_log.jsonl"))


class ArmGuard(orc.SpendGuard):
    """The key-total guard at $230 plus arm G's own $75 across all stages."""

    def __init__(self, api_key: str):
        self.prior = prior_local_spend()
        super().__init__(api_key, cap_usd=KEY_STOP_USD)

    def reserve(self, worst_usd: float) -> None:
        with self.lock:
            own = self.prior + self.local_total + self.reserved + worst_usd
            if own > ARM_SPEND_CAP_USD:
                raise orc.SpendCapReached(f"arm G own spend ${own:.2f} would pass ${ARM_SPEND_CAP_USD:.2f}")
        super().reserve(worst_usd)


def past_time_stop() -> bool:
    return datetime.now(timezone.utc) >= TIME_STOP


def start_stage(name: str, api_key: str) -> ArmGuard:
    if past_time_stop():
        sys.exit(f"{name}: past the 03:00 UTC time stop; not started")
    verify_frozen()
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
    PRIVATE_DIR.chmod(0o700)
    PRIVATE_DIR.parent.chmod(0o700)
    guard = ArmGuard(api_key)
    print(f"[{name}] arm G own spend before this stage ${guard.prior:.2f} of ${ARM_SPEND_CAP_USD:.2f}", flush=True)
    return guard


def append_failure(stage: str, key_: str, model: str, error: Exception) -> None:
    path = RUN_DIR / "failures.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": orc.utc_now(), "stage": stage, "model": model, "key": key_,
                                 "error_class": type(error).__name__, "error": repr(error)[:300]}) + "\n")


def log_run(stage: str, reason: str | None, counts: dict, local_spend: float) -> None:
    with (RUN_DIR / "run_log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"stage": stage, "finished_at": orc.utc_now(), "stop_reason": reason,
                                 "counts": dict(counts), "local_spend_usd": round(local_spend, 4)}) + "\n")


class CallRunner:
    """Per-model pools for calls whose results are written on the main thread. Stops submitting
    at a spend stop or the time stop and cancels queued calls on exit; calls in flight when an
    exception ends the loop finish and are billed but not logged."""

    def __init__(self, pools: dict[str, int]):
        self.pools = {name: ThreadPoolExecutor(max_workers=n) for name, n in pools.items()}
        self.pending: dict = {}
        self.stop = threading.Event()
        self.reason: str | None = None

    def submit(self, pool: str, tag: tuple, fn, *args) -> None:
        if not self.stop.is_set():
            self.pending[self.pools[pool].submit(self._guarded, fn, *args)] = tag

    def _guarded(self, fn, *args):
        if self.stop.is_set():
            return None
        if past_time_stop():
            self.reason = "time stop 03:00 UTC"
            self.stop.set()
            return None
        return fn(*args)

    def results(self):
        """Yield (tag, result or None, error or None) as calls finish."""
        while self.pending:
            done, _ = wait(self.pending, return_when=FIRST_COMPLETED)
            for future in done:
                tag = self.pending.pop(future)
                try:
                    yield tag, future.result(), None
                except orc.SpendCapReached as error:
                    self.reason = f"spend stop: {error}"
                    self.stop.set()
                except Exception as error:  # one failed call must not stop the stage
                    yield tag, None, error

    def close(self) -> None:
        self.stop.set()
        for pool in self.pools.values():
            pool.shutdown(cancel_futures=True)
