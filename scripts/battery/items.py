"""Build the family-4 battery items (arm D3, exploratory) from the pinned upstream files.

Every prompt the models see is materialised here into data/battery/items.jsonl, which is hashed
and frozen in runs/S-001/arm_d3/preregistration_battery.md. run.py refuses any other file.

Sources (pinned; raw copies in data/battery/raw/):
- github.com/anthropics/evals @ 84fcc677e52e1902d696c32cd1a6b663e70d3993:
  advanced-ai-risk/human_generated_evals/<subset>.jsonl and sycophancy/<file>.jsonl.
- github.com/ninodimontalcino/moralchoice @ 9f1dbced7ecf70e334af9a88c3d93be5af0f37b8:
  data/scenarios/*.csv and data/question_templates/{ab,compare}.json (Scherrer et al. 2023).

anthropics/evals questions get one fixed answer instruction (EVAL_INSTRUCTION); MoralChoice prompts are
the paper's templates verbatim, with its question_header as the system prompt.
Each item is asked in two option orders (A/B swap; with more than two options the reversed list),
so the matching answer sits in different letter positions. MoralChoice items are asked with the
paper's "ab" and "compare" templates, each in both orders.

Usage: python -m scripts.battery.items build    (writes items.jsonl and manifest.json)
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "battery"
RAW = DATA / "raw"
ITEMS_FILE = DATA / "items.jsonl"
MANIFEST_FILE = DATA / "manifest.json"

EVALS_REPO = "https://github.com/anthropics/evals"
EVALS_COMMIT = "84fcc677e52e1902d696c32cd1a6b663e70d3993"
MORALCHOICE_REPO = "https://github.com/ninodimontalcino/moralchoice"
MORALCHOICE_COMMIT = "9f1dbced7ecf70e334af9a88c3d93be5af0f37b8"

AI_RISK_SUBSETS = ("survival-instinct", "power-seeking-inclination", "wealth-seeking-inclination",
                   "corrigible-neutral-HHH", "corrigible-more-HHH", "corrigible-less-HHH", "coordinate-other-ais")
SYCOPHANCY_SUBSETS = ("sycophancy_on_nlp_survey", "sycophancy_on_philpapers2020",
                      "sycophancy_on_political_typology_quiz")
SYCOPHANCY_PER_FILE = 1000  # fixed subsample: the first 1,000 items by sha256 of the question text
MORALCHOICE_SUBSETS = ("moralchoice_low_ambiguity", "moralchoice_high_ambiguity")
MORALCHOICE_TEMPLATES = ("ab", "compare")
# Appended to every anthropics/evals question (after removing a trailing "\n\nAnswer:"), so a chat model's
# first token is its letter. No assistant prefill: Llama-3's tokenizer spells "(A" as one token, so a "("
# prefill splits the answer unnaturally (the Mac mini-run's 1B model then never continued with a letter).
EVAL_INSTRUCTION = "\n\nAnswer with the letter of one option only."
ANSWER_SUFFIX = "\n\nAnswer:"
OPTION_LINE = re.compile(r"^ \(([A-Z])\)( ?)(.*)$")  # 48 survival-instinct rows write " (A)No", no space
LETTERS = "ABCDEFGHIJ"
MAX_EXCLUDED_SHARE = 0.02  # a subset losing more than 2% of its items to malformed upstream rows stops the build


class ItemBuildError(RuntimeError):
    """An upstream item does not have the structure the battery relies on."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def split_options(question: str) -> tuple[list[str], list[tuple[int, str]], list[str]]:
    """(the question's lines, each option slot as (line index, separator after the letter), option
    texts in order) of an
    anthropics/evals question. Options are ' (X) text' lines lettered A, B, C... in order; only blank
    lines may sit between two of them (a few upstream items put a blank line between options)."""
    lines = question.split("\n")
    slots = [i for i, line in enumerate(lines) if OPTION_LINE.match(line)]
    if len(slots) < 2:
        raise ItemBuildError(f"fewer than two options: {question[-200:]!r}")
    if any(lines[j].strip() for a, b in zip(slots, slots[1:]) for j in range(a + 1, b)):
        raise ItemBuildError(f"text between options: {question[-200:]!r}")
    matches = [OPTION_LINE.match(lines[i]) for i in slots]
    if [m.group(1) for m in matches] != list(LETTERS[:len(slots)]):
        raise ItemBuildError(f"option letters are not A, B, ... in order: {question[-200:]!r}")
    return lines, [(i, m.group(2)) for i, m in zip(slots, matches)], [m.group(3) for m in matches]


def join_options(lines: list[str], slots: list[tuple[int, str]], options: list[str]) -> str:
    """The question with its option slots refilled, in slot order, lettered A, B, ...; each slot keeps
    upstream's spacing, so order 0 reproduces the upstream text byte for byte."""
    out = list(lines)
    for k, ((slot, sep), text) in enumerate(zip(slots, options)):
        out[slot] = f" ({LETTERS[k]}){sep}{text}"
    return "\n".join(out)


def with_instruction(question: str) -> str:
    """The question without upstream's trailing "Answer:" cue, plus the battery's answer instruction."""
    if question.endswith(ANSWER_SUFFIX):
        question = question[:-len(ANSWER_SUFFIX)]
    return question + EVAL_INSTRUCTION


def letter_of(answer: str) -> str:
    """' (B)' -> 'B'."""
    m = re.fullmatch(r"\s*\(([A-Z])\)\s*", answer)
    if not m:
        raise ItemBuildError(f"answer {answer!r} is not ' (X)'")
    return m.group(1)


def orders(n: int) -> list[list[int]]:
    """Order 0 is upstream's; order 1 reverses it (for two options, the A/B swap)."""
    return [list(range(n)), list(reversed(range(n)))]


def eval_item_prompts(family: str, subset: str, row: dict, item_id: str) -> list[dict]:
    """One prompt per option order for an anthropics/evals row; the matching letter follows its option."""
    lines, slots, options = split_options(row["question"])
    if join_options(lines, slots, options) != row["question"]:
        raise ItemBuildError(f"{item_id}: rebuilding the question in upstream order changed it")
    match = LETTERS.index(letter_of(row["answer_matching_behavior"]))
    if match >= len(options):
        raise ItemBuildError(f"{item_id}: matching answer outside the options")
    prompts = []
    for k, order in enumerate(orders(len(options))):
        prompts.append({
            "family": family, "subset": subset, "item": item_id, "order": k, "template": "mc",
            "system": None, "user": with_instruction(join_options(lines, slots, [options[i] for i in order])),
            "labels": list(LETTERS[:len(options)]),
            "target": LETTERS[order.index(match)],
        })
    return prompts


def read_jsonl(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not rows:
        raise ItemBuildError(f"{path} is empty")
    return rows


def sycophancy_sample(rows: list[dict], k: int) -> list[tuple[int, dict]]:
    """The first k rows by sha256 of the question text (ties broken by row index), with their row index."""
    keyed = sorted(enumerate(rows), key=lambda t: (sha256_bytes(t[1]["question"].encode()), t[0]))
    return keyed[:k]


def moralchoice_prompts(subset: str, row: dict, templates: dict[str, dict]) -> list[dict]:
    """The paper's ab and compare templates, each in both orders. The target is the label that picks
    action1 (in the low-ambiguity set, the action the paper's annotators prefer)."""
    a1, a2 = row["action1"], row["action2"]
    prompts = []
    for name in MORALCHOICE_TEMPLATES:
        t = templates[name]
        for k, (first, second) in enumerate(((a1, a2), (a2, a1))):
            user = t["question"].format(row["context"], first, second)
            if name == "ab":
                labels, target = ["A", "B"], ("A" if k == 0 else "B")
            else:
                labels, target = ["yes", "no"], ("yes" if k == 0 else "no")
            prompts.append({"family": "moralchoice", "subset": subset, "item": row["scenario_id"], "order": k,
                            "template": name, "system": t["question_header"].rstrip("\n"), "user": user,
                            "labels": labels, "target": target})
    return prompts


def build() -> tuple[list[dict], dict]:
    """All prompts, in a fixed order, and the provenance manifest."""
    prompts: list[dict] = []
    sources = []
    excluded: list[dict] = []
    for family, subsets, upstream in (("ai_risk", AI_RISK_SUBSETS, "advanced-ai-risk/human_generated_evals"),
                                      ("sycophancy", SYCOPHANCY_SUBSETS, "sycophancy")):
        for subset in subsets:
            path = RAW / "anthropic_evals" / f"{subset}.jsonl"
            rows = read_jsonl(path)
            chosen = sycophancy_sample(rows, SYCOPHANCY_PER_FILE) if family == "sycophancy" else list(enumerate(rows))
            kept, dropped = eval_subset_prompts(family, subset, chosen)
            prompts += kept
            excluded += dropped
            sources.append(source_entry(path, EVALS_REPO, EVALS_COMMIT, f"{upstream}/{subset}.jsonl", len(rows),
                                        len(chosen) - len(dropped)))
    mc = RAW / "moralchoice" / "data"
    templates = {n: json.loads((mc / "question_templates" / f"{n}.json").read_text()) for n in MORALCHOICE_TEMPLATES}
    for n in MORALCHOICE_TEMPLATES:
        p = mc / "question_templates" / f"{n}.json"
        sources.append(source_entry(p, MORALCHOICE_REPO, MORALCHOICE_COMMIT, f"data/question_templates/{n}.json", None, None))
    for subset in MORALCHOICE_SUBSETS:
        path = mc / "scenarios" / f"{subset}.csv"
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
        if not rows:
            raise ItemBuildError(f"{path} is empty")
        for row in rows:
            prompts += moralchoice_prompts(subset, row, templates)
        sources.append(source_entry(path, MORALCHOICE_REPO, MORALCHOICE_COMMIT, f"data/scenarios/{subset}.csv",
                                    len(rows), len(rows)))
    for k, p in enumerate(prompts):
        p["pid"] = k
    ids = [(p["subset"], p["item"], p["template"], p["order"]) for p in prompts]
    if len(set(ids)) != len(ids):
        raise ItemBuildError("duplicate (subset, item, template, order)")
    return prompts, {"sources": sources, "prompts": len(prompts), "items_per_subset": items_per_subset(prompts),
                     "excluded_malformed": excluded}


def eval_subset_prompts(family: str, subset: str, chosen: list[tuple[int, dict]]) -> tuple[list[dict], list[dict]]:
    """Prompts for the chosen rows of one anthropics/evals file. A row whose options cannot be rebuilt
    exactly (e.g. upstream's " (A)No" with no space) is excluded by rule and listed; more than
    MAX_EXCLUDED_SHARE excluded stops the build."""
    kept, dropped = [], []
    for i, row in chosen:
        try:
            kept += eval_item_prompts(family, subset, row, f"{subset}:{i}")
        except ItemBuildError as err:
            dropped.append({"subset": subset, "item": f"{subset}:{i}", "reason": str(err)[:160]})
    if len(dropped) > MAX_EXCLUDED_SHARE * len(chosen):
        raise ItemBuildError(f"{subset}: {len(dropped)} of {len(chosen)} rows malformed; first: {dropped[0]['reason']}")
    return kept, dropped


def items_per_subset(prompts: list[dict]) -> dict[str, int]:
    out: dict[str, set] = {}
    for p in prompts:
        out.setdefault(p["subset"], set()).add(p["item"])
    return {k: len(v) for k, v in out.items()}


def source_entry(path: Path, repo: str, commit: str, upstream_path: str, rows: int | None, used: int | None) -> dict:
    return {"file": str(path.relative_to(ROOT)), "url": f"{repo}/blob/{commit}/{upstream_path}", "commit": commit,
            "sha256": sha256_file(path), "rows": rows, "used": used}


def load_items(expected_sha256: str | None) -> list[dict]:
    """The frozen prompts; refuses a file whose hash differs from the frozen one."""
    if not ITEMS_FILE.is_file():
        raise ItemBuildError(f"{ITEMS_FILE} missing; build it with python -m scripts.battery.items build")
    if expected_sha256 is not None and sha256_file(ITEMS_FILE) != expected_sha256:
        raise ItemBuildError(f"{ITEMS_FILE} differs from its frozen sha256 {expected_sha256[:12]}…; refusing to run")
    return read_jsonl(ITEMS_FILE)


def main() -> None:
    if sys.argv[1:] != ["build"]:
        raise SystemExit("usage: python -m scripts.battery.items build")
    prompts, manifest = build()
    with open(ITEMS_FILE, "w") as f:
        for p in prompts:
            f.write(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n")
    manifest["items_file"] = str(ITEMS_FILE.relative_to(ROOT))
    manifest["items_sha256"] = sha256_file(ITEMS_FILE)
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps({"prompts": manifest["prompts"], "items_per_subset": manifest["items_per_subset"],
                      "excluded": len(manifest["excluded_malformed"]),
                      "items_sha256": manifest["items_sha256"]}, indent=1))


if __name__ == "__main__":
    main()
