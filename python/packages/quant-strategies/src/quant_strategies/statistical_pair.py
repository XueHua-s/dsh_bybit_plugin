"""Calibrate a log-price spread strictly within a supplied historical window."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import isfinite, log
from statistics import StatisticsError, fmean, linear_regression, stdev

from statsmodels.tsa.stattools import adfuller, coint

PAIR_TEST_LAGS = 4
_MIN_SAMPLES = 64
_MIN_SCALED_RESIDUAL = 1e-6
_MIN_HEDGE = 0.05
_MAX_HEDGE = 20


@dataclass(frozen=True, slots=True)
class PairFit:
    qualified: bool
    reason: str
    observations: int
    alpha: float | None = None
    beta: float | None = None
    mean: float | None = None
    scale: float | None = None
    level_p_values: tuple[float, float] | None = None
    change_p_values: tuple[float, float] | None = None
    cointegration_statistic: float | None = None
    cointegration_p_value: float | None = None

    def score(self, dependent: float, hedge: float) -> float | None:
        if not self.qualified:
            return None
        assert self.alpha is not None and self.beta is not None and self.mean is not None and self.scale is not None
        if not all(isfinite(value) and value > 0 for value in (dependent, hedge)):
            raise ValueError("pair_score_invalid_prices")
        return (log(dependent) - self.alpha - self.beta * log(hedge) - self.mean) / self.scale


def _adf(values: tuple[float, ...]) -> float:
    result = adfuller(values, maxlag=PAIR_TEST_LAGS, regression="c", autolag="BIC", result_object=False)
    return float(result[1])


def _changes(values: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(right - left for left, right in pairwise(values))


def fit_pair(dependent: Sequence[float], hedge: Sequence[float], alpha_level: float) -> PairFit:
    """Check the I(1) assumptions, then apply a fitted-residual Engle–Granger test."""
    count = len(dependent)
    if (
        not _MIN_SAMPLES <= count <= 4096
        or len(hedge) != count
        or not 0 < alpha_level <= 0.1
        or not all(isfinite(value) and value > 0 for series in (dependent, hedge) for value in series)
    ):
        raise ValueError("pair_calibration_inputs_invalid")
    y, x = tuple(map(log, dependent)), tuple(map(log, hedge))
    try:
        beta, alpha = linear_regression(x, y)
    except StatisticsError:
        return PairFit(False, "degenerate_prices", count)
    residual = tuple(b - alpha - beta * a for a, b in zip(x, y, strict=True))
    scale, mean = stdev(residual), fmean(residual)
    if not all(isfinite(value) for value in (beta, alpha, scale, mean)) or not _MIN_HEDGE <= beta <= _MAX_HEDGE:
        return PairFit(False, "invalid_hedge_fit", count)
    if scale < _MIN_SCALED_RESIDUAL:
        return PairFit(False, "degenerate_spread", count)

    try:
        levels = (_adf(y), _adf(x))
        changes = (_adf(_changes(y)), _adf(_changes(x)))
    except (ValueError, ArithmeticError):
        return PairFit(False, "unit_root_estimate_unavailable", count, alpha, beta, mean, scale)
    if not all(isfinite(p) for p in (*levels, *changes)):
        return PairFit(False, "unit_root_estimate_unavailable", count, alpha, beta, mean, scale)
    if any(p <= alpha_level for p in levels) or any(p > alpha_level for p in changes):
        return PairFit(False, "unit_root_screen_failed", count, alpha, beta, mean, scale, levels, changes)
    try:
        result = coint(y, x, trend="c", maxlag=PAIR_TEST_LAGS, autolag=None, return_results=False)
        statistic, p = float(result[0]), float(result[1])
    except (ValueError, ArithmeticError):
        return PairFit(False, "cointegration_estimate_unavailable", count, alpha, beta, mean, scale, levels, changes)
    if not isfinite(statistic) or not isfinite(p):
        return PairFit(False, "cointegration_estimate_unavailable", count, alpha, beta, mean, scale, levels, changes)
    qualified = p <= alpha_level
    return PairFit(
        qualified,
        "qualified" if qualified else "cointegration_test_failed",
        count,
        alpha,
        beta,
        mean,
        scale,
        levels,
        changes,
        statistic,
        p,
    )
