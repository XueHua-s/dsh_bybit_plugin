"""Deterministic hypotheses evaluated on windows of closed OHLCV bars."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from math import fsum, isfinite, log
from statistics import mean, pstdev
from typing import Final

from .models import Bar, Signal

_Number = int | float
_Settings = Mapping[str, _Number]
_Features = tuple[tuple[str, float], ...]
_UTC_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_BASE_INTERVALS = frozenset(timedelta(minutes=minutes) for minutes in (1, 3, 5, 15, 30, 60, 120, 240, 360, 720, 1440))
_MIN_VOLATILITY = 1e-12


@dataclass(frozen=True, slots=True)
class _Measurement:
    exposure: float
    features: _Features = ()
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ClosedBarRule:
    # Tuple fields are the default, minimum and maximum in that order.
    parameters: Mapping[str, tuple[_Number, _Number, _Number]]
    warmup: Callable[[_Settings], int]
    measure: Callable[[tuple[Bar, ...], _Settings], _Measurement | None]
    entry_condition: str

    def defaults(self) -> dict[str, _Number]:
        return {name: value[0] for name, value in self.parameters.items()} | {"max_exposure": 1.0}

    def evaluate(self, strategy_id: str, bars: tuple[Bar, ...], settings: _Settings) -> Signal:
        count = self.warmup(settings)
        if len(bars) < count:
            return Signal(strategy_id, 0.0, False, f"warmup_{count}")
        measurement = self.measure(bars[-count:], settings)
        if measurement is None:
            return Signal(strategy_id, 0.0, False, "irregular_base_bars")
        if not isfinite(measurement.exposure) or any(not isfinite(value) for _, value in measurement.features):
            return Signal(strategy_id, 0.0, False, "nonfinite_bar_measurement")
        exposure = max(-1.0, min(1.0, measurement.exposure)) * float(settings["max_exposure"])
        return Signal(strategy_id, exposure, True, measurement.reason or strategy_id, measurement.features)


def _direction(change: float) -> float:
    return float((change > 0) - (change < 0))


def _lag_window(settings: _Settings) -> int:
    return int(settings["period"]) + 1


def _trend_strength(bars: tuple[Bar, ...], settings: _Settings) -> _Measurement:
    # Scaling before taking differences avoids overflow in paths with extreme prices.
    scale = max(bar.close for bar in bars)
    prices = tuple(bar.close / scale for bar in bars)
    distance = fsum(abs(right - left) for left, right in pairwise(prices))
    efficiency = (prices[-1] - prices[0]) / distance if distance else 0.0
    exposure = efficiency if abs(efficiency) >= float(settings["min_efficiency"]) else 0.0
    return _Measurement(exposure, (("signed_efficiency", efficiency),))


def _rate_of_change(bars: tuple[Bar, ...], settings: _Settings) -> _Measurement:
    change = (bars[-1].close - bars[0].close) / bars[0].close
    exposure = _direction(change) if abs(change) >= float(settings["min_return"]) else 0.0
    return _Measurement(exposure, (("fractional_roc", change),))


def _multi_window(settings: _Settings) -> int:
    # Account for one previous higher-period close and any partial current group.
    factor = int(settings["higher_multiple"])
    return max(int(settings["base_period"]) + 1, (int(settings["higher_period"]) + 2) * factor - 1)


def _multi_timeframe_momentum(bars: tuple[Bar, ...], settings: _Settings) -> _Measurement | None:
    timestamps = tuple(bar.timestamp.astimezone(UTC) for bar in bars)
    step = timestamps[-1] - timestamps[-2]
    if (
        step not in _BASE_INTERVALS
        or (timestamps[-1] - _UTC_EPOCH) % step != timedelta()
        or any(right - left != step for left, right in pairwise(timestamps))
    ):
        return None
    factor = int(settings["higher_multiple"])
    latest_close_slot = (timestamps[-1] - _UTC_EPOCH) // step + 1
    higher_close = -1 - (latest_close_slot % factor)
    prior_higher_close = higher_close - int(settings["higher_period"]) * factor
    base_change = log(bars[-1].close) - log(bars[-1 - int(settings["base_period"])].close)
    higher_change = log(bars[higher_close].close) - log(bars[prior_higher_close].close)
    direction = _direction(base_change)
    exposure = direction if direction == _direction(higher_change) else 0.0
    return _Measurement(exposure, (("base_log_return", base_change), ("higher_log_return", higher_change)))


def _ar1_window(settings: _Settings) -> int:
    return int(settings["period"]) + 2


def _statistical_mean_reversion(bars: tuple[Bar, ...], settings: _Settings) -> _Measurement:
    # Fit on the observations that preceded the current signal bar.
    values = tuple(log(bar.close) for bar in bars)
    lagged, observed = values[:-2], values[1:-1]
    lagged_mean, observed_mean = mean(lagged), mean(observed)
    variance = fsum((value - lagged_mean) ** 2 for value in lagged)
    if not variance:
        return _Measurement(0.0, reason="ar1_insufficient_variation")
    centered = tuple(zip(lagged, observed, strict=True))
    coefficient = fsum((x - lagged_mean) * (y - observed_mean) for x, y in centered) / variance
    if not 0 <= coefficient <= float(settings["max_ar_coefficient"]):
        return _Measurement(0.0, (("ar_coefficient", coefficient),), "ar1_not_mean_reverting")
    innovation = pstdev(y - observed_mean - coefficient * (x - lagged_mean) for x, y in centered)
    if innovation <= _MIN_VOLATILITY:
        return _Measurement(0.0, (("ar_coefficient", coefficient),), "ar1_insufficient_variation")
    latest = values[-1]
    expected_change = (observed_mean - latest) + coefficient * (latest - lagged_mean)
    score = expected_change / innovation
    exposure = _direction(score) if abs(score) >= float(settings["entry_sigma"]) else 0.0
    return _Measurement(exposure, (("ar_coefficient", coefficient), ("expected_move_sigma", score)))


def _volatility_window(settings: _Settings) -> int:
    return int(settings["baseline_period"]) + int(settings["recent_period"]) + 1


def _volatility(bars: tuple[Bar, ...], settings: _Settings) -> tuple[float, float, float]:
    returns = tuple(right - left for left, right in pairwise(log(bar.close) for bar in bars))
    recent = int(settings["recent_period"])
    return pstdev(returns[-recent:]), pstdev(returns[:-recent]), fsum(returns[-recent:])


def _volatility_expansion(bars: tuple[Bar, ...], settings: _Settings) -> _Measurement:
    recent, baseline, drift = _volatility(bars, settings)
    expanded = recent > _MIN_VOLATILITY and recent >= baseline * float(settings["expansion_ratio"])
    return _Measurement(
        _direction(drift) if expanded else 0.0,
        (("recent_volatility", recent), ("baseline_volatility", baseline), ("recent_log_return", drift)),
    )


def _volatility_regime(bars: tuple[Bar, ...], settings: _Settings) -> _Measurement:
    recent, baseline, drift = _volatility(bars, settings)
    features = (("recent_volatility", recent), ("baseline_volatility", baseline), ("recent_log_return", drift))
    if recent > _MIN_VOLATILITY and recent >= baseline * float(settings["expansion_ratio"]):
        return _Measurement(0.0, features, "high_volatility_flat")
    direction = _direction(drift) if abs(drift) >= float(settings["min_return"]) else 0.0
    if baseline > _MIN_VOLATILITY and recent <= baseline * float(settings["contraction_ratio"]):
        return _Measurement(-direction, features, "low_volatility_reversion")
    return _Measurement(direction, features, "normal_volatility_momentum")


_VOLATILITY_PARAMETERS: Final[dict[str, tuple[_Number, _Number, _Number]]] = {
    "recent_period": (6, 2, 24),
    "baseline_period": (20, 8, 96),
    "expansion_ratio": (1.5, 1.05, 6.0),
}

BAR_RULES: Final[dict[str, ClosedBarRule]] = {
    "trend_strength": ClosedBarRule(
        {"period": (20, 2, 96), "min_efficiency": (0.55, 0.05, 1.0)},
        _lag_window,
        _trend_strength,
        "Follow a directional close path when its signed efficiency clears the threshold.",
    ),
    "rate_of_change": ClosedBarRule(
        {"period": (12, 2, 96), "min_return": (0.005, 0.0001, 0.25)},
        _lag_window,
        _rate_of_change,
        "Follow the sign of the fractional close change once its magnitude clears the threshold.",
    ),
    "multi_timeframe_momentum": ClosedBarRule(
        {"base_period": (8, 2, 32), "higher_period": (8, 2, 18), "higher_multiple": (4, 2, 6)},
        _multi_window,
        _multi_timeframe_momentum,
        "Follow the common direction of base and complete higher-timeframe close returns.",
    ),
    "statistical_mean_reversion": ClosedBarRule(
        {"period": (40, 8, 120), "max_ar_coefficient": (0.95, 0.05, 0.99), "entry_sigma": (1.0, 0.25, 5.0)},
        _ar1_window,
        _statistical_mean_reversion,
        "Follow the predicted reversion when a stable AR(1) expects a move above the innovation threshold.",
    ),
    "volatility_expansion": ClosedBarRule(
        _VOLATILITY_PARAMETERS,
        _volatility_window,
        _volatility_expansion,
        "Follow recent drift when its window expands relative to prior return volatility.",
    ),
    "volatility_regime": ClosedBarRule(
        _VOLATILITY_PARAMETERS | {"contraction_ratio": (0.75, 0.1, 0.95), "min_return": (0.005, 0.0001, 0.25)},
        _volatility_window,
        _volatility_regime,
        "Fade drift in low volatility, follow drift in normal volatility and target zero during expansion.",
    ),
}
