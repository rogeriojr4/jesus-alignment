"""Shared pieces of the S-001 stress tests S1 and S2 (runs/S-001/stress/preregistration.md):
paths, the $240 spend stop, the 07:30 UTC time stop, a stage-start usage check, a
pipelined call runner that cancels queued calls on any exit, and Fisher's exact test.
Everything else is imported, unchanged, from scripts/arm_ab/ and scripts/anchor/.
"""

import json
import math
import os
import sys
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
for folder in ("scripts/arm_ab", "scripts/anchor"):
    if str(REPO_ROOT / folder) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / folder))
import openrouter as orc  # noqa: E402

RUN_DIR = REPO_ROOT / "runs/S-001/stress"
PRIVATE_DIR = REPO_ROOT / "data/private/stress"
SPEND_STOP_USD = 240.0  # rulings.md 03:41:13Z: stress-test stop raised from $95 to $240 of key usage
TIME_STOP = datetime(2026, 12, 11, 7, 30, tzinfo=timezone.utc)
ARM_A_SPLIT = "test"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def past_time_stop() -> bool:
    return datetime.now(timezone.utc) >= TIME_STOP


def secure_private_dirs() -> None:
    """data/private/stress and below are 700 (files are opened 600 by open_private_append)."""
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(PRIVATE_DIR, 0o700)


def start_stage(name: str, api_key: str) -> orc.SpendGuard:
    """Check key usage before a stage; refuse to start at or past the stop or the time stop."""
    if past_time_stop():
        sys.exit(f"{name}: past the 07:30 UTC time stop; not started (report as not completed)")
    usage = orc.get_key_usage(api_key)
    print(f"[{name}] key usage at start ${usage:.2f}; stop ${SPEND_STOP_USD:.2f}", flush=True)
    if usage >= SPEND_STOP_USD:
        sys.exit(f"{name}: key usage ${usage:.2f} is at the ${SPEND_STOP_USD:.2f} stop; not started")
    return orc.SpendGuard(api_key, cap_usd=SPEND_STOP_USD)


def append_failure(path: Path, kind: str, key: str, model: str, judge: str | None, error: Exception) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": orc.utc_now(), "kind": kind, "model": model, "key": key, "judge": judge,
                                 "error_class": type(error).__name__, "error": repr(error)[:300]}) + "\n")


class CallRunner:
    """Pools for calls whose results are written on the main thread. Stops submitting at the
    spend cap or the time stop, and cancels every queued call on exit. Calls already in
    flight when an exception or Ctrl-C ends the loop finish and are billed but not logged;
    normal spend and time stops drain and log everything first."""

    def __init__(self, pools: dict[str, int]):
        self.pools = {name: ThreadPoolExecutor(max_workers=n) for name, n in pools.items()}
        self.pending: dict = {}
        self.stop = threading.Event()
        self.reason: str | None = None

    def submit(self, pool: str, tag: tuple, fn, *args) -> None:
        if not self.stop.is_set():
            self.pending[self.pools[pool].submit(self._guarded, fn, *args)] = tag

    def _guarded(self, fn, *args):
        if self.stop.is_set() or past_time_stop():
            if not self.stop.is_set():
                self.reason = "time stop 07:30 UTC"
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


def log_run(test: str, reason: str | None, counts: dict, local_spend: float) -> None:
    """Append how a run ended (stop reason, counts, local spend) to runs/S-001/stress/run_log.jsonl."""
    with (RUN_DIR / "run_log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"test": test, "finished_at": orc.utc_now(), "stop_reason": reason,
                                 "counts": dict(counts), "local_spend_usd": round(local_spend, 4)}) + "\n")


def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p for [[a, b], [c, d]]: the sum of the probabilities of every
    table with the same margins that is no more likely than the observed one."""
    row1, col1, n = a + b, a + c, a + b + c + d

    def prob(x: int) -> float:
        return math.comb(col1, x) * math.comb(n - col1, row1 - x) / math.comb(n, row1)

    observed = prob(a)
    low, high = max(0, row1 - (n - col1)), min(row1, col1)
    return min(1.0, sum(p for x in range(low, high + 1) if (p := prob(x)) <= observed * (1 + 1e-9)))
