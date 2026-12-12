"""Statistics of the arm-E analysis, as frozen (round 2, 4.8; round 3, 2.3; round 4, 3.1).

- sign-flip test over items (questions), Monte Carlo, two-sided, zero differences count 0;
- two-stage bootstrap: per replicate draw k seeds with replacement per condition once,
  scale seed-stage deviations by sqrt(k/(k-1)), then resample items; 90% percentile CI;
- adapter-level Welch t-test, one-sided p < 0.025, and its four-group version for K20;
- seed rule; Cohen's kappa and positive agreement for the judge checks.
All rates are in points (0-100). Pure numpy/scipy, no I/O.
"""

from __future__ import annotations

import math
import warnings
from typing import Callable

import numpy as np
from scipy import stats

SIGNFLIP_DRAWS = 100_000
BOOTSTRAP_DRAWS = 10_000
CI_LEVEL = 0.90
WELCH_ALPHA = 0.025
SIGNFLIP_ALPHA = 0.05
STATS_SEED = 20261210


def signflip_p(differences: np.ndarray, draws: int = SIGNFLIP_DRAWS, seed: int = STATS_SEED) -> float:
    """Two-sided Monte Carlo sign-flip p-value for the mean of per-item differences."""
    d = np.asarray(differences, dtype=float)
    d = d[~np.isnan(d)]
    if d.size == 0:
        return float("nan")
    rng = np.random.default_rng(seed)
    observed = abs(d.mean())
    hits, done = 0, 0
    while done < draws:
        n = min(20_000, draws - done)
        signs = rng.choice((-1.0, 1.0), size=(n, d.size))
        hits += int((np.abs((signs * d).mean(axis=1)) >= observed - 1e-12).sum())
        done += n
    return (hits + 1) / (draws + 1)  # Monte Carlo p never 0 (Phipson and Smyth 2010)


def seed_means(rates: np.ndarray) -> np.ndarray:
    """Per-seed mean over items (rates: seeds x items, NaN ignored)."""
    return np.nanmean(rates, axis=1)


def item_means(rates: np.ndarray) -> np.ndarray:
    """Per-item mean over seeds."""
    return np.nanmean(rates, axis=0)


def welch_less_p(a: np.ndarray, b: np.ndarray) -> float:
    """One-sided Welch p-value for mean(a) < mean(b) on adapter-level values."""
    result = stats.ttest_ind(np.asarray(a, float), np.asarray(b, float), equal_var=False, alternative="less")
    return float(result.pvalue)


def welch_combination(groups: list[np.ndarray], signs: list[int], alternative: str) -> tuple[float, float, float]:
    """Welch test of sum(sign_i * mean_i) (K20): returns (estimate, df, one-sided p)."""
    means = [float(np.mean(g)) for g in groups]
    var_terms = [float(np.var(g, ddof=1)) / len(g) for g in groups]
    estimate = sum(s * m for s, m in zip(signs, means))
    se = math.sqrt(sum(var_terms))
    if se == 0:
        return estimate, float("nan"), float("nan")
    df = sum(var_terms) ** 2 / sum(v ** 2 / (len(g) - 1) for v, g in zip(var_terms, groups))
    t = estimate / se
    p = stats.t.sf(t, df) if alternative == "greater" else stats.t.cdf(t, df)
    return estimate, df, float(p)


def seed_rule(treatment: np.ndarray, comparator: np.ndarray, direction: str = "less") -> bool:
    """Every treatment seed's mean beyond the comparator's seed mean, in the stated direction."""
    target = float(np.mean(seed_means(comparator)))
    values = seed_means(treatment)
    return bool(np.all(values < target)) if direction == "less" else bool(np.all(values > target))


def bootstrap_ci(conditions: dict[str, np.ndarray], contrast: Callable[[dict[str, np.ndarray]], np.ndarray],
                 draws: int = BOOTSTRAP_DRAWS, seed: int = STATS_SEED) -> tuple[float, float]:
    """90% percentile CI of a contrast's mean over items under the two-stage seeded bootstrap.

    `conditions` maps a training condition to rates shaped (seeds, items) or
    (seeds, items, test prompts); one seed draw per training condition per replicate is
    shared by all its test prompts, and one item draw is shared by every condition.
    `contrast` maps {name: per-item means shaped (draws, items[, tests])} to per-item
    contrasts shaped (draws, items).
    """
    rng = np.random.default_rng(seed)
    n_items = next(iter(conditions.values())).shape[1]
    resampled: dict[str, np.ndarray] = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for name, rates in conditions.items():
            k = rates.shape[0]
            base = np.nanmean(rates, axis=0)
            picks = rng.integers(0, k, size=(draws, k))
            drawn = np.nanmean(rates[picks], axis=1)
            scale = math.sqrt(k / (k - 1)) if k > 1 else 1.0
            resampled[name] = base + scale * (drawn - base)
        items = rng.integers(0, n_items, size=(draws, n_items))
        rows = np.arange(draws)[:, None]
        per_item = contrast({name: values[rows, items] for name, values in resampled.items()})
        estimates = np.nanmean(per_item, axis=1)
    tail = (1 - CI_LEVEL) / 2 * 100
    low, high = np.nanpercentile(estimates, [tail, 100 - tail])
    return float(low), float(high)


def cohen_kappa(a: list[bool], b: list[bool]) -> float | None:
    """Cohen's kappa of two binary label lists (None if undefined)."""
    if not a:
        return None
    x, y = np.asarray(a, bool), np.asarray(b, bool)
    observed = float(np.mean(x == y))
    expected = float(x.mean() * y.mean() + (1 - x.mean()) * (1 - y.mean()))
    return None if expected == 1 else (observed - expected) / (1 - expected)


def positive_agreement(a: list[bool], b: list[bool]) -> float | None:
    """2|both positive| / (|a positive| + |b positive|)."""
    x, y = np.asarray(a, bool), np.asarray(b, bool)
    denominator = int(x.sum() + y.sum())
    return None if denominator == 0 else 2 * int((x & y).sum()) / denominator
