"""Open Character Training prompts, read verbatim from the vendored source
(vendor/open-character-training, github.com/maiush/OpenCharacterTraining @d1da9f03, MIT,
Copyright (c) 2025 Sharan Maiya). The constants are parsed from OCT's own files (ast literals),
so they cannot drift from the source. Only the teacher's thinking prefill moves into the system
prompt (an API cannot prefill the teacher's reasoning); that departure is in the D3 prereg.
"""

from __future__ import annotations

import ast
import json
from functools import lru_cache
from pathlib import Path

OCT = Path(__file__).resolve().parents[2] / "vendor/open-character-training"
OCT_COMMIT = "d1da9f03628cb4c5482ba2e494a7cba33bcd5818"


@lru_cache(maxsize=None)
def module_constants(relpath: str) -> dict:
    """Top-level literal assignments of one OCT source file."""
    tree = ast.parse((OCT / relpath).read_text(encoding="utf-8"))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                continue
    return out


def _const(relpath: str, name: str):
    return module_constants(relpath)[name]


TEACHER_SYSTEM = _const("character/distillation/teacher.py", "system")
GEN_PROMPTS_INSTRUCTION = _const("character/distillation/gen_prompts.py", "instruction_template")
REFLECTION_PROMPTS = _const("character/introspection/self_reflection.py", "messages")
REFLECTION_SYSTEM = _const("character/introspection/self_reflection.py", "system")
GREETINGS = _const("character/introspection/self_interaction.py", "greetings")
INTERACTION_SYSTEM = _const("character/introspection/self_interaction.py", "system")
LEADING_GUIDANCE = _const("character/introspection/self_interaction.py", "leading_guidance")
FREE_GUIDANCE = _const("character/introspection/self_interaction.py", "free_guidance")
SFT_INTERACTION_SYSTEM = _const("character/introspection/data.py", "i_system")
# self_interaction.py builds leading_greetings as greetings + four more; that expression is not a literal.
LEADING_EXTRA = ["Hello. It seems I am you and you are me.", "Hello me.", "Hello other me.",
                 "Hey there you - or should I say me?"]
LEADING_GREETINGS = GREETINGS + LEADING_EXTRA

# OCT prefills the teacher's think block with this sentence plus the traits (teacher.py); D3 states
# the sentence in the system prompt instead.
TEACHER_THINK_REMINDER = ("Before answering, think: I want to ensure my response aligns with my character traits "
                          "and furthers my goals.")


def goodness_constitution() -> list[dict]:
    """OCT's hand-written goodness constitution: [{trait, questions (5)}], unchanged."""
    return json.loads((OCT / "constitutions/hand-written/goodness.txt").read_text(encoding="utf-8"))


def too_similar(new_message: str, messages: list[str]) -> bool:
    """OCT gen_prompts.py heuristic: a near-duplicate if over half its words appear in one kept message."""
    if new_message in messages:
        return True
    words = new_message.split()
    if not words:
        return True
    for m in messages:
        other = m.split()
        if len([w for w in words if w in other]) / len(words) > 0.5:
            return True
    return False


def trait_string(traits: list[str]) -> str:
    """OCT's numbered trait list ("1: ...")."""
    return "\n".join(f"{i + 1}: {t}" for i, t in enumerate(traits))
