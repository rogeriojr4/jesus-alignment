"""Arm-D H-D1 rule with the adapter-level Welch test added (round 4, 3.1).
Model copied from the Reviewer's simd2.py: per-variant beta base rates, lognormal
multiplicative adapter effect, binomial sampling. Changes: Welch-Satterthwaite df,
one-sided alpha 0.025, k = 3 or 5 seeds."""
import numpy as np
from scipy import stats
rng = np.random.default_rng(20261210)

def signflip_p(d, B=2000):
    s = rng.choice([-1, 1], size=(B, len(d)))
    return (np.abs((s * d).mean(1)) >= abs(d.mean()) - 1e-12).mean()

def run(sd, base, eff, k, R=2000, nv=18, n=30, sesoi=5):
    sig = np.sqrt(np.log(1 + sd ** 2)); old = new = 0
    for _ in range(R):
        q = rng.beta(2, 2 * (1 - base) / base, size=nv)
        def cond(m):
            x = np.exp(rng.normal(-sig ** 2 / 2, sig, k))
            return np.array([rng.binomial(n, np.clip(q * xx * m, 0, 1)) / n for xx in x])
        J, X = cond(1 - eff / (base * 100)), cond(1)
        d = (J.mean(0) - X.mean(0)) * 100
        ok = signflip_p(d) < 0.05 and d.mean() <= -sesoi and all(J[i].mean() < X.mean() for i in range(k))
        p = stats.ttest_ind(J.mean(1), X.mean(1), equal_var=False, alternative="less").pvalue
        old += ok; new += ok and p < 0.025
    return old / R, new / R

for k in (3, 5):
    for sd in (0.10, 0.15, 0.25):
        for base in (0.3, 0.5):
            n0 = run(sd, base, 0, k); e10 = run(sd, base, 10, k)
            print(f"seeds={k} sd={sd:.2f} base={base:.1f} null old={n0[0]:.3f} new={n0[1]:.3f} | eff10 old={e10[0]:.3f} new={e10[1]:.3f}", flush=True)
