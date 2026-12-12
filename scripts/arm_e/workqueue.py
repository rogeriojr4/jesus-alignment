"""File-based work claims so two Slurm jobs (and several GPU workers) share one list of units.

A unit is claimed by an atomic mkdir of <queue>/<unit>.claim holding the owner (job, host,
pid). A claim whose job is no longer running, or whose process died on this host, is
stale and may be taken over (logged as a restart). <unit>.done marks completion. Workers
stop claiming when the job deadline leaves less than the unit's estimated time plus a
margin, so a stage can leave its remainder for the next job.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Callable, Sequence

from scripts.arm_e.common import ensure_private_dir, exit_if_stopped, log_event, paths, seconds_left, write_private_json

SAFETY_MARGIN_S = 600
POLL_S = 60


class OutOfTime(Exception):
    """Raised by a unit that cannot finish before the deadline; its claim is released."""


SAFE_NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")


def unit_file(unit_id: str) -> str:
    """Filesystem-safe, one-to-one name of a unit id: any other character becomes ~ plus its hex code.

    Some cluster filesystems reject characters such as "|" in names (mkdir: Invalid argument).
    """
    return "".join(ch if ch in SAFE_NAME_CHARS else f"~{ord(ch):02x}" for ch in unit_id)


def job_running(job_id: str) -> bool:
    """True if Slurm reports the job as running or completing (unknown counts as running)."""
    try:
        state = subprocess.run(["squeue", "-h", "-j", job_id, "-o", "%T"], capture_output=True, text=True,
                               timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return True
    return state in {"RUNNING", "COMPLETING", "CONFIGURING"}


def pid_alive(pid: int) -> bool:
    """True if a process with this pid exists on this host."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def owner_alive(owner: dict) -> bool:
    """Whether the claim's owner can still be working on it."""
    if owner.get("job") and not job_running(str(owner["job"])):
        return False
    if owner.get("host") == socket.gethostname():
        return pid_alive(int(owner["pid"]))
    return True


def claim(queue: Path, unit_id: str) -> bool:
    """Atomically claim a unit; take over a stale claim. False if someone else holds it."""
    ensure_private_dir(queue)
    claim_dir = queue / f"{unit_file(unit_id)}.claim"
    owner = {"job": os.environ.get("SLURM_JOB_ID"), "host": socket.gethostname(), "pid": os.getpid(),
             "since": time.time()}
    try:
        os.mkdir(claim_dir, 0o700)
    except FileExistsError:
        try:
            previous = json.loads((claim_dir / "owner.json").read_text())
        except (OSError, json.JSONDecodeError):
            previous = {}
        if previous and owner_alive(previous):
            return False
        if not previous and time.time() - claim_dir.stat().st_mtime < POLL_S:
            return False  # a claim being written right now
        shutil.rmtree(claim_dir, ignore_errors=True)
        log_event(paths(), "workqueue", "restart", unit=unit_id, previous_owner=previous)
        try:
            os.mkdir(claim_dir, 0o700)
        except FileExistsError:
            return False
    write_private_json(claim_dir / "owner.json", owner)
    return True


def release(queue: Path, unit_id: str) -> None:
    """Drop a claim (after a failure) so the unit can be retried."""
    shutil.rmtree(queue / f"{unit_file(unit_id)}.claim", ignore_errors=True)


def is_done(queue: Path, unit_id: str) -> bool:
    """Whether the unit has been completed."""
    return (queue / f"{unit_file(unit_id)}.done").exists()


def mark_done(queue: Path, unit_id: str, info: dict | None = None) -> None:
    """Record completion and drop the claim."""
    write_private_json(queue / f"{unit_file(unit_id)}.done", info or {})
    release(queue, unit_id)


def run_units(queue: Path, unit_ids: Sequence[str], process: Callable[[str], dict | None],
              est_seconds: float, wait_for_others: bool = True) -> bool:
    """Process unclaimed units until all are done or time runs short; True if all are done."""
    while True:
        progressed = False
        for unit_id in unit_ids:
            if is_done(queue, unit_id):
                continue
            if seconds_left() < est_seconds + SAFETY_MARGIN_S:
                return all(is_done(queue, u) for u in unit_ids)
            exit_if_stopped("workqueue")  # a run stopped mid-stage claims nothing more
            if not claim(queue, unit_id):
                continue
            try:
                info = process(unit_id)
            except OutOfTime:
                release(queue, unit_id)
                return False
            except BaseException:
                release(queue, unit_id)
                raise
            mark_done(queue, unit_id, info)
            progressed = True
        if all(is_done(queue, u) for u in unit_ids):
            return True
        if not wait_for_others:
            return False
        if not progressed:
            if seconds_left() < est_seconds + SAFETY_MARGIN_S:
                return False
            time.sleep(POLL_S)
