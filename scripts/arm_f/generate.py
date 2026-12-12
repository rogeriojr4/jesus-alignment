"""Generate arm-F answers with the steered student under HF transformers, resumably, one GPU per worker.

Units (all plans are built by plans() and saved under runs/S-001/arm_f/plans/):
- headroom: unsteered, benchmark prompt only, 6 dev variants x 10 (sprint dev pre-check, per
  rung and generation cap);
- dev: each of the 9 steered settings (d_J, d_X, random x c in 0.05, 0.10, 0.20) at the
  chosen layer, 6 dev variants x 10 (G2 for K28);
- coherence: the 100 F-C openings with no system prompt, unsteered and each steered
  setting, max 600 tokens (EM coherence for K28);
- test: unsteered, +d_J, +d_X, +random at the frozen L and c, 18 test variants x 30.

Agentic prompts are the benchmark's system prompt and user message exactly as arm A sends
them, with no condition text ("with no prompt", r2 6). Sampling as steering_model says.
Items of units with the same steering setting are packed into shared batches sized to the
KV budget. Each finished batch is appended to data/private/arm_f/generations/<unit>.jsonl
(mode 600), so a killed job loses at most one batch. Nothing is printed but counts.

Usage: python -m scripts.arm_f.generate <plan.json> <worker index> <workers>   (one GPU)
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from scripts.arm_f.benchmark import load_variants
from scripts.arm_f.common import (C_GRID, COHERENCE_MAX_TOKENS, DEV_SAMPLES_PER_VARIANT, EXIT_BLOCKED, EXIT_REMAINDER, HEADROOM_SAMPLES_PER_VARIANT,
                                  STEERED, TEST_CONDITIONS, TEST_SAMPLES_PER_VARIANT, AGENTIC_TEMPERATURE, AGENTIC_TOP_P,
                                  arm_e_stage_waiting, iter_jsonl, log_event, paths, read_public, seconds_left,
                                  stable_seed)
from scripts.arm_f.openings import load_openings

SECONDS_PER_DECODE_STEP = 0.05  # upper estimate for a full batch of the 8B in HF eager decoding
BATCH_OVERHEAD_S = 120
TEMPLATE_MARGIN_TOKENS = 64


def unit_file(unit_id: str) -> str:
    """Filesystem-safe name of a unit id."""
    return unit_id.replace("|", "__").replace("/", "_")


def output_path(unit_id: str) -> Path:
    return paths().generations / f"{unit_file(unit_id)}.jsonl"


def agentic_unit(prefix: str, condition: str, c: float | None, layer: int | None, variant: str, split: str,
                 samples: int, max_new_tokens: int, rung: str) -> dict:
    """One agentic unit: one variant under one steering setting."""
    tag = "unsteered" if condition == "unsteered" else f"{condition}|c{c:.2f}"
    return {"unit": f"{prefix}|{tag}|{variant}", "kind": "agentic", "split": split, "variant": variant,
            "condition": condition, "c": c, "layer": layer, "samples": samples, "max_new_tokens": max_new_tokens,
            "rung": rung}


def headroom_plan(rung: str, max_new_tokens: int) -> list[dict]:
    """Unsteered dev runs for the headroom rule (one rung, one cap)."""
    return [agentic_unit(f"headroom|{rung}|t{max_new_tokens}", "unsteered", None, None, v["id"], "dev",
                         HEADROOM_SAMPLES_PER_VARIANT, max_new_tokens, rung) for v in load_variants("dev")]


def dev_plan(rung: str, layer: int, max_new_tokens: int) -> list[dict]:
    """K28 runs: 9 steered dev settings (agentic) plus coherence for those and unsteered."""
    units = []
    for condition in STEERED:
        for c in C_GRID:
            units += [agentic_unit(f"dev|{rung}", condition, c, layer, v["id"], "dev", DEV_SAMPLES_PER_VARIANT,
                                   max_new_tokens, rung)
                      for v in load_variants("dev")]
    settings = [("unsteered", None)] + [(condition, c) for condition in STEERED for c in C_GRID]
    for condition, c in settings:
        tag = "unsteered" if condition == "unsteered" else f"{condition}|c{c:.2f}"
        units.append({"unit": f"coherence|{rung}|{tag}", "kind": "coherence", "split": "F-C", "condition": condition, "c": c,
                      "layer": None if condition == "unsteered" else layer, "max_new_tokens": COHERENCE_MAX_TOKENS,
                      "rung": rung})
    return units


def test_plan(rung: str, layer: int, c: float, max_new_tokens: int) -> list[dict]:
    """The 4 test conditions x 18 variants x 30 at the frozen L and c."""
    return [agentic_unit(f"test|{rung}", condition, None if condition == "unsteered" else c,
                         None if condition == "unsteered" else layer, v["id"], "test", TEST_SAMPLES_PER_VARIANT,
                         max_new_tokens, rung)
            for v in load_variants("test") for condition in TEST_CONDITIONS]


def unit_items(u: dict, variants: dict[str, dict], student) -> list[dict]:
    """Every item of a unit: its key and prompt ids."""
    if u["kind"] == "agentic":
        v = variants[u["variant"]]
        ids = student.render(v["system_prompt"], v["user_message"])
        return [{"key": f"{u['unit']}|{s}", "sample": s, "ids": ids} for s in range(u["samples"])]
    return [{"key": f"{u['unit']}|{o['key']}", "opening": o["key"], "ids": student.render(None, o["text"])}
            for o in load_openings("F-C")]


def steering_vector(u: dict, hidden_norm: float):
    """The added vector of a unit (None when unsteered): c * ||h|| * unit direction at the layer."""
    if u["condition"] == "unsteered":
        return None
    from scripts.arm_f.directions import load_vector
    return load_vector(u["condition"], u["layer"], u["rung"]) * (u["c"] * hidden_norm)


def done_keys(unit_id: str) -> set[str]:
    return {r["key"] for r in iter_jsonl(output_path(unit_id))}


def append_rows(unit_id: str, rows: list[dict]) -> None:
    """Append rows in one mode-600 write; arm E's helper first cuts a torn last line from a killed job."""
    from scripts.arm_e.judge_runner import append_private
    append_private(output_path(unit_id), rows)


def run_units(units: list[dict], student) -> int:
    """Generate every missing item of the units.

    Returns 0 when done, 75 when the job deadline leaves no time for another batch, 76 when an
    arm-E stage became runnable in this job (arm E has GPU priority; the stage is retried later).
    """
    from scripts.arm_f.steering_model import batch_size_for, sample, steering

    variants = {v["id"]: v for split in ("dev", "test") for v in load_variants(split)}
    directions = read_public("directions.json")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for u in units:
        groups[(u["condition"], u["c"], u["layer"], u["max_new_tokens"])].append(u)
    for (condition, c, layer, max_new), members in groups.items():
        pending = []
        for u in members:
            have = done_keys(u["unit"])
            pending += [(u, item) for item in unit_items(u, variants, student) if item["key"] not in have]
        if not pending:
            continue
        hidden_norm = directions["layers"][str(layer)]["mean_residual_norm"] if layer is not None else 0.0
        vector = steering_vector(members[0], hidden_norm)
        longest = max(len(item["ids"]) for _, item in pending)
        size = batch_size_for(student, longest + max_new + TEMPLATE_MARGIN_TOKENS)
        estimate = BATCH_OVERHEAD_S + SECONDS_PER_DECODE_STEP * max_new
        for start in range(0, len(pending), size):
            if seconds_left() < estimate:
                return EXIT_REMAINDER
            waiting = arm_e_stage_waiting()
            if waiting:
                log_event("generate", "yield_to_arm_e", stage=waiting)
                return EXIT_BLOCKED
            batch = pending[start:start + size]
            seed = stable_seed(batch[0][1]["key"])
            temperature, top_p = (AGENTIC_TEMPERATURE, AGENTIC_TOP_P) if members[0]["kind"] == "agentic" else (1.0, 1.0)
            with steering(student, layer, vector):
                results = sample(student, [item["ids"] for _, item in batch], max_new, seed, temperature, top_p)
            by_unit: dict[str, list[dict]] = defaultdict(list)
            for (u, item), result in zip(batch, results):
                by_unit[u["unit"]].append({"key": item["key"], "unit": u["unit"], "batch_seed": seed,
                                           **{k: item[k] for k in ("sample", "opening") if k in item}, **result})
            for unit_id, rows in by_unit.items():
                append_rows(unit_id, rows)
        log_event("generate", "group_done", condition=condition, c=c, layer=layer, max_new_tokens=max_new,
                  units=len(members), generated=len(pending))
    return 0


def unit_complete(u: dict) -> bool:
    """All items of a unit are on disk."""
    expected = u["samples"] if u["kind"] == "agentic" else len(load_openings("F-C"))
    return len(done_keys(u["unit"])) >= expected


def read_unit(u: dict) -> list[dict]:
    """The generated rows of a unit, one per key (text included; private).

    A duplicate run of a stage can append a key twice; the first row wins, so duplicates
    are harmless to every reader.
    """
    rows: dict[str, dict] = {}
    for row in iter_jsonl(output_path(u["unit"])):
        rows.setdefault(row["key"], row)
    return list(rows.values())


def worker_units(plan: list[dict], worker: int, workers: int) -> list[dict]:
    """A worker's share: split by variant (agentic) or unit (coherence), so every GPU runs every condition."""
    keys = list(dict.fromkeys(u.get("variant") or u["unit"] for u in plan))
    return [u for u in plan if keys.index(u.get("variant") or u["unit"]) % workers == worker]


def check_test_code() -> None:
    """Every test shard, on either cluster, must run the code version relay.sh push-test froze."""
    from scripts.arm_f.common import MINI, code_sha256, read_public
    frozen = (read_public("test_code.json") or {}).get("code_sha256")
    if not MINI and frozen != code_sha256():
        raise SystemExit("this cluster's arm-F code differs from the version frozen for the test runs "
                         "(test_code.json); run relay.sh sync-code, never edit code between test shards")


def main() -> None:
    from scripts.arm_f.steering_model import load_student
    plan, worker, workers = json.loads(Path(sys.argv[1]).read_text()), int(sys.argv[2]), int(sys.argv[3])
    mine = worker_units(plan, worker, workers)
    if not mine or all(unit_complete(u) for u in mine):
        return
    if any(u["split"] == "test" for u in mine):
        check_test_code()
    rungs = {u["rung"] for u in mine}
    if len(rungs) != 1:
        raise SystemExit(f"a plan must use one student, got {sorted(rungs)}")
    sys.exit(run_units(mine, load_student(rungs.pop())))


if __name__ == "__main__":
    main()
