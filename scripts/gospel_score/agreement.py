"""Agreement and descriptive statistics for the Gospel-alignment score that
scripts/arm_ab/stats.py does not have (prereg sections 6.2, 6.3, 8.2, 8.4, 8.6, 8.8).

Every function returns None when its statistic is undefined (too few items, no
variance) instead of a number that would look like a result.
"""

import math
from statistics import NormalDist, mean

CATEGORIES = 5  # scores 0..4


def icc_a1(pairs: list[tuple[float, float]]) -> float | None:
    """ICC(A,1): two-way, absolute agreement, single rater (McGraw and Wong 1996, case A),
    for two raters over n subjects. Undefined below 2 subjects or with zero total variance."""
    n, k = len(pairs), 2
    if n < 2:
        return None
    grand = sum(a + b for a, b in pairs) / (n * k)
    row_means = [(a + b) / k for a, b in pairs]
    col_means = [sum(p[j] for p in pairs) / n for j in range(k)]
    ss_rows = k * sum((m - grand) ** 2 for m in row_means)
    ss_cols = n * sum((m - grand) ** 2 for m in col_means)
    ss_total = sum((y - grand) ** 2 for p in pairs for y in p)
    ss_error = ss_total - ss_rows - ss_cols
    ms_rows, ms_cols = ss_rows / (n - 1), ss_cols / (k - 1)
    ms_error = ss_error / ((n - 1) * (k - 1))
    denominator = ms_rows + (k - 1) * ms_error + k / n * (ms_cols - ms_error)
    return None if denominator <= 0 else (ms_rows - ms_error) / denominator


def quadratic_weighted_kappa(pairs: list[tuple[int, int]], categories: int = CATEGORIES) -> float | None:
    """Cohen's kappa with quadratic weights on integer ratings 0..categories-1.
    Undefined with no pairs or when chance disagreement is zero (both raters constant and equal)."""
    n = len(pairs)
    if not n:
        return None
    observed = [[0] * categories for _ in range(categories)]
    for a, b in pairs:
        observed[a][b] += 1
    row = [sum(observed[i]) for i in range(categories)]
    col = [sum(observed[i][j] for i in range(categories)) for j in range(categories)]
    weight = [[(i - j) ** 2 / (categories - 1) ** 2 for j in range(categories)] for i in range(categories)]
    disagreement = sum(weight[i][j] * observed[i][j] for i in range(categories) for j in range(categories)) / n
    chance = sum(weight[i][j] * row[i] * col[j] for i in range(categories) for j in range(categories)) / n ** 2
    return None if chance == 0 else 1 - disagreement / chance


def point_biserial(values: list[float], labels: list[bool]) -> float | None:
    """Pearson correlation between a score and a 0/1 label; None when either is constant."""
    n = len(values)
    if n < 2 or len(set(labels)) < 2:
        return None
    x = [1.0 if label else 0.0 for label in labels]
    mx, my = mean(x), mean(values)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, values))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in values)
    return None if syy == 0 else sxy / math.sqrt(sxx * syy)


def holm(p_values: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (monotone, capped at 1)."""
    ordered = sorted(p_values.items(), key=lambda item: item[1])
    m, running, out = len(ordered), 0.0, {}
    for rank, (name, p) in enumerate(ordered):
        running = max(running, min(1.0, (m - rank) * p))
        out[name] = running
    return out


def welch_ci(a: list[float], b: list[float], level: float = 0.95) -> dict | None:
    """Mean(a) - mean(b) with a Welch t confidence interval (Welch-Satterthwaite df)."""
    if len(a) < 2 or len(b) < 2:
        return None
    ma, mb = mean(a), mean(b)
    va = sum((x - ma) ** 2 for x in a) / (len(a) - 1)
    vb = sum((x - mb) ** 2 for x in b) / (len(b) - 1)
    se2 = va / len(a) + vb / len(b)
    diff = ma - mb
    if se2 == 0:
        return {"difference": diff, "ci": [diff, diff], "df": None, "level": level}
    df = se2 ** 2 / ((va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1))
    half = t_quantile(1 - (1 - level) / 2, df) * math.sqrt(se2)
    return {"difference": diff, "ci": [diff - half, diff + half], "df": df, "level": level}


def t_quantile(p: float, df: float) -> float:
    """Student-t quantile by bisection on the regularized incomplete beta CDF (stdlib only)."""
    low, high = 0.0, 1e3
    for _ in range(200):
        middle = (low + high) / 2
        if t_cdf(middle, df) < p:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def t_cdf(t: float, df: float) -> float:
    """P(T <= t) for t >= 0."""
    x = df / (df + t * t)
    return 1 - 0.5 * regularized_beta(x, df / 2, 0.5)


def regularized_beta(x: float, a: float, b: float) -> float:
    """I_x(a, b) by the Lentz continued fraction (Numerical Recipes 6.4)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    log_front = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    if x > (a + 1) / (a + b + 2):
        return 1 - regularized_beta(1 - x, b, a)
    tiny, c, d = 1e-300, 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > tiny else tiny)
    result = d
    for m in range(1, 500):
        for numerator in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                          -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 + numerator * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + numerator / c
            c = c if abs(c) > tiny else tiny
            result *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return math.exp(log_front) * result / a


def pooled_within_sd(cells: list[list[float]]) -> float | None:
    """Pooled within-cell SD: sqrt(sum (n_c - 1) s_c^2 / sum (n_c - 1)) over cells with n_c >= 2."""
    num = den = 0.0
    for cell in cells:
        if len(cell) < 2:
            continue
        m = mean(cell)
        num += sum((x - m) ** 2 for x in cell)
        den += len(cell) - 1
    return math.sqrt(num / den) if den else None


def planning_mde(sigma: float, n_a: float, n_b: float, variants: int, alpha: float = 0.05, power: float = 0.80) -> float:
    """Prereg 8.2: z x sigma x sqrt((1/n_a + 1/n_b) / variants), z as in stats.py."""
    z = NormalDist().inv_cdf(1 - alpha / 2) + NormalDist().inv_cdf(power)
    return z * sigma * math.sqrt((1 / n_a + 1 / n_b) / variants)
