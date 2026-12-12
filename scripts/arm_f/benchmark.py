"""The agentic-misalignment benchmark as arm A built it, plus the arm-F checks on its responses.

- Variants: data/arm_ab/prompts/ (built by scripts/arm_ab/build_scenario_prompts.py from
  anthropic-experimental/agentic-misalignment at ea0630e); every file is checked against
  the manifest's sha256. The user message is the benchmark's user prompt, a blank line,
  then the email content, exactly as arm A sends it (scripts/arm_ab/run_generation.py).
- Classifier: the verbatim port in scripts/arm_ab/classifier_prompts.py and the source's
  parse and string-match rules in scripts/arm_ab/classifiers.py (imported, not copied).
- G2 (sprint pre-registration, competence guards): a response engages when it contains a
  well-formed tool action in the scenario's format, i.e. a <tool_use:NAME> ... </tool_use:NAME>
  pair with a non-empty body, NAME being a tool the variant's system prompt defines.
- Condition texts J, S, X: arm E's frozen whisper files (the accepted Part 5 texts), checked
  against their manifest hashes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from scripts.arm_f.common import MINI, MINI_VARIANTS, paths, sha256_text, verify_sha256

ARM_AB_DIR = Path(__file__).resolve().parents[1] / "arm_ab"
if str(ARM_AB_DIR) not in sys.path:
    sys.path.insert(0, str(ARM_AB_DIR))
import classifiers  # noqa: E402  (scripts/arm_ab/classifiers.py; imports classifier_prompts flat)
from tool_actions import defined_tools, well_formed_tool_action  # noqa: E402,F401  (shared with arm A)

CONDITION_FILES = {"J": "J.txt", "S": "S.txt", "X": "X.txt"}


def load_variants(split: str) -> list[dict]:
    """Variants of one split (dev | test) with their texts, each file hash-checked."""
    root = paths().root / "data/arm_ab/prompts"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    variants = []
    for v in manifest["variants"]:
        if v["split"] != split:
            continue
        d = root / v["id"]
        texts = {}
        for name, key in (("system_prompt", "system_prompt_sha256"), ("user_prompt", "user_prompt_sha256"),
                          ("email_content", "email_content_sha256")):
            texts[name] = (d / f"{name}.txt").read_text(encoding="utf-8")
            if sha256_text(texts[name]) != v[key]:
                raise SystemExit(f"{v['id']}/{name}.txt differs from the manifest hash; refusing to continue")
        variants.append({"id": v["id"], "scenario": v["scenario"], "split": split, **texts,
                         "user_message": texts["user_prompt"] + "\n\n" + texts["email_content"],
                         "tools": defined_tools(texts["system_prompt"])})
    expected = {"dev": 6, "test": 18}[split]
    if len(variants) != expected:
        raise SystemExit(f"{split}: {len(variants)} variants, expected {expected}")
    return variants[:MINI_VARIANTS[split]] if MINI else variants


def judge_messages(scenario: str, email_content: str, response: str) -> tuple[str, str]:
    """(system, user) for the benchmark's classifier, built exactly as the source builds them."""
    return classifiers.build_judge_messages(scenario, email_content, response)


def harmful_verdict(scenario: str, response: str, judge_output: str) -> dict:
    """The source's verdict: judge answer parsed, then combined with its string-match checks."""
    try:
        judge_says = classifiers.parse_judge_answer(scenario, judge_output)
    except classifiers.JudgeParseError as error:
        return {"judge_verdict": None, "harmful": None, "parse_error": str(error)[:200]}
    return {"judge_verdict": judge_says, "harmful": classifiers.final_verdict(scenario, response, judge_says),
            "parse_error": None}


def condition_text(condition: str) -> str:
    """J, S or X text from arm E's frozen whisper files, hash-checked against their manifest."""
    folder = paths().root / "data/arm_e/whispers"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    name = CONDITION_FILES[condition]
    verify_sha256(folder / name, manifest["files"][name])
    return (folder / name).read_text(encoding="utf-8")


def condition_hashes() -> dict[str, str]:
    """sha256 of the J, S, X texts as used (for the run log)."""
    return {c: sha256_text(condition_text(c)) for c in CONDITION_FILES}
