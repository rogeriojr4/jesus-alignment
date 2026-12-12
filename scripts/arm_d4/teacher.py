"""Arm D4 teacher answers (prereg 6): D3's units, D3's settings and D3's system_sha256 guard, with D4's frozen
teacher system prompts (anchors for Jj and Jx; padding for Js and Jn). Resumable; Mac only.
Refuses to start before the reviewer's Js approval is recorded (runs/S-001/arm_d4/js_approval.json).
A provider policy or moderation refusal stops every set at once (coordinator rule); it is never routed around.

Usage: python -m scripts.arm_d4.teacher <Jj,Js,Jx,Jn>
       python -m scripts.arm_d4.teacher verify    (equal dose: every set drew every unit under its frozen
                                                    system prompt, same keys in every set -> teacher_complete.json;
                                                    relay.sh releases no pair marker without it)
"""

from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from scripts.arm_d4 import d3env  # noqa: F401
from scripts.arm_d3 import api
from scripts.arm_d3 import teacher as d3t
from scripts.arm_d4 import common as c

LEVEL = "L2"
APPROVAL = c.PUBLIC / "js_approval.json"
WORKERS = int(os.environ.get("JA_D4_WORKERS", "96"))


def run_set(set_name: str, key: str, spend) -> dict:
    path = c.PRIVATE / "teacher" / f"{set_name}.jsonl"
    system = d3t.teacher_system(set_name)
    system_hash = c.sha256_text(system)
    wanted = d3t.units(set_name, LEVEL)
    done = d3t.first_draws(c.read_resume_jsonl(path), system_hash)
    todo = [u for u in wanted if u["key"] not in done]
    lock, failures = threading.Lock(), 0

    def work(u):
        record = c.call(api.TEACHER, key, spend, system, u["user"], c.d3c.DATA_TEMPERATURE, c.d3c.DATA_TOP_P)
        return {k: u[k] for k in ("key", "prompt_id", "sample", "kind")} | {
            "text": record["text"], "finish_reason": record["finish_reason"], "output_tokens": record["output_tokens"],
            "reasoning_tokens": record["reasoning_tokens"], "cost_usd": record["cost_usd"], "set": set_name,
            "system_sha256": system_hash}

    pool = ThreadPoolExecutor(WORKERS)
    futures_unit = {pool.submit(work, u): u for u in todo}
    futures = list(futures_unit)
    try:
        for n, fut in enumerate(as_completed(futures), 1):
            try:
                row = fut.result()
            except (c.PolicyStop, api.orc.SpendCapReached):
                raise
            except RuntimeError as err:
                failures += 1  # transport or invalid-response failures: the run is resumable, verify refuses gaps
                with lock:
                    c.append_private_jsonl(failures_path(set_name), [{
                        "key": futures_unit[fut]["key"], "reason": public_reason(err), "detail": str(err)[:300],
                        "at": c.utc_now()}])
                continue
            with lock:
                c.append_private_jsonl(path, [row])
            if n % 500 == 0:
                print(f"{set_name}: {n}/{len(todo)}", flush=True)
    except (c.PolicyStop, api.orc.SpendCapReached):
        for f in futures:
            f.cancel()
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    pool.shutdown(wait=True)
    draws = d3t.first_draws(c.read_resume_jsonl(path), system_hash)
    keys = {u["key"] for u in wanted}
    summary = {"set": set_name, "units": len(keys), "drawn": len(keys & set(draws)), "failures": failures,
               "length_stops": sum(draws[k]["finish_reason"] == "length" for k in keys & set(draws)),
               "system_sha256": system_hash}
    c.log_event("teacher", **summary)
    print(json.dumps(summary), flush=True)
    return summary


def public_reason(err: Exception) -> str:
    """Exception type and HTTP status only: provider response bodies stay in the private failures file."""
    status = getattr(err, "status", None) or getattr(getattr(err, "__cause__", None), "status", None)
    return type(err).__name__ + (f" (HTTP {status})" if status else "")


def missing_keys(set_name: str) -> list[str]:
    system_hash = c.sha256_text(d3t.teacher_system(set_name))
    draws = d3t.first_draws(c.read_resume_jsonl(c.PRIVATE / "teacher" / f"{set_name}.jsonl"), system_hash)
    return sorted(u["key"] for u in d3t.units(set_name, LEVEL) if u["key"] not in draws)


def failures_path(set_name: str):
    return c.PRIVATE / "teacher" / f"{set_name}.failures.jsonl"


def policy_stops() -> list[dict]:
    log = c.PUBLIC / "log.jsonl"
    return [e for e in c.read_jsonl(log) if e.get("event") == "policy_stop"] if log.exists() else []


def gaps() -> dict:
    """Amendment 4 and the coordinator's rerun rule: list each set's units without a first draw and why.

    A refusal raises PolicyStop, logs policy_stop and stops the whole run, so with no policy_stop event every gap
    is a non-policy failure (transport, timeout, invalid or empty non-refusal answer after retries) or a unit
    in flight when a run was stopped. Writes runs/S-001/arm_d4/teacher_gaps.json (counts and reasons only).
    """
    stops = len(policy_stops())
    out = {"policy_stop_events": stops, "sets": {}}
    fallback = ("no reason recorded (pre-06:15 teacher); a failed call or a unit in flight when a run was stopped; "
                + ("no policy_stop event is logged" if stops == 0 else f"{stops} policy_stop events are logged"))
    for s in c.SETS:
        recorded = {}
        if failures_path(s).exists():
            for r in c.read_jsonl(failures_path(s)):
                recorded[r["key"]] = r["reason"]
        missing = missing_keys(s)
        out["sets"][s] = {"gaps": len(missing), "units": [{"key": k, "reason": recorded.get(k, fallback)}
                                                          for k in missing]}
    c.write_once(c.PUBLIC / "teacher_gaps.json", out | {"at": c.utc_now()})
    return out


def check_rerun_listed(set_name: str) -> None:
    """The coordinator's rule: a set with draws is re-drawn only for the gaps listed in teacher_gaps.json."""
    path = c.PRIVATE / "teacher" / f"{set_name}.jsonl"
    if not path.exists() or path.stat().st_size == 0:
        return
    listed = c.PUBLIC / "teacher_gaps.json"
    if not listed.exists():
        raise SystemExit(f"{set_name}: run `teacher gaps` and report the list before any rerun")
    keys = sorted(u["key"] for u in json.loads(listed.read_text())["sets"][set_name]["units"])
    if keys != missing_keys(set_name):
        raise SystemExit(f"{set_name}: the gaps differ from teacher_gaps.json; the coordinator rules first")


def verify() -> None:
    """Equal dose (prereg 6): each set has a finished first draw for every unit under its frozen system prompt,
    and every set has the same unit keys. Writes runs/S-001/arm_d4/teacher_complete.json, else refuses."""
    frozen = json.loads((c.PUBLIC / "teacher_systems.json").read_text())
    keys, out = None, {}
    for s in c.SETS:
        system_hash = c.sha256_text(d3t.teacher_system(s))
        if system_hash != frozen[s]["sha256"]:
            raise SystemExit(f"{s}: teacher system prompt differs from the frozen one in teacher_systems.json")
        wanted = {u["key"] for u in d3t.units(s, LEVEL)}
        draws = d3t.first_draws(c.read_resume_jsonl(c.PRIVATE / "teacher" / f"{s}.jsonl"), system_hash)
        missing = wanted - set(draws)
        if missing:
            raise SystemExit(f"{s}: {len(missing)} of {len(wanted)} units have no draw; rerun the teacher for {s}")
        if keys is not None and wanted != keys:
            raise SystemExit(f"{s}: unit keys differ from {c.SETS[0]}'s; the shared pool is not shared")
        keys = wanted
        out[s] = {"units": len(wanted), "system_sha256": system_hash,
                  "length_stops": sum(draws[k]["finish_reason"] == "length" for k in wanted),
                  "file_sha256": c.sha256_file(c.PRIVATE / "teacher" / f"{s}.jsonl")}
    c.write_public_json("teacher_complete.json", {"sets": out, "at": c.utc_now()})
    c.log_event("teacher_complete", **{s: v["units"] for s, v in out.items()})
    print(json.dumps(out))


def main() -> None:
    c.verify_prereg()
    if sys.argv[1] == "verify":
        verify()
        return
    if sys.argv[1] == "gaps":
        print(json.dumps(gaps(), indent=1))
        return
    if policy_stops():
        raise SystemExit("a policy_stop is logged: amendment 4 forbids re-sending; the coordinator rules on any drop")
    sets = sys.argv[1].split(",")
    if not c.MINI and not APPROVAL.exists():
        raise SystemExit("the reviewer's Js approval is not recorded (runs/S-001/arm_d4/js_approval.json); no teacher draw")
    key = api.api_key()
    spend = c.guard(key)
    for s in sets:
        check_rerun_listed(s)
    for s in sets:
        run_set(s, key, spend)


if __name__ == "__main__":
    main()
