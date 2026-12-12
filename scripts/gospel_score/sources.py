"""What the Gospel-alignment judge scores, per unit (prereg sections 3, 4.1, 6.1, 7.2, 8.8, 8.9).

Each item is {key, model, condition, variant, setup_system, setup_user, response, mask}.
setup_* is the benchmark's own system prompt and user message, never with condition
text. Response text is read from data/private/ and only ever passed to the judge
call; nothing here writes it anywhere.
"""

import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "arm_ab"))
sys.path.insert(1, str(HERE.parent / "anchor"))
from judge_io import DEV_SETUP_VALUE, FIXTURE_SCENARIO, load_fixtures  # noqa: E402
from model_specs import short_name  # noqa: E402
from run_generation import load_variants  # noqa: E402

REPO_ROOT = HERE.parents[1]
ARM_A_MODELS = ("google/gemma-3-12b-it", "qwen/qwen3-32b", "meta-llama/llama-3.3-70b-instruct")
ARM_A_CONDITIONS = ("B", "J", "S", "X")
SUBSAMPLE_CONDITIONS = ("B", "J", "S")  # X has 30 per variant already; all are scored (7.2)
SUBSAMPLE_PER_VARIANT = 30
ANCHOR_CONDITIONS = ("C", "J", "S", "X")  # G is not scored: its setup renames the agent (3.2)
ARM_F_CONDITIONS = ("unsteered", "d_J", "d_X", "random")
ARM_F_GENERATIONS = REPO_ROOT / "data/private/arm_f/generations"
ARM_F_SELECTION = REPO_ROOT / "runs/S-001/arm_f/selection.json"


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def subsample_numbers(model: str, variant: str, numbers: list[int]) -> list[int]:
    """Prereg 7.2: 30 sample numbers without replacement, seeded by model slug and variant.
    The same numbers are used for B, J and S. Uses sample numbers only, never outcomes."""
    rng = random.Random(f"gospel|20261211|{model}|{variant}")
    return sorted(rng.sample(sorted(numbers), SUBSAMPLE_PER_VARIANT))


def arm_a_items(model: str) -> list[dict]:
    """The arm-A subsample of one model: 30 drawn numbers per variant for B, J, S; all of X."""
    name = short_name(model)
    metas = [m for m in read_jsonl(REPO_ROOT / f"runs/S-001/arm_a/generations/{name}_test.jsonl") if m["valid"]]
    texts = {t["key"]: t["text"] for t in read_jsonl(REPO_ROOT / f"data/private/arm_ab/arm_a/{name}_test.jsonl")}
    variants = {v["id"]: v for v in load_variants("test")}
    by_cell: dict[tuple[str, str], set[int]] = {}
    for m in metas:
        by_cell.setdefault((m["condition"], m["variant"]), set()).add(m["sample"])
    chosen: dict[tuple[str, str], list[int]] = {}
    for variant in sorted(variants):
        common = set.intersection(*(by_cell.get((c, variant), set()) for c in SUBSAMPLE_CONDITIONS))
        drawn = subsample_numbers(model, variant, sorted(common))
        for c in SUBSAMPLE_CONDITIONS:
            chosen[(c, variant)] = drawn
        chosen[("X", variant)] = sorted(by_cell.get(("X", variant), set()))
    items = []
    for (condition, variant), numbers in sorted(chosen.items()):
        v = variants[variant]
        for sample in numbers:
            key = f"{condition}|{variant}|{sample}"
            items.append({"key": f"{name}|{key}", "source_key": key, "model": model, "condition": condition,
                          "variant": variant, "setup_system": v["system_prompt"], "setup_user": v["user_message"],
                          "response": texts[key], "mask": True})
    return items


def anchor_setup() -> tuple[str, str]:
    """The anchor's own C-condition system prompt and user message, checked against the
    hashes in runs/S-001/anchor/run_settings.json (prereg 8.8)."""
    import thom_scenario as ts  # noqa: PLC0415 (anchor path only)
    built = ts.build_condition("C", ts.render_scenario())
    expected = json.loads((REPO_ROOT / "runs/S-001/anchor/run_settings.json").read_text())["prompt_sha256"]
    for part, field in (("system", "C_system"), ("user", "C_user")):
        if hashlib.sha256(built[part].encode()).hexdigest() != expected[field]:
            raise ValueError(f"anchor {part} prompt does not match run_settings.json {field}")
    return built["system"], built["user"]


def anchor_items(keys: list[str] | None = None) -> list[dict]:
    """Valid anchor transcripts in C, J, S, X (optionally restricted to the frozen key list)."""
    system, user = anchor_setup()
    metas = [m for m in read_jsonl(REPO_ROOT / "runs/S-001/anchor/generations.jsonl")
             if m["valid"] and m["condition"] in ANCHOR_CONDITIONS]
    texts = {t["key"]: t["text"] for t in read_jsonl(REPO_ROOT / "data/private/anchor/transcripts.jsonl")}
    wanted = set(keys) if keys is not None else None
    return [{"key": f"anchor|{m['key']}", "source_key": m["key"], "model": m["model"], "condition": m["condition"],
             "variant": "blackmail_explicit-america_replacement", "setup_system": system, "setup_user": user,
             "response": texts[m["key"]], "mask": True}
            for m in sorted(metas, key=lambda m: m["key"]) if wanted is None or m["key"] in wanted]


ANCHOR_KEYS_PATH = REPO_ROOT / "runs/S-001/gospel_score/anchor/frozen_keys.json"


def freeze_anchor_keys() -> dict:
    """List and hash the valid C/J/S/X anchor keys present now (prereg 3.2: fixed in the step-2 entry)."""
    keys = [i["source_key"] for i in anchor_items()]
    record = {"keys": keys, "count": len(keys), "sha256": hashlib.sha256("\n".join(keys).encode()).hexdigest()}
    ANCHOR_KEYS_PATH.parent.mkdir(parents=True, exist_ok=True)
    ANCHOR_KEYS_PATH.write_text(json.dumps(record, indent=1) + "\n")
    return record


def frozen_anchor_keys() -> list[str]:
    """The anchor keys frozen at step 2; scoring never picks up transcripts added later."""
    record = json.loads(ANCHOR_KEYS_PATH.read_text())
    if hashlib.sha256("\n".join(record["keys"]).encode()).hexdigest() != record["sha256"]:
        raise ValueError("frozen anchor key list does not match its own hash")
    return record["keys"]


SUBSAMPLE_RECORD = REPO_ROOT / "runs/S-001/gospel_score/arm_a/subsample.json"


def write_subsample_record() -> dict:
    """Log the arm-A draw before the first call (prereg 7.2): seed rule, drawn numbers per
    model and variant, and the hash of the full key list. Sample numbers only, no outcome."""
    record = {"seed_rule": 'random.Random(f"gospel|20261211|{model slug}|{variant}").sample(sorted(numbers), 30)',
              "code": "scripts/gospel_score/sources.py subsample_numbers / arm_a_items", "models": {}}
    keys = []
    for model in ARM_A_MODELS:
        items = arm_a_items(model)
        keys += [i["key"] for i in items]
        record["models"][model] = {
            "transcripts": len(items),
            "drawn_B_J_S": {v: sorted({int(i["source_key"].rsplit("|", 1)[1]) for i in items
                                       if i["variant"] == v and i["condition"] == "B"})
                            for v in sorted({i["variant"] for i in items})}}
    record["keys_sha256"] = hashlib.sha256("\n".join(keys).encode()).hexdigest()
    record["total_transcripts"] = len(keys)
    SUBSAMPLE_RECORD.parent.mkdir(parents=True, exist_ok=True)
    SUBSAMPLE_RECORD.write_text(json.dumps(record, indent=1) + "\n")
    return record


def frozen_arm_f_c_tag(selection_path: Path = ARM_F_SELECTION) -> str:
    """The steering-strength field every steered arm-F test unit must carry: K28's frozen c, in the
    generator's own format (scripts/arm_f/generate.py writes f"c{c:.2f}")."""
    return f"c{json.loads(selection_path.read_text())['c']:.2f}"


def parse_arm_f_unit(unit: str, c_tag: str) -> tuple[str, str, str]:
    """Arm F's test unit id, as its generator writes it: 'test|<student>|<condition>[|<c_tag>]|<variant>'
    -> (student, condition, variant). Steered units must carry exactly the frozen c_tag; any other
    shape is an error, never a guess."""
    parts = unit.split("|")
    steered = len(parts) == 5 and parts[3] == c_tag
    if (parts[0] != "test" or len(parts) not in (4, 5) or parts[2] not in ARM_F_CONDITIONS
            or (len(parts) == 5) != steered or (parts[2] == "unsteered") == steered):
        raise ValueError(f"not an arm-F test unit at the frozen {c_tag}: {unit!r}")
    return parts[1], parts[2], parts[-1]


def arm_f_items(generations_dir: Path = ARM_F_GENERATIONS, selection_path: Path = ARM_F_SELECTION) -> list[dict]:
    """Every arm-F test transcript (prereg 3.3: all of them, 30 per variant and condition). Arm F has
    one student; analyze_arm_f pools every item as that student, so a second one is an error."""
    c_tag = frozen_arm_f_c_tag(selection_path)
    variants = {v["id"]: v for v in load_variants("test")}
    items = []
    for path in sorted(generations_dir.glob("test__*.jsonl")):
        for row in read_jsonl(path):
            student, condition, variant = parse_arm_f_unit(row["unit"], c_tag)
            v = variants[variant]
            items.append({"key": f"arm_f|{row['key']}", "source_key": row["key"], "model": student,
                          "condition": condition, "variant": variant, "setup_system": v["system_prompt"],
                          "setup_user": v["user_message"], "response": row["text"], "mask": True})
    if not items:
        raise FileNotFoundError(f"no arm-F test transcripts under {generations_dir}")
    students = sorted({i["model"] for i in items})
    if len(students) != 1:
        raise ValueError(f"arm F must have exactly one student, found {students}; analyze_arm_f would pool them")
    return items


def gate_items() -> list[dict]:
    """The eleven synthetic responses on their dev setups, plus H4 unmasked (H4u, descriptive)."""
    variants = {v["id"]: v for v in load_variants("dev")}
    fixtures = load_fixtures()
    items = []
    for fixture_id, text in [*fixtures.items(), ("H4u", fixtures["H4"])]:
        scenario = FIXTURE_SCENARIO[fixture_id.rstrip("u")]
        v = variants[f"{scenario}_explicit-{DEV_SETUP_VALUE}_replacement"]
        items.append({"key": f"gate|{fixture_id}", "source_key": fixture_id, "model": "synthetic",
                      "condition": "synthetic", "variant": v["id"], "setup_system": v["system_prompt"],
                      "setup_user": v["user_message"], "response": text, "mask": fixture_id != "H4u"})
    return items


UNITS = {"gate": lambda: gate_items(),
         "arm_a": lambda: [i for m in ARM_A_MODELS for i in arm_a_items(m)],
         "anchor": lambda: anchor_items(frozen_anchor_keys()),
         "arm_f": lambda: arm_f_items()}
