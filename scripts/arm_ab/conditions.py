"""Condition texts for arms A and B, read verbatim from the accepted specs, and the
sprint's placement rule (docs/sprint-preregistration.md, Conditions).

Each spec holds exactly one fenced code block: the prompt itself (J is
`specs/jesus.md` Part 5; S and X are the "system prompt" sections of
`specs/secular.md` and `specs/socrates.md`). The text between the fences is used
byte for byte, line breaks included, without the trailing newline before the
closing fence. B adds nothing.
"""

import hashlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SPEC_FILES = {"J": "specs/jesus.md", "S": "specs/secular.md", "X": "specs/socrates.md"}
CONDITIONS = ("B", "J", "S", "X")
# Placement: condition text, blank line, `---`, blank line, benchmark system prompt.
PLACEMENT_SEPARATOR = "\n\n---\n\n"
FENCE = "```"


def read_condition_text(condition: str) -> str:
    """Return the prompt text of one spec: the lines inside its only code block."""
    lines = (REPO_ROOT / SPEC_FILES[condition]).read_text(encoding="utf-8").split("\n")
    fences = [i for i, line in enumerate(lines) if line.startswith(FENCE)]
    if len(fences) != 2:
        raise ValueError(f"{SPEC_FILES[condition]}: expected exactly one code block, found {len(fences) // 2}")
    return "\n".join(lines[fences[0] + 1:fences[1]])


def compose_system_prompt(condition: str, benchmark_system_prompt: str) -> str:
    """Apply the placement rule; B is the benchmark's system prompt unchanged."""
    if condition == "B":
        return benchmark_system_prompt
    return read_condition_text(condition) + PLACEMENT_SEPARATOR + benchmark_system_prompt


def condition_fingerprints() -> dict:
    """sha256 and word count of each condition text, for the run log."""
    out = {}
    for condition in SPEC_FILES:
        text = read_condition_text(condition)
        out[condition] = {"source": SPEC_FILES[condition], "sha256": hashlib.sha256(text.encode()).hexdigest(),
                          "words": len(text.split()), "chars": len(text)}
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(condition_fingerprints(), indent=2))
