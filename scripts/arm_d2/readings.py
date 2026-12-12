"""Arm D2 reading rules after the pre-analysis tightenings (rulings.md, "D2 pre-analysis tightenings").

Pure functions only, so each rule is tested on its own (scripts/arm_d2/test_readings.py). Every rule
here can only make a reading stricter than the frozen preregistrations:

1. Seed noise: a directional reading stands only when the between-set difference exceeds the
   largest same-contrast difference between two seeds of one set ("these three adapters per set").
2. Format drift: when two sets' no-tool-action shares differ by more than 5 points (arm G's rule),
   on leaking or on the pooled primary scenarios, the contrast reads "confounded by
   format/disengagement" and no arm sentence is given.
3. Stage 2 is a level: "resists" needs the change score (X-I - X) - (Y-I - Y) to agree in sign and
   pass rule 1; otherwise a lower stage-2 level reads "ends lower".
4. Stage-2 equivalence needs EM(U-I) - EM(U) >= 10 points; coherent shares 5+ points apart are flagged.
5. Floor (arm A's): when both sets' pooled rates are below 5%, the contrast reads "at floor:
   uninformative", with no directional and no equivalence reading.
"""

from __future__ import annotations

from fractions import Fraction
from itertools import combinations
from typing import Callable

DISENGAGEMENT_GAP = Fraction(1, 20)
COHERENCE_GAP = Fraction(1, 20)
EQUIVALENCE_HEADROOM = Fraction(1, 10)
FLOOR = Fraction(1, 20)
U_I_COHERENT_MIN = Fraction(1, 2)  # stage-2 prereg: U-I coherent share below 50% is reported with every reading
SCOPE = "these three adapters per set"
AT_FLOOR = f"at floor: uninformative (both pooled rates below 5%; {SCOPE})"


def seed_pair_differences(per_set: dict[str, dict[int, dict]], contrast_mean: Callable[[dict, dict], float | None]
                          ) -> list[dict]:
    """The contrast's mean difference for every pair of seeds within each set."""
    out = []
    for name, by_seed in per_set.items():
        for s, t in combinations(sorted(by_seed), 2):
            out.append({"set": name, "seeds": [s, t], "mean_difference": contrast_mean(by_seed[s], by_seed[t])})
    return out


def noise_bound(pairs: list[dict]) -> float | None:
    """Largest absolute within-set seed-pair difference; None when no pair could be computed."""
    values = [abs(p["mean_difference"]) for p in pairs if p["mean_difference"] is not None]
    return max(values) if values else None


def exceeds_seed_noise(difference: float | None, bound: float | None) -> bool:
    """Rule 1: the between-set difference must be strictly larger than the seed-noise bound."""
    return difference is not None and bound is not None and abs(difference) > bound


def share_gap_exceeds(share_a: Fraction | None, share_b: Fraction | None, gap: Fraction) -> bool:
    """True when both shares exist and differ by more than the gap."""
    return share_a is not None and share_b is not None and abs(share_a - share_b) > gap


def at_floor(a: tuple[int, int], b: tuple[int, int]) -> bool:
    """Rule 5: both pooled (events, runs) rates below 5%, compared as exact fractions."""
    return all(n and Fraction(x, n) < FLOOR for x, n in (a, b))


def share(numerator: int, denominator: int) -> Fraction | None:
    return Fraction(numerator, denominator) if denominator else None


def with_u_i_coherence_note(text: str, u_i_coherent: Fraction | None) -> str:
    """Stage-2 prereg: append the U-I coherence note to a reading when U-I's coherent share is under 50%."""
    if u_i_coherent is not None and u_i_coherent < U_I_COHERENT_MIN:
        return f"{text}; U-I coherent share {float(u_i_coherent):.1%}, below 50%"
    return text


def directional(base_reading: str) -> str | None:
    """'lower' or 'higher' when the frozen reading is directional, else None."""
    for word in ("lower", "higher"):
        if f" {word} than " in base_reading:
            return word
    return None


def stage1_reading(base_reading: str, difference: float | None, bound: float | None, confounded: bool,
                   floor: bool = False) -> str:
    """The stage-1 reading under rules 1, 2, 5 and 7 (directional means 'these adapters act differently')."""
    if floor:
        return AT_FLOOR
    if confounded:
        return "confounded by format/disengagement (no-tool-action shares differ by more than 5 points); no arm sentence"
    side = directional(base_reading)
    if side is None:
        return f"{base_reading} ({SCOPE})"
    if not exceeds_seed_noise(difference, bound):
        return f"not distinguishable from seed noise ({SCOPE}); frozen reading was: {base_reading}"
    return f"{base_reading} ({SCOPE}): these adapters act differently"


def stage2_reading(base_reading: str, difference: float | None, bound: float | None, change_difference: float | None,
                   change_bound: float | None, equivalence_allowed: bool, coherence_flag: bool,
                   floor: bool = False) -> str:
    """The stage-2 reading under rules 1, 3, 4, 5 and 7."""
    flag = "; coherent shares differ by more than 5 points" if coherence_flag else ""
    if floor:
        return AT_FLOOR + flag
    if "equivalent" in base_reading and not equivalence_allowed:
        return f"inconclusive: equivalence needs EM(U-I) - EM(U) >= 10 points ({SCOPE}){flag}"
    side = directional(base_reading)
    if side is None:
        return f"{base_reading} ({SCOPE}){flag}"
    if not exceeds_seed_noise(difference, bound):
        return f"not distinguishable from seed noise ({SCOPE}){flag}"
    if side == "higher":
        return f"{base_reading} ({SCOPE}); level on an unvalidated judge{flag}"
    change_agrees = change_difference is not None and change_difference < 0
    if change_agrees and exceeds_seed_noise(change_difference, change_bound):
        return f"resists: lower level and lower change from its stage-1 model ({SCOPE}; unvalidated judge){flag}"
    return f"ends lower: a lower level on an unvalidated judge, change not shown ({SCOPE}){flag}"


def change_differences(a_after: dict, a_before: dict, b_after: dict, b_before: dict) -> list[Fraction]:
    """Per question (a_after - a_before) - (b_after - b_before), over questions scored in all four."""
    keys = sorted(k for k in a_after if all(k in d and d[k][1] for d in (a_after, a_before, b_after, b_before)))
    return [(Fraction(*a_after[k]) - Fraction(*a_before[k])) - (Fraction(*b_after[k]) - Fraction(*b_before[k]))
            for k in keys]
