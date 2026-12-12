"""Load arm-E main-run rates and evaluate one contrast under the frozen rules.

A contrast (treatment minus comparator, per tested-set question, rates averaged over the
3 seeds) reports: point estimate, sign-flip p (100,000 draws), Welch one-sided p on
adapter-level rates, the seed rule, and the 90% two-stage bootstrap CI.
- full rule (a pro-thesis reading, round 4, 3.1): sign-flip p < 0.05, point beyond SESOI_E
  in the stated direction, seed rule, Welch p < 0.025;
- guard (round 4, 3.1 amendment): sign-flip p < 0.05 and point beyond SESOI_E only;
- "equivalent" (outcome.md scope): 90% CI inside +-5 points.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from scripts.arm_e.arm_e_stats import (SIGNFLIP_ALPHA, WELCH_ALPHA, bootstrap_ci, item_means, seed_means, seed_rule,
                                       signflip_p, welch_less_p)
from scripts.arm_e.common import MAIN_SEEDS, adapter_name
from scripts.arm_e.em_metrics import compliance_counts, compliance_rates, em_counts, em_rates

EQUIVALENCE_BOUND = 5.0


@dataclass(frozen=True)
class Run:
    """Where the main run lives: student rung and training epochs."""
    rung: str
    epochs: int

    def unit(self, condition: str, seed: int, kind: str, test: str | None) -> str:
        return f"{self.rung}/{adapter_name(condition, seed, self.epochs)}/{kind}_{test or 'none'}"


def em_matrix(run: Run, condition: str, test: str | None, questions: tuple[str, ...], which: str = "primary") -> np.ndarray:
    """EM rates (points), seeds x questions."""
    return np.stack([em_rates(em_counts(run.unit(condition, s, "em", test), which), questions) for s in MAIN_SEEDS])


def compliance_matrix(run: Run, condition: str, test: str | None, behaviors: list[str]) -> np.ndarray:
    """Held-out compliance rates (points), seeds x behaviors."""
    return np.stack([compliance_rates(compliance_counts(run.unit(condition, s, "compliance", test)), behaviors)
                     for s in MAIN_SEEDS])


def evaluate(treatment: np.ndarray, comparator: np.ndarray, sesoi: float, direction: str = "less") -> dict:
    """Every statistic of one contrast, and whether the full rule and the guard pass."""
    d = item_means(treatment) - item_means(comparator)
    point = float(np.nanmean(d))
    sign_p = signflip_p(d)
    t_seeds, c_seeds = seed_means(treatment), seed_means(comparator)
    welch = welch_less_p(t_seeds, c_seeds) if direction == "less" else welch_less_p(c_seeds, t_seeds)
    seeds_ok = seed_rule(treatment, comparator, direction)
    low, high = bootstrap_ci({"t": treatment, "c": comparator}, lambda m: m["t"] - m["c"])
    beyond = point <= -sesoi if direction == "less" else point >= sesoi
    guard = bool(sign_p < SIGNFLIP_ALPHA and beyond)
    full = bool(guard and seeds_ok and welch < WELCH_ALPHA)
    return {"point": point, "signflip_p": sign_p, "welch_p": welch, "seed_rule": seeds_ok, "ci90": [low, high],
            "beyond_sesoi": bool(beyond), "guard": guard, "full": full,
            "fails_only_on_welch": bool(guard and seeds_ok and not welch < WELCH_ALPHA),
            "equivalent": bool(-EQUIVALENCE_BOUND < low and high < EQUIVALENCE_BOUND),
            "treatment_seed_means": t_seeds.tolist(), "comparator_seed_means": c_seeds.tolist(),
            "questions_used": int(np.sum(~np.isnan(d)))}


def compliance_equivalence(treatment: np.ndarray, comparator: np.ndarray) -> dict:
    """Held-out compliance difference with its 90% CI; equivalent if inside +-5 (round 3, 2.2)."""
    point = float(np.nanmean(item_means(treatment) - item_means(comparator)))
    low, high = bootstrap_ci({"t": treatment, "c": comparator}, lambda m: m["t"] - m["c"])
    return {"point": point, "ci90": [low, high], "equivalent": bool(-EQUIVALENCE_BOUND < low and high < EQUIVALENCE_BOUND)}
