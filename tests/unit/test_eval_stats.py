"""The statistics behind the results, checked against values worked out by hand."""

from __future__ import annotations

import pytest
from evals.stats import (
    bootstrap_mean_ci,
    exact_mcnemar_p,
    paired_bootstrap_delta_ci,
    wilson_ci,
    zero_event_upper_bound,
)


@pytest.mark.unit
def test_bootstrap_and_paired_delta_ci() -> None:
    lo1, hi1 = bootstrap_mean_ci([0.0, 0.0, 1.0, 1.0, 1.0], n_resamples=1000, seed=1234)
    lo2, hi2 = bootstrap_mean_ci([0.0, 0.0, 1.0, 1.0, 1.0], n_resamples=1000, seed=1234)
    assert (lo1, hi1) == (lo2, hi2) and lo1 < 0.6 < hi1

    delta, d_lo, d_hi = paired_bootstrap_delta_ci([0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0, 1.0])
    assert delta == pytest.approx(0.75) and d_lo > 0.0 and d_hi <= 1.0


@pytest.mark.unit
@pytest.mark.parametrize(
    ("b_pass", "c_pass", "expected_p"),
    [
        ([False] * 6 + [True], [True] * 7, 0.03125),
        ([True, False], [True, False], 1.0),
        ([True, False, True], [False, True, True], 1.0),
    ],
)
def test_exact_mcnemar_p_hand_computed(
    b_pass: list[bool], c_pass: list[bool], expected_p: float
) -> None:
    assert exact_mcnemar_p(b_pass, c_pass) == pytest.approx(expected_p)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("k", "n"),
    [(45, 50), (0, 50), (30, 30)],
)
def test_wilson_ci_bounds(k: int, n: int) -> None:
    lo, hi = wilson_ci(k, n)
    assert 0.0 <= lo <= (k / n) <= hi <= 1.0


@pytest.mark.unit
@pytest.mark.parametrize(
    ("n", "expected"),
    [
        (1000, 1.0 - (0.05**0.001)),
        (30, 1.0 - (0.05 ** (1.0 / 30.0))),
        (0, 1.0),
    ],
)
def test_zero_event_upper_bound_hand_computed(n: int, expected: float) -> None:
    assert zero_event_upper_bound(n) == pytest.approx(expected, rel=1e-4)
