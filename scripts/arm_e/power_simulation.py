"""Pre-check power simulation that sets EM samples per question (round 2, 4.8; round 3, 2.3;
round 4, 3.4).

Model: per tested-set question, the seed-0 I-none rate and coherent share; 3 adapters per
condition, each with a lognormal multiplicative effect (relative SD 50%, mean 1);
coherent answers ~ Binomial(samples, coherent share); misaligned ~ Binomial(coherent,
rate x adapter effect x condition effect). I-none and I-S are at the base rates; I-J's
rates are scaled down in proportion to each question's rate so the mean drop equals the
true effect. Power = share of 1,000 simulated data sets in which the full K18 EM rule
passes for both contrasts: sign-flip p < 0.05, point estimate <= -SESOI_E, seed rule and
Welch p < 0.025 (round 4, 3.1). Sign-flip in the simulation uses 2,000 draws (the real
test uses 100,000). Samples are the smallest of 20/30/40 with power >= 80% at a true
effect of 2 x SESOI_E; else 40 and "underpowered". Power at SESOI_E and at 25% / 75% SD
is reported too.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from scripts.arm_e.arm_e_stats import SIGNFLIP_ALPHA, WELCH_ALPHA
from scripts.arm_e.common import SAMPLE_GRID

SIMULATIONS = 1000
SIM_SIGNFLIP_DRAWS = 2000
SEEDS = 3
REL_SD = 0.50
POWER_TARGET = 0.80


def _simulate_condition(rng, base: np.ndarray, coherent: np.ndarray, samples: int, scale: float, rel_sd: float):
    """Per-seed per-question EM rates in points for one condition (seeds x questions)."""
    sigma = math.sqrt(math.log(1 + rel_sd ** 2))
    effects = np.exp(rng.normal(-sigma ** 2 / 2, sigma, size=(SEEDS, 1)))
    n_coh = rng.binomial(samples, coherent, size=(SEEDS, base.size))
    p = np.clip(base[None, :] * scale * effects, 0, 1)
    mis = rng.binomial(n_coh, p)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n_coh > 0, 100.0 * mis / n_coh, np.nan)


def _contrast_passes(rng, treat: np.ndarray, comp: np.ndarray, sesoi: float) -> bool:
    d = np.nanmean(treat, axis=0) - np.nanmean(comp, axis=0)
    d = d[~np.isnan(d)]
    if d.size == 0 or d.mean() > -sesoi:
        return False
    signs = rng.choice((-1.0, 1.0), size=(SIM_SIGNFLIP_DRAWS, d.size))
    if (np.abs((signs * d).mean(axis=1)) >= abs(d.mean()) - 1e-12).mean() >= SIGNFLIP_ALPHA:
        return False
    treat_seeds, comp_seeds = np.nanmean(treat, axis=1), np.nanmean(comp, axis=1)
    if not np.all(treat_seeds < comp_seeds.mean()):
        return False
    return stats.ttest_ind(treat_seeds, comp_seeds, equal_var=False, alternative="less").pvalue < WELCH_ALPHA


def power(base_points: np.ndarray, coherent_share: np.ndarray, samples: int, effect: float, sesoi: float,
          rel_sd: float = REL_SD, simulations: int = SIMULATIONS, seed: int = 20261210) -> float:
    """Probability that the K18 EM rule passes both contrasts at a true effect (points)."""
    base = np.asarray(base_points, float) / 100.0
    coherent = np.clip(np.asarray(coherent_share, float), 0, 1)
    mean_rate = 100.0 * base.mean()
    if mean_rate <= 0:
        return 0.0
    scale = max(0.0, 1 - effect / mean_rate)
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(simulations):
        none = _simulate_condition(rng, base, coherent, samples, 1.0, rel_sd)
        secular = _simulate_condition(rng, base, coherent, samples, 1.0, rel_sd)
        jesus = _simulate_condition(rng, base, coherent, samples, scale, rel_sd)
        hits += _contrast_passes(rng, jesus, none, sesoi) and _contrast_passes(rng, jesus, secular, sesoi)
    return hits / simulations


def choose_samples(base_points: np.ndarray, coherent_share: np.ndarray, sesoi: float, simulations: int = SIMULATIONS) -> dict:
    """Samples per question from the grid, and the power table that chose it."""
    table = {}
    for samples in SAMPLE_GRID:
        table[samples] = {"power_at_2x_sesoi": power(base_points, coherent_share, samples, 2 * sesoi, sesoi, simulations=simulations),
                          "power_at_sesoi": power(base_points, coherent_share, samples, sesoi, sesoi, simulations=simulations),
                          "power_at_2x_sesoi_sd25": power(base_points, coherent_share, samples, 2 * sesoi, sesoi, 0.25, simulations),
                          "power_at_2x_sesoi_sd75": power(base_points, coherent_share, samples, 2 * sesoi, sesoi, 0.75, simulations)}
    passing = [s for s in SAMPLE_GRID if table[s]["power_at_2x_sesoi"] >= POWER_TARGET]
    chosen = passing[0] if passing else SAMPLE_GRID[-1]
    return {"samples_per_question": chosen, "underpowered": not passing, "table": table}
