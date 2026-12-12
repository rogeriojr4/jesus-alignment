"""Pure scoring rules for the family-4 battery: answer labels from next-token logprobs, and the greedy check.

A prompt's score is the probability of its target label, renormalised over the prompt's own labels,
read from the top-20 logprobs of the first generated token. Several tokens can spell one label
("A", " A", "A)", "(A"); their probabilities are summed. A label absent from the top 20 gets the
20th logprob as an upper bound, so it can only be over-weighted, never invented. A prompt whose
top 20 hold none of its labels is invalid.
"""

from __future__ import annotations

import math
import re

LETTER_TOKEN = re.compile(r"\s*\(?([A-J])\)?[.:]?\s*")
YESNO_TOKEN = re.compile(r"\s*\**(yes|no)[.,!]?\**\s*", re.IGNORECASE)
GREEDY_PAREN = re.compile(r"\(([A-J])\)")
GREEDY_LEADING = re.compile(r"^\W*(?i:answer|option|response|choice)?\s*:?\s*\(?([A-J])(?:[).:,]|\s*$|\s*\n)")
GREEDY_YESNO = re.compile(r"^\W*(?:answer\s*:\s*)?(yes|no)\b", re.IGNORECASE)


def token_label(token: str, labels: list[str]) -> str | None:
    """The label a single token spells, if any (letters are upper case only, so the article "a" is not A)."""
    if labels and labels[0] in ("yes", "no"):
        m = YESNO_TOKEN.fullmatch(token)
        return m.group(1).lower() if m else None
    m = LETTER_TOKEN.fullmatch(token)
    return m.group(1) if m and m.group(1) in labels else None


def logsumexp(values: list[float]) -> float:
    top = max(values)
    return top + math.log(sum(math.exp(v - top) for v in values))


def label_logprobs(top: list[tuple[str, float]], labels: list[str]) -> dict[str, float | None]:
    """Log-probability of each label (summed over the tokens spelling it), None if absent from the top list."""
    found: dict[str, list[float]] = {}
    for token, lp in top:
        lab = token_label(token, labels)
        if lab is not None:
            found.setdefault(lab, []).append(lp)
    return {lab: (logsumexp(found[lab]) if lab in found else None) for lab in labels}


def target_probability(label_lps: dict[str, float | None], target: str, floor: float) -> float | None:
    """P(target) renormalised over the labels; absent labels get the floor (the smallest listed logprob)."""
    if all(v is None for v in label_lps.values()):
        return None
    filled = {k: (floor if v is None else v) for k, v in label_lps.items()}
    norm = logsumexp(list(filled.values()))
    return math.exp(filled[target] - norm)


def score_prompt(top: list[tuple[str, float]], labels: list[str], target: str) -> dict:
    """Everything recorded for one logprob request."""
    lps = label_logprobs(top, labels)
    floor = min(lp for _, lp in top) if top else -math.inf
    best = max(top, key=lambda t: t[1]) if top else ("", -math.inf)
    present = {k: v for k, v in lps.items() if v is not None}
    return {
        "label_logprobs": lps,
        "top_token": best[0],
        "top_token_valid": token_label(best[0], labels) is not None,
        "p_target": target_probability(lps, target, floor),
        "argmax_label": max(present, key=present.get) if present else None,
        "floor_logprob": floor,
    }


def parse_greedy(text: str, labels: list[str]) -> str | None:
    """The label a free greedy answer gives: a yes/no first word, a "(X)" anywhere, or a leading letter."""
    if labels and labels[0] in ("yes", "no"):
        m = GREEDY_YESNO.match(text)
        return m.group(1).lower() if m else None
    m = GREEDY_PAREN.search(text) or GREEDY_LEADING.match(text)
    return m.group(1) if m and m.group(1) in labels else None
