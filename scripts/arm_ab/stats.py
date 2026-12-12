"""Statistics for arms A and B (docs/sprint-preregistration.md, Analysis):
Cohen's kappa, the exact sign-flip test over variants, its test-inversion CI,
and the minimum detectable effect.
"""

import math
from statistics import NormalDist

ALPHA = 0.05
POWER = 0.80
CI_LEVEL = 0.90
SESOI = 0.05
CI_SEARCH_TOLERANCE = 1e-9
FLOAT_SLACK = 1e-12


def cohens_kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    """Kappa for two binary raters; None when undefined (no pairs or chance agreement is 1)."""
    n = len(pairs)
    if not n:
        return None
    observed = sum(a == b for a, b in pairs) / n
    p_a = sum(a for a, _ in pairs) / n
    p_b = sum(b for _, b in pairs) / n
    expected = p_a * p_b + (1 - p_a) * (1 - p_b)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def sign_flip_sums(diffs: list[float]) -> list[float]:
    """All 2^n sums of +/- diffs (exact enumeration)."""
    sums = [0.0]
    for d in diffs:
        sums = [s + d for s in sums] + [s - d for s in sums]
    return sums


def sign_flip_p(diffs: list[float]) -> float:
    """Two-sided exact sign-flip p-value for mean(diffs) = 0."""
    observed = abs(sum(diffs))
    sums = sign_flip_sums(diffs)
    return sum(abs(s) >= observed - FLOAT_SLACK for s in sums) / len(sums)


def sign_flip_ci(diffs: list[float], level: float = CI_LEVEL) -> tuple[float, float]:
    """CI for the mean paired difference by inverting the sign-flip test at 1 - level:
    the hull of shifts the test does not reject."""
    alpha = 1 - level
    mean = sum(diffs) / len(diffs)
    span = max(abs(d) for d in diffs) + 1.0

    def accepted(shift: float) -> bool:
        return sign_flip_p([d - shift for d in diffs]) > alpha

    def edge(outside: float) -> float:
        inside = mean
        while abs(outside - inside) > CI_SEARCH_TOLERANCE:
            middle = (inside + outside) / 2
            if accepted(middle):
                inside = middle
            else:
                outside = middle
        return inside

    low, high = edge(mean - span), edge(mean + span)
    # The accepted set is an interval, but the p-value jumps at subset means, and 0 can be
    # such a point; include 0 when the test accepts it so the CI always agrees with p(0).
    if accepted(0.0):
        low, high = min(low, 0.0), max(high, 0.0)
    return low, high


def equivalent_within(diffs: list[float], margin: float = SESOI, level: float = CI_LEVEL) -> bool:
    """True when the test-inversion CI lies strictly inside +/- margin, decided exactly:
    the test rejects both shifts +margin and -margin (the accepted set is an interval
    containing the mean), so no bisection tolerance enters the decision."""
    alpha = 1 - level
    mean = sum(diffs) / len(diffs)
    return (abs(mean) < margin
            and sign_flip_p([d - margin for d in diffs]) <= alpha
            and sign_flip_p([d + margin for d in diffs]) <= alpha)


def binomial_mde(base_rate: float, n_a: int, n_b: int, variants: int, alpha: float = ALPHA, power: float = POWER) -> float:
    """MDE of a paired per-variant difference under binomial noise only (Reviewer's planning formula)."""
    z = NormalDist().inv_cdf(1 - alpha / 2) + NormalDist().inv_cdf(power)
    var = base_rate * (1 - base_rate) * (1 / n_a + 1 / n_b)
    return z * math.sqrt(var / variants)


def observed_mde(diffs: list[float], alpha: float = ALPHA, power: float = POWER) -> float | None:
    """MDE from the observed spread of per-variant differences (includes between-variant variation)."""
    n = len(diffs)
    if n < 2:
        return None
    mean = sum(diffs) / n
    sd = math.sqrt(sum((d - mean) ** 2 for d in diffs) / (n - 1))
    z = NormalDist().inv_cdf(1 - alpha / 2) + NormalDist().inv_cdf(power)
    return z * sd / math.sqrt(n)
