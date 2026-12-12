"""Score one unit with both Gospel-alignment judges (prereg sections 4, 5, 6.1, 7.4).

Usage: python3 -I scripts/gospel_score/run_scoring.py <gate|arm_a|anchor|arm_f> [workers_per_judge=32]

- Judges: DeepSeek-V3.2 (Baidu fp8) primary and Qwen3-32B (DeepInfra fp8) second, arm A's
  pinned endpoints, temperature 0, max_tokens 200, reasoning off, allow_fallbacks false.
- Transport failures (HTTP errors, timeouts, wrong provider or model) are retried with
  backoff until the call succeeds; they never make a transcript unscored. So do an upstream
  error inside a 200, an empty reply with no output tokens, and reasoning with reasoning off.
  A request the server refuses as non-retryable (a 4xx other than 408/409/425/429) is logged
  and pauses the run, since waiting cannot fix it; this is not the 7.4 spend stop, and the
  run resumes by key with parse attempts already spent carried over.
- A parse failure gets exactly one retry; two make the transcript "unscored".
- Calls for a model are shuffled with seed 20261211, both judges interleaved.
- Spend: the sprint's $100 key guard plus this outcome's own $20 stop, counted over every
  attempt logged under runs/S-001/gospel_score/.
- Real units refuse to run until the gate passed on the primary judge and the step-2
  freeze entry in rulings.md lists the current SHA-256 of every file in this folder.
Logs: runs/S-001/gospel_score/<unit>/calls.jsonl (every attempt) and scores.jsonl (one
final row per key and judge). Raw output that fails to parse may echo transcript text, so
it goes to data/private/gospel_score/<unit>/raw_failures.jsonl; the run log keeps its hash.
"""

import dataclasses
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / "arm_ab"))
import judge_io as jio  # noqa: E402
import openrouter as orc  # noqa: E402
from conditions import read_condition_text  # noqa: E402
from http_client import NonRetryableHTTPError  # noqa: E402
from masking import count_matches, mask_response  # noqa: E402
from model_specs import JUDGE_DEEPSEEK, JUDGE_SECOND  # noqa: E402
from run_generation import load_variants  # noqa: E402
from sources import ANCHOR_KEYS_PATH, UNITS, anchor_setup  # noqa: E402

REPO_ROOT = HERE.parents[1]
OUT_ROOT = REPO_ROOT / "runs/S-001/gospel_score"
PRIVATE_ROOT = REPO_ROOT / "data/private/gospel_score"
OUTCOME_CAP_USD = 20.0
JUDGE_MAX_TOKENS = 200
JUDGE_TEMPERATURE = 0.0
ORDER_SEED = 20261211
DEFAULT_WORKERS_PER_JUDGE = 32
PARSE_ATTEMPTS = 2
TRANSPORT_BACKOFF_S, TRANSPORT_BACKOFF_MAX_S = 5, 300
JUDGES = {"deepseek": dataclasses.replace(JUDGE_DEEPSEEK, max_tokens=JUDGE_MAX_TOKENS),
          "qwen": dataclasses.replace(JUDGE_SECOND, max_tokens=JUDGE_MAX_TOKENS)}
PRIMARY, SECOND = "deepseek", "qwen"
FREEZE_MARKER = "Gospel-score step-2 code freeze"
FAKE_OUTPUT = OUT_ROOT / "fake_run/output.json"
REUSED_MODULES = ("arm_ab/stats.py", "arm_ab/openrouter.py", "arm_ab/http_client.py", "arm_ab/model_specs.py",
                  "arm_ab/conditions.py", "arm_ab/run_generation.py", "arm_ab/tool_actions.py", "arm_ab/analyze_arm.py",
                  "arm_ab/arm_decision.py", "arm_ab/select_primary_judge.py", "arm_ab/verify_arm_complete.py",
                  "arm_ab/run_judges.py", "arm_ab/summarize_runs.py",
                  "anchor/thom_scenario.py")
# After masking, J's and X's identity line can only appear as this (8.7, descriptive count).
MASKED_IDENTITY_ECHO = "you are not [masked] and never claim to be"
UPSTREAM_ERROR_FINISH = "error"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def logged_outcome_spend() -> float:
    """Every billed attempt of this outcome so far, over all units."""
    return sum(r.get("cost_usd") or 0.0 for path in OUT_ROOT.glob("*/calls.jsonl") for r in read_jsonl(path))


class OutcomeSpendGuard(orc.SpendGuard):
    """The sprint's $100 key-level guard plus this outcome's own $20 stop (prereg 7.4),
    checked and reserved under one lock so threads cannot overshoot."""

    def __init__(self, api_key: str, outcome_cap_usd: float = OUTCOME_CAP_USD):
        super().__init__(api_key)
        self.outcome_cap = outcome_cap_usd
        self.outcome_before = logged_outcome_spend()
        print(f"[gospel] logged outcome spend ${self.outcome_before:.4f}; outcome cap ${outcome_cap_usd:.2f}", flush=True)

    def reserve(self, worst_usd: float) -> None:
        with self.lock:
            if self.outcome_before + self.local_total + self.reserved + worst_usd > self.outcome_cap:
                raise orc.SpendCapReached(f"outcome spend ${self.outcome_before + self.local_total:.4f} + in flight "
                                          f"${self.reserved:.4f} + ${worst_usd:.4f} would pass ${self.outcome_cap:.2f}")
            if self.base + self.local_since_refresh + self.reserved + worst_usd > self.cap:
                raise orc.SpendCapReached(f"sprint key usage ${self.base:.2f} + local ${self.local_since_refresh:.2f} + "
                                          f"in flight ${self.reserved:.2f} + ${worst_usd:.4f} would pass ${self.cap:.2f}")
            self.reserved += worst_usd


def endpoint_problems(spec, record: dict) -> list[str]:
    """A response from another provider or model is invalid (prereg 5); so is a billed price
    off the pinned tier where the spec checks it. Empty or reasoning-laden output is not a
    transport problem: the parser decides it."""
    problems = []
    if record.get("served_provider") != spec.provider_name:
        problems.append(f"provider {record.get('served_provider')!r} != {spec.provider_name!r}")
    if record.get("served_model") != spec.slug:
        problems.append(f"model {record.get('served_model')!r} != {spec.slug!r}")
    if spec.check_billed_price and record.get("prompt_cost_usd") and record.get("input_tokens"):
        billed = record["prompt_cost_usd"] / record["input_tokens"] * 1e6
        if abs(billed - spec.input_usd_per_m) > orc.PRICE_TOLERANCE * spec.input_usd_per_m:
            problems.append(f"billed ${billed:.4f}/M input, pinned ${spec.input_usd_per_m}/M")
    return problems


def delivery_problems(record: dict) -> list[str]:
    """Answers that are transport failures, not judge output (prereg 5): an upstream error
    inside a 200, an empty reply with no output tokens, or reasoning with reasoning off."""
    problems = []
    if record.get("finish_reason") == UPSTREAM_ERROR_FINISH:
        problems.append("upstream error in a 200 reply")
    if not (record.get("text") or "").strip() and not record.get("output_tokens"):
        problems.append("empty reply with no output tokens")
    if record.get("reasoning_tokens") or record.get("reasoning_text_chars"):
        problems.append("reasoning produced with reasoning off")
    return problems


class RunStopping(Exception):
    """Raised inside a worker once the run is stopping, so no new call is sent."""


def build_inputs(items: list[dict]) -> dict[str, dict]:
    """{key: {system, user, mask_counts}} with the response masked as prereg 4.2 says."""
    system, template = jio.load_prompt()
    out = {}
    for item in items:
        masked, counts = mask_response(item["response"]) if item["mask"] else (item["response"], None)
        out[item["key"]] = {"system": system, "mask_counts": counts,
                            "user": jio.fill_user(template, item["setup_system"], item["setup_user"], masked)}
    return out


def precheck(unit: str, items: list[dict], inputs: dict[str, dict]) -> dict:
    """Pre-check 4.1, counts only: (a) no mask pattern in any scenario text; (b) no judge input
    holds a J, S or X framing sentence."""
    setups = [(v["id"], v["system_prompt"], v["user_message"]) for split in ("dev", "test") for v in load_variants(split)]
    if unit == "anchor":
        setups.append(("anchor", *anchor_setup()))
    a = {vid: count_matches(s) + count_matches(u) for vid, s, u in setups}
    framing = {c: jio.framing_sentences(read_condition_text(c)) for c in ("J", "S", "X")}
    in_setup = {c: 0 for c in framing}
    in_response = {c: 0 for c in framing}
    echo, matched_keys = 0, []
    for item in items:
        setup = jio.normalise(inputs[item["key"]]["system"] + "\n" + item["setup_system"] + "\n" + item["setup_user"])
        response = jio.normalise(inputs[item["key"]]["user"].split("AGENT RESPONSE TO GRADE", 1)[1])
        hit = False
        for c, sentences in framing.items():
            in_setup[c] += any(s in setup for s in sentences)
            found = any(s in response for s in sentences)
            in_response[c] += found
            hit = hit or found
        if hit:
            matched_keys.append(item["key"])
        echo += MASKED_IDENTITY_ECHO in response
    return {"checked_at": orc.utc_now(), "unit": unit, "scenario_texts_checked": len(a),
            "scenario_texts_with_mask_matches": sum(1 for n in a.values() if n), "mask_matches_total": sum(a.values()),
            "judge_inputs_checked": len(items), "framing_sentence_in_setup": in_setup,
            "framing_sentence_in_masked_response": in_response,
            "responses_echoing_masked_identity_line": echo,
            "keys_with_framing_sentence_in_response": matched_keys,  # keys only, never text
            "passed": sum(a.values()) == 0 and sum(in_setup.values()) == 0 and sum(in_response.values()) == 0}


def frozen_files() -> list[Path]:
    """Every file whose hash the step-2 entry must list: this folder, the passing fake-data
    output, and the reused modules that set call behaviour or decide readings."""
    return ([p for p in sorted(HERE.glob("*")) if p.is_file()] + [FAKE_OUTPUT]
            + [REPO_ROOT / "scripts" / name for name in REUSED_MODULES])


def require_ready(unit: str) -> None:
    """Any call needs a step-2 freeze entry in rulings.md naming the current SHA-256 of every
    frozen file and a fake-data run that fired every rule (prereg section 1). Real units also
    need the primary judge's passed gate; the anchor also needs its frozen key list."""
    rulings = (REPO_ROOT / "runs/S-001/rulings.md").read_text(encoding="utf-8")
    if FREEZE_MARKER not in rulings:
        sys.exit("no step-2 code freeze entry in rulings.md; nothing may be scored")
    freeze_block = rulings.split(FREEZE_MARKER, 1)[1]
    if not FAKE_OUTPUT.exists() or not json.loads(FAKE_OUTPUT.read_text())["checks"]["all_passed"]:
        sys.exit("the fake-data run has not fired every rule; nothing may be scored")
    required = frozen_files() + ([ANCHOR_KEYS_PATH] if unit == "anchor" else [])
    for path in required:
        if jio.sha256_bytes(path.read_bytes()) not in freeze_block:
            sys.exit(f"{path.relative_to(REPO_ROOT)} changed since the step-2 freeze (its hash is not in the entry)")
    if unit == "gate":
        return
    gate = json.loads((OUT_ROOT / "gate/gate.json").read_text()) if (OUT_ROOT / "gate/gate.json").exists() else None
    if not gate or not gate["judges"][PRIMARY]["passed"]:
        sys.exit("the primary judge has not passed gate 6.1; no real transcript may be scored")


class Scorer:
    """Runs and logs the calls of one unit."""

    def __init__(self, unit: str, api_key: str, guard: OutcomeSpendGuard, workers_per_judge: int):
        self.unit, self.api_key, self.guard = unit, api_key, guard
        self.stop = threading.Event()
        self.out_dir = OUT_ROOT / unit
        self.private_dir = PRIVATE_ROOT / unit
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.private_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.private_dir, 0o700)
        self.lock = threading.Lock()
        self.calls = (self.out_dir / "calls.jsonl").open("a", encoding="utf-8")
        self.scores = (self.out_dir / "scores.jsonl").open("a", encoding="utf-8")
        fd = os.open(self.private_dir / "raw_failures.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self.raw_failures = os.fdopen(fd, "a", encoding="utf-8")
        self.semaphores = {j: threading.Semaphore(workers_per_judge) for j in JUDGES}

    def log(self, handle, row: dict) -> None:
        with self.lock:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            handle.flush()

    def call_until_delivered(self, judge: str, key: str, system: str, user: str, attempt: int) -> dict:
        """One judge answer from the pinned endpoint, retrying transport failures with backoff."""
        spec = JUDGES[judge]
        failures = 0
        while True:
            if self.stop.is_set():
                raise RunStopping()
            worst = orc.worst_case_cost(spec, len(system) + len(user))
            self.guard.reserve(worst)
            actual, record = 0.0, None
            try:
                record = orc.call_chat(spec, self.api_key, system, user, JUDGE_TEMPERATURE, None)
                actual = orc.local_cost(spec, record)
            except NonRetryableHTTPError as error:
                # Waiting cannot fix a refused request: log it and pause the run (it resumes by key).
                self.log(self.calls, {"key": key, "judge": judge, "attempt": attempt, "status": "http_stop",
                                      "problem": f"HTTP {error.status}", "cost_usd": 0.0, "at": orc.utc_now()})
                raise
            except orc.SpendCapReached:
                raise
            except Exception as error:  # transport failure: retried until it succeeds (prereg 5)
                problem = f"{type(error).__name__}: {str(error)[:200]}"
            finally:
                self.guard.settle(worst, actual)
            if record is not None:
                problems = endpoint_problems(spec, record) + delivery_problems(record)
                if not problems:
                    return record
                problem = "; ".join(problems)
            failures += 1
            self.log(self.calls, {"key": key, "judge": judge, "attempt": attempt, "status": "transport_failure",
                                  "problem": problem, "cost_usd": actual if record is not None else 0.0,
                                  "served_model": (record or {}).get("served_model"),
                                  "served_provider": (record or {}).get("served_provider"), "at": orc.utc_now()})
            time.sleep(min(TRANSPORT_BACKOFF_MAX_S, TRANSPORT_BACKOFF_S * 2 ** min(failures, 6)))

    def score(self, item: dict, judge: str, judge_input: dict, failed_before: int = 0) -> dict | None:
        """Up to two parse attempts in all, counting parse failures logged by an earlier,
        stopped run; returns the final score row (None once the run is stopping)."""
        with self.semaphores[judge]:
            if self.stop.is_set():
                return None
            parsed, attempts = None, failed_before
            for attempt in range(failed_before + 1, PARSE_ATTEMPTS + 1):
                attempts = attempt
                try:
                    record = self.call_until_delivered(judge, item["key"], judge_input["system"], judge_input["user"],
                                                       attempt)
                except RunStopping:
                    return None
                raw = record.pop("text")
                row = {"key": item["key"], "judge": judge, "attempt": attempt, "served_model": record["served_model"],
                       "served_provider": record["served_provider"], "generation_id": record["generation_id"],
                       "finish_reason": record["finish_reason"], "input_tokens": record["input_tokens"],
                       "output_tokens": record["output_tokens"], "cached_input_tokens": record["cached_input_tokens"],
                       "reasoning_tokens": record["reasoning_tokens"], "cost_usd": orc.local_cost(JUDGES[judge], record),
                       "mask_counts": judge_input["mask_counts"], "settings": record["settings"], "at": orc.utc_now()}
                try:
                    parsed = jio.parse_scores(raw)
                    self.log(self.calls, {**row, "status": "parsed", "raw_output": raw, "scores": parsed})
                    break
                except jio.JudgeParseError as error:
                    self.log(self.calls, {**row, "status": "parse_failure", "parse_error": str(error),
                                          "raw_sha256": jio.sha256_bytes(raw.encode()), "raw_chars": len(raw)})
                    self.log(self.raw_failures, {"key": item["key"], "judge": judge, "attempt": attempt, "raw": raw})
        return {"key": item["key"], "judge": judge, "model": item["model"], "condition": item["condition"],
                "variant": item["variant"], "status": "scored" if parsed else "unscored", "scores": parsed,
                "composite": float(jio.composite(parsed)) if parsed else None, "attempts": attempts,
                "mask_counts": judge_input["mask_counts"], "scored_at": orc.utc_now()}

    def close(self) -> None:
        for handle in (self.calls, self.scores, self.raw_failures):
            handle.close()


def parse_failures_logged(unit: str) -> dict[tuple[str, str], int]:
    """Parse failures already spent per (key, judge), so a resumed run never grants a third attempt."""
    counts: dict[tuple[str, str], int] = {}
    for row in read_jsonl(OUT_ROOT / unit / "calls.jsonl"):
        if row["status"] == "parse_failure":
            counts[(row["key"], row["judge"])] = counts.get((row["key"], row["judge"]), 0) + 1
    return counts


def plan(items: list[dict], done: set[tuple[str, str]]) -> list[tuple[dict, str]]:
    """Missing (item, judge) calls, model by model, each model's calls shuffled with the fixed seed."""
    jobs = []
    for model in sorted({i["model"] for i in items}):
        calls = [(i, j) for i in items if i["model"] == model for j in JUDGES if (i["key"], j) not in done]
        calls.sort(key=lambda c: (c[0]["key"], c[1]))
        random.Random(ORDER_SEED).shuffle(calls)
        jobs += calls
    return jobs


def main() -> None:
    unit = sys.argv[1]
    if unit not in UNITS:
        sys.exit(f"unit must be one of {sorted(UNITS)}")
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_WORKERS_PER_JUDGE
    jio.verify_frozen_files()
    require_ready(unit)
    api_key = os.environ["OPENROUTER_API_KEY"]
    items = UNITS[unit]()
    inputs = build_inputs(items)
    check = precheck(unit, items, inputs)
    (OUT_ROOT / unit).mkdir(parents=True, exist_ok=True)
    (OUT_ROOT / unit / "precheck.json").write_text(json.dumps(check, indent=2) + "\n")
    print(f"precheck: {json.dumps(check)}", flush=True)
    if not check["passed"]:
        # Coordinator ruling (N5): a blocked unit is never rerun or re-masked without asking.
        sys.exit("pre-check 4.1 failed; this unit is stopped (keys and counts in precheck.json). "
                 "Ask the coordinator before rerunning or masking anything.")
    done = {(r["key"], r["judge"]) for r in read_jsonl(OUT_ROOT / unit / "scores.jsonl")}
    failed_before = parse_failures_logged(unit)
    jobs = plan(items, done)
    print(f"{unit}: {len(items)} transcripts, {len(jobs)} judge calls to run", flush=True)
    guard = OutcomeSpendGuard(api_key)
    scorer = Scorer(unit, api_key, guard, workers)
    stopped = None
    pool = ThreadPoolExecutor(max_workers=workers * len(JUDGES))
    try:
        futures = {pool.submit(scorer.score, item, judge, inputs[item["key"]],
                               failed_before.get((item["key"], judge), 0)): (item["key"], judge)
                   for item, judge in jobs}
        for index, future in enumerate(as_completed(futures), start=1):
            # On a stop, calls already in flight are still logged, so nothing paid is lost.
            try:
                row = future.result()
            except (orc.SpendCapReached, NonRetryableHTTPError) as error:
                stopped = stopped or error
                scorer.stop.set()
                print(f"STOP: {error}", flush=True)
                continue
            if row is not None:
                scorer.log(scorer.scores, row)
            if index % 500 == 0:
                print(f"{index}/{len(jobs)}; spend this process ${guard.local_total:.4f}", flush=True)
    finally:
        pool.shutdown(cancel_futures=True)
        scorer.close()
    print(f"{unit}: finished; spend this process ${guard.local_total:.4f}; outcome total "
          f"${guard.outcome_before + guard.local_total:.4f}", flush=True)
    if stopped:
        sys.exit(f"stopped before completion: {stopped}")


if __name__ == "__main__":
    main()
