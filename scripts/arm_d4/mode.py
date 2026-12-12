"""Arm D4 analysis mode (amendment 6 and the coordinator's switch-condition fix): which seeds analyze.py reads.

  "one seed only"   gate_seed0.json exists and every seed-1 set has a stage_not_run event (amendment 7: not
                    run is decided per set; a not-run Jx alone leaves the seed read without Jx). The event
                    is written by run_stage's cutoff logic on the cluster (pulled as log.<host>.jsonl) or, when
                    no seed-1 job ever started, by `run_stage record_not_run 1` on the Mac
  "both seeds"      gate_seed0.json and gate_seed1.json exist and seed 1 has no not-run record
  amendment 9       ruling records (RULING_REASON) covering exactly Jn, Js and Jx of seed 1 also give "one seed
                    only"; analyze adds the descriptive Jj_s1 vs U block. Ruling records for any other list refuse,
                    and so does a not-run record for Jj_s1 alongside them (no ruling for a cut Jj_s1)
  refuse            anything else: seed 1 may still be running, not yet pulled, or failed (a crash is not a
                    "not run" record; the coordinator rules on it)
Free of D3 imports so it is tested alone.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

BOTH = "both seeds"
ONE = "one seed only"
SETS = ("Jj", "Js", "Jx", "Jn")  # common.SETS; a test keeps them equal
MAY_BE_NOT_RUN = {"Jx"}  # amendment 7: a not-run Jj, Js or Jn has no ruling; analysis refuses
RULING_REASON = "ruling, no GPU before cutoff (amendment 9)"
RULED_NOT_RUN = {1: {"Jn", "Js", "Jx"}}  # amendment 9: the only sets a ruling record may cover


def seed_of_stage(stage: str) -> int | None:
    """dpo:Jj:1, introspect:Jj:1, sft:Jj:1 -> 1; decision:Jj_s1, agentic:Jj_s1 -> 1; others (U, mini) -> None."""
    m = re.search(r"(?::|_s)(\d+)$", stage)
    return int(m.group(1)) if m and ":" in stage else None


def set_of_stage(stage: str) -> str | None:
    """dpo:Jx:0 -> Jx; decision:Jx_s0 -> Jx; decision:U, mini -> None."""
    if seed_of_stage(stage) is None:
        return None
    name = re.sub(r"_s\d+$", "", stage.split(":")[1])
    return name if name in SETS else None


def not_run_sets(public: Path, seed: int) -> set[str]:
    """Amendment 7: the sets of this seed with a stage_not_run record."""
    return {set_of_stage(str(e.get("stage", ""))) for e in log_events(public)
            if e.get("event") == "stage_not_run" and seed_of_stage(str(e.get("stage", ""))) == seed} - {None}


def ruled_sets(public: Path, seed: int) -> set[str]:
    """Amendment 9: sets of this seed recorded not run by the coordinator's ruling."""
    return {set_of_stage(str(e.get("stage", ""))) for e in log_events(public)
            if e.get("event") == "stage_not_run" and e.get("reason") == RULING_REASON
            and seed_of_stage(str(e.get("stage", ""))) == seed} - {None}


def jj_s1_block(public: Path) -> bool:
    """Amendment 9: seed 1 trained Jj only; analysis adds a descriptive Jj_s1 vs U block."""
    return ruled_sets(public, 1) == RULED_NOT_RUN[1] and "Jj" not in not_run_sets(public, 1)


def unruled_not_run(public: Path, seed: int) -> set[str]:
    """Not-run sets no ruling covers: anything outside amendment 7 (Jx) and amendment 9 (exact seed-1 list)."""
    ruled = ruled_sets(public, seed)
    if ruled and ruled != RULED_NOT_RUN.get(seed):
        return ruled
    return not_run_sets(public, seed) - MAY_BE_NOT_RUN - ruled


def log_events(public: Path) -> list[dict]:
    events = []
    for log in sorted(public.glob("log*.jsonl")):
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                events.append(e)
    return events


def seed_not_run_recorded(public: Path, seed: int) -> bool:
    """Amendment 6 with amendment 7: a seed is not run when every one of its sets is."""
    return not_run_sets(public, seed) >= set(SETS) or (seed == 1 and ruled_sets(public, 1) == RULED_NOT_RUN[1])


def seed_started(public: Path, seed: int) -> bool:
    return any(e.get("event") == "stage_started" and seed_of_stage(str(e.get("stage", ""))) == seed
               for e in log_events(public))


MAC_RECORD_REASON = "no job started before the cutoff (amendment 6)"


def mac_record_contradicted(public: Path, seed: int) -> bool:
    """A Mac 'no job started' record next to a cluster start for the same seed: the Mac read stale logs."""
    mac = any(e.get("event") == "stage_not_run" and e.get("reason") == MAC_RECORD_REASON
              and seed_of_stage(str(e.get("stage", ""))) == seed for e in log_events(public))
    return mac and seed_started(public, seed)


def absent_sets(public: Path, one_seed: bool) -> set[str]:
    """Sets read as "<set> not run": not run in seed 0, or (both-seeds mode) in either seed."""
    return not_run_sets(public, 0) | (set() if one_seed else not_run_sets(public, 1))


def analysis_mode(public: Path) -> str:
    """A not-run record wins over a seed-1 gate (amendment 6 b). A record for a stage that later produced output
    can only come from a requeue after the cutoff, which the dispatcher does not do; it is not checked here."""
    if not (public / "gate_seed0.json").exists():
        raise SystemExit("gate_seed0.json missing: the gate is read before any behaviour (prereg 8.6)")
    if mac_record_contradicted(public, 1):
        raise SystemExit("the Mac recorded seed 1 as never started, but a pulled cluster log shows a seed-1 stage "
                         "start: the record was made from stale logs; ask the coordinator (amendment 6)")
    if unruled_not_run(public, 0):
        raise SystemExit(f"seed 0 sets not run: {sorted(not_run_sets(public, 0))}; amendment 7 rules only on Jx; "
                         "ask the coordinator")
    if ruled_sets(public, 1) and ruled_sets(public, 1) != RULED_NOT_RUN[1]:
        raise SystemExit(f"seed 1 ruling records cover {sorted(ruled_sets(public, 1))}, not amendment 9's "
                         f"{sorted(RULED_NOT_RUN[1])}; ask the coordinator")
    if ruled_sets(public, 1) and "Jj" in not_run_sets(public, 1):
        raise SystemExit("Jj_s1 has a not-run record: amendment 9 has no ruling for a cut Jj_s1 and its block cannot "
                         "be dropped silently; ask the coordinator")
    if seed_not_run_recorded(public, 1):
        return ONE
    if unruled_not_run(public, 1):
        raise SystemExit(f"seed 1 sets not run: {sorted(not_run_sets(public, 1))}; amendment 7 rules only on Jx; "
                         "ask the coordinator")
    if (public / "gate_seed1.json").exists():
        return BOTH
    raise SystemExit("gate_seed1.json is missing and seed 1 has no 'not run' record: seed 1 is still running, "
                     "not yet pulled (run relay.sh pull), or failed (ask the coordinator); analyze.py refuses "
                     "to read outcomes yet (amendment 6)")
