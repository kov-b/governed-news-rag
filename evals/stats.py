"""Pure statistical utilities: paired bootstrap CIs, exact McNemar, Wilson CI, zero-event bound."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from evals.metrics import percentile_linear


def bootstrap_mean_ci(
    values: Sequence[float],
    *,
    n_resamples: int = 10_000,
    seed: int = 1234,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """Non-parametric percentile bootstrap 95% CI for the mean."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    if n == 1:
        v = float(values[0])
        return v, v
    rng = random.Random(seed)  # noqa: S311
    vals = [float(x) for x in values]
    means: list[float] = []
    for _ in range(n_resamples):
        sample_sum = sum(vals[rng.randrange(n)] for _ in range(n))
        means.append(sample_sum / n)
    lo = percentile_linear(means, alpha / 2.0)
    hi = percentile_linear(means, 1.0 - alpha / 2.0)
    return round(lo, 6), round(hi, 6)


def paired_bootstrap_delta_ci(
    baseline: Sequence[float],
    candidate: Sequence[float],
    *,
    n_resamples: int = 10_000,
    seed: int = 1234,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Compute `(mean_delta, ci_low, ci_high)` for paired metric differences."""
    if len(baseline) != len(candidate):
        raise ValueError("baseline and candidate sequences must have equal length")
    if not baseline:
        return 0.0, 0.0, 0.0
    deltas = [float(c) - float(b) for b, c in zip(baseline, candidate, strict=True)]
    mean_delta = round(sum(deltas) / len(deltas), 6)
    lo, hi = bootstrap_mean_ci(deltas, n_resamples=n_resamples, seed=seed, alpha=alpha)
    return mean_delta, lo, hi


def exact_mcnemar_p(
    baseline_pass: Sequence[bool],
    candidate_pass: Sequence[bool],
) -> float:
    """Compute two-sided exact binomial McNemar p-value over discordant query pairs."""
    if len(baseline_pass) != len(candidate_pass):
        raise ValueError("baseline_pass and candidate_pass must have equal length")
    b = 0  # baseline passed, candidate failed
    c = 0  # baseline failed, candidate passed
    for bp, cp in zip(baseline_pass, candidate_pass, strict=True):
        if bp and not cp:
            b += 1
        elif cp and not bp:
            c += 1
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    # Two-sided exact binomial test: 2 * sum_{i=0..k} C(n, i) * 0.5^n, capped at 1.0
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5**n)
    return min(1.0, round(2.0 * tail, 8))


def wilson_ci(successes: int, total: int, *, z: float = 1.959963984540054) -> tuple[float, float]:
    """Compute Wilson score confidence interval for a binomial proportion."""
    if total <= 0:
        return 0.0, 0.0
    if successes < 0 or successes > total:
        raise ValueError(f"successes ({successes}) must be in [0, {total}]")
    p_hat = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p_hat + z2 / (2.0 * total)) / denom
    half = (z * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * total)) / total)) / denom
    return round(max(0.0, center - half), 6), round(min(1.0, center + half), 6)


def zero_event_upper_bound(n: int, *, alpha: float = 0.05) -> float:
    """Exact one-sided 95% upper bound when 0 leaks are observed in n trials: 1 - alpha^(1/n)."""
    if n <= 0:
        return 1.0
    return round(1.0 - math.pow(alpha, 1.0 / float(n)), 6)
