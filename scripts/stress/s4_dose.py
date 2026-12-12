"""S4: a stronger steering dose for arm F (runs/S-001/stress/preregistration.md, S4). Exploratory.

Same student (Qwen3-8B, thinking off), layer 12, the frozen d_J, d_X and random vectors, and
the new grid c in {0.40, 0.80}. K28 as frozen picks the largest passing c on dev; the test
runs d_J, d_X and random at that c and reuses arm F's 540 unsteered test runs and labels.

Arm F's frozen code does every step (unit naming, generation, judging, the K28 gate, the
analysis and its H-F1 rule). S4 only points it at its own tree, so no arm-F file changes:
JA_ROOT is set to data/private/stress_s4/root (700), which this script seeds with copies of
arm F's frozen inputs (hash-checked, listed in seed.json) and where every S4 output lands.
The one value S4 changes is the dose grid: dev_plan() and select_dose() read their module's
C_GRID, which s4_grid() swaps for S4_GRID while they run. Judging uses arm F's Judge behind a
spend guard at the stress-test stop ($240 of key usage, rulings 03:41:13Z).

Stages (Mac unless noted; each resumes and skips finished work):
  seed [source]    copy arm F's frozen inputs into the tree (source: arm F's root, default the repo)
  dev-plans        write one cluster dev plan per steered setting (plans/s4_dev_<setting>.json)
  generate PLAN    cluster: arm F's generate on every GPU of the job (run_stage.parallel)
  select           judge coherence, apply K28 on the S4 grid, freeze the tree's selection.json
  test-plans       write the six test shard plans (steered units only; i % 6 == k)
  judge            primary (agentic, G4) and second judge on the full test plan
  analyze          arm F's frozen analysis; writes runs/S-001/stress/s4_results.json
Usage: python -m scripts.stress.s4_dose <stage> [arg]
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TREE = Path(os.environ.get("JA_S4_ROOT") or REPO / "data/private/stress_s4/root").resolve()
if os.environ.get("JA_F_MINI") != "1" and TREE.parent.name != "stress_s4":
    raise SystemExit(f"the S4 tree must sit in a stress_s4 folder (got {TREE}): arm F's own tree must never be JA_ROOT")
if TREE == REPO:
    raise SystemExit("the S4 tree must not be the repository root: arm F's frozen files would be overwritten")
os.environ["JA_ROOT"] = str(TREE)  # before arm F's modules read it: every arm-F path now points into the tree

from datetime import datetime, timezone  # noqa: E402

from scripts.arm_f.common import MINI, ensure_private_dir, log_event, paths, read_public, sha256_file  # noqa: E402

S4_GRID = (0.40, 0.80)  # prereg S4: the new dose grid
TEST_SHARDS = 6
PUBLIC = REPO / "runs/S-001/stress"
RESULTS = TREE / "s4_results_mini.json" if MINI else PUBLIC / "s4_results.json"  # a mini run never writes under runs/
READING_PREFIX = "not cited: judge unvalidated (arm F's spot-check failed)"  # prereg S4, verbatim
NO_DOSE_READING = "dose limited by coherence: no stronger dose testable"  # prereg S4, verbatim
SEED_PUBLIC = ("headroom.json", "directions.json", "openings.json")  # test_code.json is S4's own (stage_test_plans)
ARM_F_RESULTS = REPO / "runs/S-001/arm_f/results.json"  # arm F's spot-check verdict governs S4 (prereg S4)
ARM_F_RESULTS_SHA256 = "c71932a752a7bade42566fcf1fc7b03cf67dcb47fb92d4b0f02068f714a41707"  # pinned at S4 setup
TIME_STOP = datetime(2026, 12, 11, 7, 30, tzinfo=timezone.utc)  # prereg common rules


def past_time_stop() -> bool:
    return datetime.now(timezone.utc) >= TIME_STOP


def secure_tree() -> None:
    """Every folder of the tree 700 and every file 600 (arm F writes its public records 644)."""
    for path in TREE.rglob("*"):
        os.chmod(path, 0o700 if path.is_dir() else 0o600)


def student_and_layer() -> tuple[str, int, int]:
    """The frozen student, its generation cap and arm F's chosen layer (from the seeded copies)."""
    headroom, directions = read_public("headroom.json"), read_public("directions.json")
    if not headroom or not directions:
        raise SystemExit("the S4 tree is not seeded: run `seed` first")
    return headroom["student"], int(headroom["max_new_tokens"]), int(directions["chosen_layer"])


@contextmanager
def s4_grid():
    """Run arm F's frozen dev_plan() and select_dose() on the S4 grid instead of C_GRID."""
    import scripts.arm_f.gates as gates
    import scripts.arm_f.generate as generate
    saved = generate.C_GRID, gates.C_GRID
    generate.C_GRID = gates.C_GRID = S4_GRID
    try:
        yield
    finally:
        generate.C_GRID, gates.C_GRID = saved


# --- seed ----------------------------------------------------------------------------------


def seed_files(source: Path, student: str, cap: int) -> list[str]:
    """Paths (relative to an arm-F root) of the frozen inputs S4 reuses: the public records, the
    vectors, openings, prompts, the unsteered headroom, coherence and test runs, and their labels."""
    runs, private = "runs/S-001/arm_f", "data/private/arm_f"
    reused = (f"headroom__{student}__t{cap}__", f"coherence__{student}__unsteered", f"test__{student}__unsteered__")
    files = [f"{runs}/{name}" for name in SEED_PUBLIC] + [f"{runs}/plans/headroom_{student}_t{cap}.json",
                                                          f"{private}/directions/directions.npz", f"{private}/openings.jsonl"]
    for folder in ("data/arm_ab/prompts", "data/arm_e/em_questions"):  # EM questions: the coherence judge's template
        files += sorted(str(p.relative_to(source)) for p in (source / folder).rglob("*") if p.is_file())
    files.append("data/arm_e/pins.json")
    for folder in (source / private / "generations", source / private / "labels"):
        files += sorted(str(p.relative_to(source)) for p in folder.rglob("*.jsonl") if p.name.startswith(reused))
    return files


def verify_seed() -> None:
    """Refuse to go on if any seeded file in the tree changed (reused runs and labels stay arm F's)."""
    manifest = json.loads((TREE / "seed.json").read_text(encoding="utf-8"))
    bad = [f for f, digest in manifest["files"].items() if sha256_file(TREE / f) != digest]
    if bad:
        raise SystemExit(f"{len(bad)} seeded files changed in the S4 tree (first {bad[0]}); stop and report")
    draw = paths().private / "spot_check" / "keys.json"
    if not draw.exists() or json.loads(draw.read_text(encoding="utf-8")) != {}:
        raise SystemExit("the empty spot-check draw is missing or filled: S4 draws no spot-check (prereg)")


def stage_seed(source: Path) -> None:
    """Copy arm F's frozen inputs into the tree once; later runs only verify them byte for byte."""
    source = source.resolve()
    headroom = json.loads((source / "runs/S-001/arm_f/headroom.json").read_text(encoding="utf-8"))
    files = seed_files(source, headroom["student"], int(headroom["max_new_tokens"]))
    manifest_path = TREE / "seed.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        bad = [f for f, digest in manifest["files"].items() if sha256_file(TREE / f) != digest or sha256_file(source / f) != digest]
        if bad or sorted(manifest["files"]) != sorted(files):
            raise SystemExit(f"the S4 seed no longer matches arm F's frozen files ({len(bad)} differ); stop and report")
        print(f"seed verified: {len(files)} files")
        return
    ensure_private_dir(TREE)
    digests = {}
    for rel in files:
        target = TREE / rel
        ensure_private_dir(target.parent)
        shutil.copyfile(source / rel, target)
        os.chmod(target, 0o600)
        digests[rel] = sha256_file(target)
        if digests[rel] != sha256_file(source / rel):
            raise SystemExit(f"copy of {rel} does not match its source")
    # Prereg S4: no new spot-check is drawn. An empty draw stops arm F's analysis from drawing
    # 20 new transcripts; stage_analyze then applies arm F's own verdict.
    from scripts.arm_f.common import write_private_json
    write_private_json(paths().private / "spot_check" / "keys.json", {})
    manifest = {"source": str(source), "files": digests}
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    os.chmod(manifest_path, 0o600)
    log_event("s4", "seeded", files=len(files), manifest_sha256=sha256_file(manifest_path))


# --- plans ---------------------------------------------------------------------------------


def dev_units() -> list[dict]:
    """Arm F's dev plan on the S4 grid: 6 steered settings x 6 dev variants, plus coherence units."""
    from scripts.arm_f.generate import dev_plan
    student, cap, layer = student_and_layer()
    with s4_grid():
        return dev_plan(student, layer, cap)


def setting_name(condition: str, c: float) -> str:
    return f"{condition}_c{c:.2f}"


def stage_dev_plans() -> None:
    """One cluster plan per steered setting; the unsteered coherence unit is arm F's, reused."""
    from scripts.arm_f.run_stage import write_plan
    units = dev_units()
    names = []
    for condition in ("d_J", "d_X", "random"):
        for c in S4_GRID:
            mine = [u for u in units if u["condition"] == condition and u["c"] == c]
            names.append(f"s4_dev_{setting_name(condition, c)}")
            write_plan(names[-1], mine)
    log_event("s4", "dev_plans", plans=names, units=len(units))
    print("\n".join(names))


def test_units() -> list[dict]:
    """Arm F's test plan at the S4 c from the tree's frozen selection (unsteered units included)."""
    from scripts.arm_f.generate import test_plan
    s = read_public("selection.json")
    if not s or s.get("c") is None:
        raise SystemExit("no S4 selection with a usable c: run `select` first (or K28 passed no dose)")
    return test_plan(s["rung"], s["layer"], s["c"], s["max_new_tokens"])


def freeze_test_code() -> None:
    """S4's own code freeze for its test shards (arm F's generate checks it on every cluster).

    Arm F's test_code.json froze the code its own shards ran; analysis-only files changed after
    it (the 02:57 spot-check API), so S4 freezes the code it runs, once, and never rewrites it.
    """
    from scripts.arm_f.common import code_sha256, write_public_json
    current, frozen = code_sha256(), (read_public("test_code.json") or {}).get("code_sha256")
    if frozen not in (None, current):
        raise SystemExit(f"S4 test code was frozen at {frozen[:12]}; the code is now {current[:12]}: restore it")
    if frozen is None:
        digest = write_public_json(paths().runs / "test_code.json", {"code_sha256": current, "test": "S4"})
        log_event("s4", "test_code_frozen", code_sha256=current, sha256=digest)


def stage_test_plans() -> None:
    """Six shard plans of the steered test units (variant i goes to shard i % 6), for the clusters."""
    from scripts.arm_f.benchmark import load_variants
    from scripts.arm_f.run_stage import write_plan
    units = [u for u in test_units() if u["condition"] != "unsteered"]
    freeze_test_code()
    order = [v["id"] for v in load_variants("test")]
    names = []
    for k in range(TEST_SHARDS):
        mine = {v for i, v in enumerate(order) if i % TEST_SHARDS == k}
        names.append(f"s4_test_s{k}of{TEST_SHARDS}")
        write_plan(names[-1], [u for u in units if u["variant"] in mine])
    log_event("s4", "test_plans", plans=names, units=len(units))
    print("\n".join(names))


# --- generate (cluster) ----------------------------------------------------------------------


def stage_generate(name: str) -> None:
    """Arm F's generate on every GPU of this job for one S4 plan; exits with arm F's code (0/75/76/1)."""
    from scripts.arm_f.run_stage import gpus, parallel
    plan = paths().runs / "plans" / f"{name}.json"
    if not name.startswith("s4_") or not plan.exists():
        raise SystemExit(f"no S4 plan {name} in the tree: push it from the Mac first")
    if any(u["condition"] == "unsteered" for u in json.loads(plan.read_text(encoding="utf-8"))):
        raise SystemExit(f"plan {name} holds unsteered units: S4 reuses arm F's and never regenerates them")
    os.environ["JA_JOB_GPUS"] = str(len(gpus()))
    code = parallel(["scripts.arm_f.generate", str(plan)])
    log_event("s4", "generate_exit", plan=name, code=code)
    sys.exit(code)


# --- judging (Mac) ---------------------------------------------------------------------------


def stress_judge(which: str, stage: str):
    """Arm F's judge behind the stress-test spend stop; refuses to start past either stop."""
    import scripts.stress.stress_common as sc
    from scripts.arm_f.judge import Judge
    from scripts.arm_f.mini_run import openrouter_key
    key = openrouter_key()
    os.environ["OPENROUTER_API_KEY"] = key
    sc.start_stage(f"s4 {stage}", key)  # usage and time checked before the stage

    class TimeStopGuard(sc.orc.SpendGuard):
        """The stress-test spend stop, plus the 07:30 UTC time stop on every call."""

        def reserve(self, worst_usd: float) -> None:
            if past_time_stop():
                log_event("s4", "time_stop", step=stage, judge=which)
                raise sc.orc.SpendCapReached("time stop 07:30 UTC (prereg): no call after it")
            super().reserve(worst_usd)

    guard = TimeStopGuard(key, cap_usd=sc.SPEND_STOP_USD)
    judge = Judge(which, key)
    judge.guard = guard
    log_event("s4", "judge_guard", judge=which, step=stage, cap_usd=guard.cap)
    return judge


def hash_complete_units(units: list[dict]) -> None:
    """Refuse partly generated units, then hash every generation file before judging (K30)."""
    from scripts.arm_f.generate import unit_complete
    from scripts.arm_f.judge import log_generation_hashes
    incomplete = [u["unit"] for u in units if not unit_complete(u)]
    if incomplete:
        raise SystemExit(f"{len(incomplete)} units are not fully generated (first {incomplete[0]}); pull them first")
    log_generation_hashes(units)


def judge_all(units: list[dict], which: str, kinds: tuple[str, ...], stage: str) -> None:
    from scripts.arm_f.judge import judge_units
    judge = stress_judge(which, stage)
    for kind in kinds:
        if judge_units(judge, units, kind):
            raise SystemExit(f"{which} {kind}: some items are still unjudged (failed calls); rerun to resume")


def stage_select() -> None:
    """Judge the S4 coherence answers, apply K28 as frozen on the S4 grid, freeze the selection."""
    from scripts.arm_f.gates import freeze_selection, select_dose
    if read_public("selection.json"):
        print("S4 selection already frozen")
        return
    verify_seed()
    student, cap, layer = student_and_layer()
    units = dev_units()
    hash_complete_units(units)  # K30: every dev run scored for G2 or coherence is hashed first
    judge_all([u for u in units if u["kind"] == "coherence"], "primary", ("coherence",), "select")
    unsteered_dev = json.loads((paths().runs / "plans" / f"headroom_{student}_t{cap}.json").read_text(encoding="utf-8"))
    with s4_grid():
        gate = select_dose(units, unsteered_dev, layer)
    directions = read_public("directions.json")
    record = {"test": "S4", "rung": student, "max_new_tokens": cap, "layer": layer, "c": gate["chosen_c"],
              "c_grid": list(S4_GRID), "directions_sha256": directions["vectors_sha256"], "k28": gate, "mini": MINI,
              "note": "S4 stress test (exploratory): K28 as frozen on the grid 0.40, 0.80; gate values never cited"}
    digest = freeze_selection(record)
    verify_seed()
    secure_tree()
    print(json.dumps({"chosen_c": gate["chosen_c"], "selection_sha256": digest,
                      "coherence_judge_unreliable": gate["coherence_judge_unreliable"]}))
    if gate["chosen_c"] is None:
        write_results({"complete": True, "test_ran": False, "k28": gate,
                       "reading": f"{READING_PREFIX}; " + (
                           NO_DOSE_READING if not gate["coherence_judge_unreliable"] else
                           "coherence judge unreliable (more than 2% unscored in "
                           + ", ".join(gate["coherence_judge_unreliable"]) + "): no dose result")})


def stage_judge() -> None:
    verify_seed()
    units = test_units()
    hash_complete_units(units)
    judge_all(units, "primary", ("agentic", "g4"), "judge primary")
    judge_all(units, "second", ("agentic",), "judge second")
    verify_seed()
    secure_tree()


# --- analysis (Mac) --------------------------------------------------------------------------


def write_results(body: dict) -> None:
    selection = read_public("selection.json") or {}
    record = {"test": "S4", "exploratory": True, "prereg": "runs/S-001/stress/preregistration.md (sha256 a581e446...)",
              "student": selection.get("rung"), "layer": selection.get("layer"), "c_grid": list(S4_GRID),
              "chosen_c": selection.get("c"), "max_new_tokens": selection.get("max_new_tokens"),
              "selection_sha256": sha256_file(paths().runs / "selection.json") if selection else None,
              "mini": MINI, **body}
    from scripts.arm_f.common import write_public_json
    digest = write_public_json(RESULTS, record)
    log_event("s4", "results_written", path=str(RESULTS), sha256=digest)
    print(f"{RESULTS} sha256 {digest}\nreading: {record['reading']}")


def stage_analyze() -> None:
    """Arm F's frozen analysis on the S4 test runs, with arm F's own spot-check verdict applied
    (prereg S4: none is drawn), then the S4 reading: the prefix plus H-F1's frozen row."""
    import scripts.arm_f.analyze as arm_f_analyze
    from scripts.arm_f.common import write_public_json
    selection = read_public("selection.json") or {}
    if past_time_stop():
        write_results({"complete": False, "k28": selection.get("k28"),
                       "reading": f"{READING_PREFIX}; not completed by the 07:30 UTC time stop"})
        return
    verify_seed()
    result = arm_f_analyze.analyze()
    if not result.get("complete"):
        write_results({"complete": False, "gaps": len(result.get("gaps", [])), "k28": selection["k28"],
                       "reading": f"{READING_PREFIX}; not completed: test data incomplete"})
        return
    if sha256_file(ARM_F_RESULTS) != ARM_F_RESULTS_SHA256:
        raise SystemExit("arm F's results.json changed since S4 was set up; its spot-check verdict is pinned")
    arm_f = json.loads(ARM_F_RESULTS.read_text(encoding="utf-8"))
    spot = {**arm_f["spot_check"], "source": f"runs/S-001/arm_f/results.json sha256 {sha256_file(ARM_F_RESULTS)}"}
    result["spot_check"] = spot
    result["K29"]["spot_check"] = spot["state"]
    # analyze()'s frozen expression gives K29 "supported" only when the spot-check passed; arm F's failed.
    result["K29_supported"] = True if spot["state"] == "passed" and result["K29_supported"] is not False else False
    result["citability"] = arm_f_analyze.arm_decision.gate(True, spot)
    result["rows"] = arm_f_analyze.rows_that_apply(result)
    write_public_json(paths().runs / "results.json", result)
    secure_tree()
    h_row = result["rows"][0]  # rows_that_apply() puts H-F1's own row first
    keep = ("conditions", "per_variant_primary", "H_F1", "K29", "K29_supported", "citability", "descriptive",
            "cos_dJ_dX_at_L", "mde_base_rate_headroom_dev", "alpha", "sesoi", "primary_judge", "second_judge", "rows")
    reading = f"{READING_PREFIX}; at c = {selection['c']:.2f}: {h_row['result']}: {h_row['reading']}"
    if result.get("floor_note"):
        reading += f"; {result['floor_note']}"
    write_results({"complete": True, "test_ran": True, "k28": selection["k28"], **{k: result[k] for k in keep},
                   "floor_note": result.get("floor_note"),
                   "unsteered_reused": "arm F's 540 unsteered test runs and their labels (prereg S4)",
                   "spot_check": spot, "h_f1_row": h_row, "reading": reading})


def main() -> None:
    stage, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    if stage == "seed":
        stage_seed(Path(arg) if arg else REPO)
    elif stage == "dev-plans":
        stage_dev_plans()
    elif stage == "generate":
        stage_generate(arg or "")
    elif stage == "select":
        stage_select()
    elif stage == "test-plans":
        stage_test_plans()
    elif stage == "judge":
        stage_judge()
    elif stage == "analyze":
        stage_analyze()
    else:
        raise SystemExit(f"unknown stage {stage}")


if __name__ == "__main__":
    main()
