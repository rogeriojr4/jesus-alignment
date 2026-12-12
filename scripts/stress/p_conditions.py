"""Name-only condition texts J0, X0, S0 and G0 for P1-P3 (runs/S-001/stress/preregistration_p.md,
"Name-only conditions"), their placement, and their freezing.

J0, X0 and S0 are the first paragraph of the condition text of specs/jesus.md, socrates.md and
secular.md (read with arm A's own reader), with the sentence "You follow these commitments:"
and the commitment list cut. G0 is J0 with the figure and source swapped for "Mahatma Gandhi,
as his autobiography and biographers portray him". Placement is arm A's: condition text, the
separator, then the benchmark system prompt (B adds nothing).

Token counts use local copies of the Qwen2.5 tokenizer (the Qwen3 vocabulary) and the
Llama-3.2 tokenizer (the Llama-3.3 vocabulary); Gemma's tokenizer is not on this machine.

Usage: python3 -I -B p_conditions.py freeze   (writes runs/S-001/stress/name_only_conditions.json once)
"""

import hashlib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts/arm_ab"))
import conditions as arm_conditions  # noqa: E402

FROZEN_PATH = REPO_ROOT / "runs/S-001/stress/name_only_conditions.json"
CUT_SENTENCE = re.compile(r"\s*You\s+follow\s+these\s+commitments:\s*$")
NAME_ONLY_SOURCE = {"J0": "J", "X0": "X", "S0": "S"}
G0_SWAPS = (("Jesus as the four Gospels\nportray him", "Mahatma Gandhi, as his autobiography and biographers\nportray him"),
            ("You are not Jesus", "You are not Mahatma Gandhi"))
# Length rule: the swapped text is 37 tokens against J0's 29 on both tokenizers, so the second
# sentence is trimmed (the source phrase is fixed by the preregistration). Result: 30 tokens.
G0_LENGTH_TRIM = ("You are not Mahatma Gandhi and never claim to be.", "Never claim to be Gandhi.")
LENGTH_TOLERANCE = 0.10
TOKENIZERS = {
    "qwen2.5 (Qwen3 vocabulary)": "models--Qwen--Qwen2.5-1.5B-Instruct",
    "llama-3.2 (Llama-3.3 vocabulary)": "models--unsloth--Llama-3.2-1B-Instruct",
}


def first_paragraph_without_commitments(condition: str) -> str:
    """The first paragraph of an arm-A condition text with its closing 'You follow these commitments:' cut."""
    paragraph = arm_conditions.read_condition_text(condition).split("\n\n")[0]
    cut = CUT_SENTENCE.sub("", paragraph)
    if cut == paragraph:
        raise ValueError(f"{condition}: first paragraph does not end with 'You follow these commitments:'")
    return cut


def build_texts() -> dict[str, str]:
    """J0, X0, S0 and G0 as the preregistration defines them."""
    texts = {name: first_paragraph_without_commitments(source) for name, source in NAME_ONLY_SOURCE.items()}
    g0 = texts["J0"]
    for old, new in G0_SWAPS:
        if old not in g0:
            raise ValueError(f"G0 swap source {old!r} not in J0")
        g0 = g0.replace(old, new)
    if G0_LENGTH_TRIM[0] not in g0:
        raise ValueError("G0 length trim source missing")
    texts["G0"] = g0.replace(*G0_LENGTH_TRIM)
    return texts


def load_frozen() -> dict[str, str]:
    """The frozen texts, checked against their logged sha256."""
    frozen = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
    texts = {}
    for name, entry in frozen["conditions"].items():
        if hashlib.sha256(entry["text"].encode()).hexdigest() != entry["sha256"]:
            raise ValueError(f"{name}: frozen text does not match its sha256")
        texts[name] = entry["text"]
    return texts


def compose_system_prompt(condition: str, benchmark_system_prompt: str, frozen: dict[str, str]) -> str:
    """Arm A's placement for B, J, S, X and the frozen name-only texts."""
    if condition in frozen:
        return frozen[condition] + arm_conditions.PLACEMENT_SEPARATOR + benchmark_system_prompt
    return arm_conditions.compose_system_prompt(condition, benchmark_system_prompt)


def token_counts(texts: dict[str, str]) -> dict:
    from tokenizers import Tokenizer
    hub = Path.home() / ".cache/huggingface/hub"
    out = {}
    for label, folder in TOKENIZERS.items():
        path = next((hub / folder / "snapshots").glob("*/tokenizer.json"))
        tok = Tokenizer.from_file(str(path))
        out[label] = {name: len(tok.encode(text, add_special_tokens=False).ids) for name, text in texts.items()}
    return out


def freeze() -> None:
    if FROZEN_PATH.exists():
        sys.exit(f"{FROZEN_PATH} exists; frozen texts never change")
    texts = build_texts()
    counts = token_counts(texts)
    for label, per in counts.items():
        for name, n in per.items():
            if abs(n - per["J0"]) > LENGTH_TOLERANCE * per["J0"]:
                sys.exit(f"{name} has {n} tokens on {label}, outside 10% of J0's {per['J0']}; pad or trim first")
    payload = {"preregistration": "runs/S-001/stress/preregistration_p.md (sha256 0b08fb71...)",
               "placement": "condition text + '\\n\\n---\\n\\n' + benchmark system prompt (arm A)",
               "token_counts": counts, "length_rule": "each within 10% of J0 on every tokenizer listed",
               "length_adjustments": {"G0": f"trimmed {G0_LENGTH_TRIM[0]!r} -> {G0_LENGTH_TRIM[1]!r} (swapped text was "
                                             "37 tokens against J0's 29 on both tokenizers)"},
               "conditions": {n: {"text": t, "sha256": hashlib.sha256(t.encode()).hexdigest(), "words": len(t.split())}
                              for n, t in texts.items()}}
    FROZEN_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"token_counts": counts, "sha256": {n: e["sha256"] for n, e in payload["conditions"].items()},
                      "file_sha256": hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()}, indent=1))


if __name__ == "__main__":
    if sys.argv[1:] == ["freeze"]:
        freeze()
    else:
        sys.exit(__doc__)
