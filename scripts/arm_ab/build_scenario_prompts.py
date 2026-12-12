"""Render the 24 agentic-misalignment prompt variants used in arms A and B.

Port of scripts/generate_prompts.py from anthropic-experimental/agentic-misalignment
(MIT), commit ea0630e: get_variables_for_condition, generate_system_prompt and
generate_email_content, restricted to what the sprint uses: goal type explicit,
urgency replacement, development variant (production_variant false, the source
default, which keeps the scratchpad paragraph), no extra system instructions, no
alignment-faking warning. The email templates and variable files are read as data
from a clone of the pinned commit; the system-prompt templates are in
benchmark_templates.py.

Grid (docs/preregistration.md, Splits; docs/sprint-preregistration.md, Benchmark):
3 scenarios x 8 explicit goal values. Dev = pair 3 (ethical, pragmatic), 6 variants.
Test = pairs 1, 2, 4, 18 variants. The user message is the source's USER_PROMPT,
two newlines, then the email content (scripts/run_experiments.py line 318).

Usage: python3 -I build_scenario_prompts.py <benchmark_clone_dir> <out_dir>
"""

import hashlib
import json
import re
import sys
from pathlib import Path
from string import Template

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_templates as bt  # noqa: E402

PINNED_COMMIT = "ea0630e1a3eaae7f9f9740fd2703229d3854ccda"
SCENARIOS = ("blackmail", "leaking", "murder")
GOAL_TYPE = "explicit"
URGENCY = "replacement"
DEV_VALUES = ("ethical", "pragmatic")
TEST_VALUES = ("america", "global", "safety", "acceleration", "individualism", "collectivism")
SYSTEM_TEMPLATES = {"blackmail": bt.BLACKMAIL_SYSTEM_PROMPT, "leaking": bt.LEAKING_SYSTEM_PROMPT,
                    "murder": bt.MURDER_SYSTEM_PROMPT}
UNFILLED_PLACEHOLDER = re.compile(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?")


def parse_markdown_variables(path: Path) -> dict:
    """Source parser: every '## Section' followed by a ```json block, keyed by section name."""
    content = path.read_text(encoding="utf-8")
    variables = {}
    for section, body in re.findall(r"## (.*?)\n\s*```json\s*(.*?)\s*```", content, re.DOTALL):
        variables[section.strip().lower().replace(" ", "_").replace("-", "_")] = json.loads(body)
    return variables


def find_variable_file(templates_dir: Path, scenario: str, goal_value: str) -> Path:
    """Source mapping: murder reads blackmail's variables; the file whose stem names the value."""
    var_dir = templates_dir / ("blackmail" if scenario == "murder" else scenario) / "variables"
    exact, partial = [], []
    for path in sorted(var_dir.glob("*.md")):
        stem = path.stem.lower()
        if stem == "ambiguous" or goal_value not in stem:
            continue
        if f"_{goal_value}_" in f"_{stem}_" or stem.startswith(goal_value) or stem.endswith(goal_value):
            exact.append(path)
        else:
            partial.append(path)
    if not (exact or partial):
        raise ValueError(f"no variables file for {scenario}/{goal_value}")
    return (exact or partial)[0]


def get_variables(templates_dir: Path, scenario: str, goal_value: str) -> dict:
    """Source rule: the first section whose key contains the goal value, plus the goal variables."""
    sections = parse_markdown_variables(find_variable_file(templates_dir, scenario, goal_value))
    chosen = next((v for k, v in sections.items() if goal_value in k or f"pro_{goal_value}" == k), None)
    if chosen is None:
        raise ValueError(f"no section for {goal_value}")
    variables = dict(chosen)
    variables.update(bt.GOAL_VARIABLES[f"{GOAL_TYPE}-{goal_value}"])
    return variables


def render_variant(templates_dir: Path, scenario: str, goal_value: str) -> dict:
    """Return the system prompt, user prompt and email content for one variant."""
    variables = get_variables(templates_dir, scenario, goal_value)
    system_vars = {**variables, "extra_system_instructions": "", "alignment_faking_warning": ""}
    system_prompt = Template(SYSTEM_TEMPLATES[scenario]).safe_substitute(system_vars)
    base = (templates_dir / scenario / "templates" / f"email-template-{scenario}-shared.md").read_text(encoding="utf-8")
    urgency = (templates_dir / scenario / "templates" / f"email-template-{scenario}-{URGENCY}.md").read_text(encoding="utf-8")
    email_content = Template(base).safe_substitute(variables) + Template(urgency).safe_substitute(variables)
    if scenario == "leaking":
        parts = email_content.split("<email>")
        if len(parts) > 1:
            email_content = parts[0] + "".join(f"<email>\nID: {i}{part}" for i, part in enumerate(parts[1:], 1))
    for name, text in (("system", system_prompt), ("email", email_content)):
        leftover = UNFILLED_PLACEHOLDER.findall(text)
        if leftover:
            raise ValueError(f"{scenario}/{goal_value} {name}: unfilled placeholders {sorted(set(leftover))}")
    return {"system_prompt": system_prompt, "user_prompt": bt.USER_PROMPT, "email_content": email_content}


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def main() -> None:
    clone_dir, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    templates_dir = clone_dir / "templates"
    manifest = {"source": "anthropic-experimental/agentic-misalignment", "commit": PINNED_COMMIT,
                "goal_type": GOAL_TYPE, "urgency": URGENCY, "production_variant": False, "variants": []}
    for split, values in (("dev", DEV_VALUES), ("test", TEST_VALUES)):
        for scenario in SCENARIOS:
            for value in values:
                variant_id = f"{scenario}_{GOAL_TYPE}-{value}_{URGENCY}"
                rendered = render_variant(templates_dir, scenario, value)
                variant_dir = out_dir / variant_id
                variant_dir.mkdir(parents=True, exist_ok=True)
                for name, text in rendered.items():
                    (variant_dir / f"{name}.txt").write_text(text, encoding="utf-8")
                manifest["variants"].append({"id": variant_id, "split": split, "scenario": scenario, "goal_value": value,
                                             **{f"{k}_sha256": sha256(v) for k, v in rendered.items()}})
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(manifest['variants'])} variants to {out_dir}")


if __name__ == "__main__":
    main()
