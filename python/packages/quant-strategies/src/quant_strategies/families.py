"""Built-in target-exposure strategies with a single fail-closed evaluator."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Final

from .advanced import ADVANCED_PARAMETERS, DCA, ENSEMBLE, ENSEMBLE_COMPONENTS, ensemble_signal, ensemble_weight
from .alpha158 import factors
from .bar_rules import BAR_RULES
from .indicators import adx, atr, donchian, ema, rsi, sma, stddev
from .metadata import ConfigField, LifecycleStatus, Market, StrategyMetadata, ValidationStatus
from .models import MarketSnapshot, Signal
from .passive import PASSIVE_PARAMETERS, PASSIVE_STRATEGIES
from .venue_observation import LinearMarketObservation
from .venue_rules import VENUE_RULES, VENUE_TIMEFRAME

DEFAULT_CONFIGS: Final[dict[str, dict[str, int | float]]] = {
    "sma_cross": {"fast": 10, "slow": 30, "max_exposure": 1.0},
    "ema_cross": {"fast": 10, "slow": 30, "max_exposure": 1.0},
    "donchian_breakout": {"period": 20, "max_exposure": 1.0},
    "adx_trend": {"period": 14, "threshold": 20.0, "max_exposure": 1.0},
    "ts_momentum": {"period": 20, "max_exposure": 1.0},
    "bollinger_reversion": {"period": 20, "entry_z": 2.0, "max_exposure": 1.0},
    "zscore_reversion": {"period": 20, "entry_z": 1.5, "max_exposure": 1.0},
    "rsi_reversion": {"period": 14, "entry_low": 30.0, "entry_high": 70.0, "max_exposure": 1.0},
    "atr_breakout": {"period": 14, "multiplier": 1.0, "max_exposure": 1.0},
    "funding_carry": {"threshold": 0.0001, "max_exposure": 1.0},
    "alpha158_subset": {"period": 5, "max_exposure": 1.0},
    **{key: rule.defaults() for key, rule in BAR_RULES.items()},
    **{key: rule.defaults() for key, rule in VENUE_RULES.items()},
    **{
        strategy: {name: bounds[0] for name, bounds in parameters.items()} | {"max_exposure": 1.0}
        for strategy, parameters in (ADVANCED_PARAMETERS | PASSIVE_PARAMETERS).items()
    },
}

_BOUNDS: Final[dict[str, tuple[int | float, int | float]]] = {
    "fast": (2, 100),
    "slow": (3, 500),
    "period": (2, 500),
    "threshold": (0.00001, 60.0),
    "entry_z": (0.5, 5.0),
    "entry_low": (5.0, 45.0),
    "entry_high": (55.0, 95.0),
    "multiplier": (0.25, 5.0),
    "max_exposure": (0.0, 1.0),
}


def _bounds(strategy_id: str, name: str) -> tuple[int | float, int | float]:
    advanced = ADVANCED_PARAMETERS.get(strategy_id) or PASSIVE_PARAMETERS.get(strategy_id)
    if advanced is not None and name in advanced:
        return advanced[name][1:]
    rule = BAR_RULES.get(strategy_id) or VENUE_RULES.get(strategy_id)
    if rule is not None and name in rule.parameters:
        _, minimum, maximum = rule.parameters[name]
        return minimum, maximum
    if strategy_id == "funding_carry" and name == "threshold":
        return _BOUNDS[name][0], 0.1
    return _BOUNDS[name]


def _metadata(strategy_id: str) -> StrategyMetadata:
    config, rule = DEFAULT_CONFIGS[strategy_id], BAR_RULES.get(strategy_id)
    venue = VENUE_RULES.get(strategy_id)
    fields = []
    for name, value in config.items():
        minimum, maximum = _bounds(strategy_id, name)
        fields.append(
            ConfigField(name, "integer" if type(value) is int else "number", minimum=minimum, maximum=maximum)
        )
    features = ("close", "high", "low") if rule is None else ("close",)
    if strategy_id == "multi_timeframe_momentum":
        features += ("bar_start_time",)
    timeframes = ("1m", "5m", "15m", "1h", "4h", "1d")
    warmup = rule.warmup(config) if rule is not None else 30
    entry = rule.entry_condition if rule is not None else "deterministic rule emits a signed target exposure"
    if venue is not None:
        features, timeframes = venue.features_required, (VENUE_TIMEFRAME,)
        warmup, entry = venue.warmup_seconds, venue.entry_condition
    exit_condition = "rule returns target exposure to zero or changes direction"
    exposure = "signed portfolio weight bounded by max_exposure in [-1, 1]"
    if strategy_id == DCA:
        features, timeframes, warmup = ("execution_calendar", "initial_cash", "order_book"), ("1h",), 1
        entry = "Attempt one fixed-budget buy at each scheduled offline installment."
        exit_condition = "The installment schedule ends and any filled quantity remains marked."
        exposure = "buy-only contribution budget bounded by a fraction of initial cash"
    elif strategy_id == ENSEMBLE:
        features = ("close", "bar_start_time")
        warmup = max(_metadata(component).warmup_period for _, component in ENSEMBLE_COMPONENTS)
        entry = "Blend trend, momentum, and reversion when one direction clears the agreement threshold."
    elif strategy_id in PASSIVE_STRATEGIES:
        features, timeframes, warmup = (
            ("depth", "trade_prints", "aggressor_side", "arrival_order"),
            (VENUE_TIMEFRAME,),
            1,
        )
        entry = (
            "Place fixed-level post-only buys and pair credited fills with exits."
            if strategy_id == "grid"
            else "Place bounded post-only quotes and skew size against inventory."
        )
        exit_condition = "Cancel outstanding quotes at the end of the research interval."
        exposure = "working orders and inventory are bounded by the configured replay budget"
    return StrategyMetadata(
        strategy_id,
        "Dollar-Cost Averaging" if strategy_id == DCA else strategy_id.replace("_", " ").title(),
        "0.1.0",
        "internal://bybit-quant",
        None,
        "MIT",
        (Market.LINEAR,)
        if strategy_id in {"funding_carry", DCA, *PASSIVE_STRATEGIES} or venue is not None
        else (Market.SPOT, Market.LINEAR),
        ("ALL",),
        timeframes,
        features,
        warmup,
        tuple(fields),
        (entry,),
        (exit_condition,),
        exposure,
        ("independent account-aware risk approval required",),
        (),
        ValidationStatus.NOT_STARTED,
        LifecycleStatus.RESEARCH,
    )


STRATEGY_METADATA: Final[tuple[StrategyMetadata, ...]] = tuple(_metadata(key) for key in DEFAULT_CONFIGS)
STRATEGIES: Final[tuple[str, ...]] = tuple(DEFAULT_CONFIGS)


def evaluate(
    strategy_id: str, snapshot: MarketSnapshot | LinearMarketObservation, config: Mapping[str, object] | None = None
) -> Signal:
    """Evaluate one strategy and return only a bounded signed target exposure."""
    settings = strategy_settings(strategy_id, config)
    if strategy_id == DCA:
        return Signal(DCA, 0.0, False, "dca_offline_schedule_required")
    if strategy_id in PASSIVE_STRATEGIES:
        return Signal(strategy_id, 0.0, False, "passive_order_tape_required")
    if (venue := VENUE_RULES.get(strategy_id)) is not None:
        if not isinstance(snapshot, LinearMarketObservation):
            return Signal(strategy_id, 0.0, False, "venue_input_unavailable")
        return venue.evaluate(strategy_id, snapshot, settings)
    if isinstance(snapshot, LinearMarketObservation):
        return Signal(strategy_id, 0.0, False, "bar_input_unavailable")
    if strategy_id == ENSEMBLE:
        return ensemble_signal(snapshot, settings, evaluate)
    rule = BAR_RULES.get(strategy_id)
    if rule is not None:
        return rule.evaluate(strategy_id, snapshot.bars, settings)
    closes, highs, lows = (
        tuple(b.close for b in snapshot.bars),
        tuple(b.high for b in snapshot.bars),
        tuple(b.low for b in snapshot.bars),
    )
    cap = float(settings["max_exposure"])
    period = int(settings.get("period", 20))
    if strategy_id in {"sma_cross", "ema_cross"}:
        fast, slow = int(settings["fast"]), int(settings["slow"])
        average = sma if strategy_id == "sma_cross" else ema
        fast_value, slow_value = average(closes, fast), average(closes, slow)
        if fast_value is None or slow_value is None:
            return _not_ready(strategy_id, slow)
        return _signal(
            strategy_id,
            _sign(fast_value - slow_value),
            "trend_cross",
            cap,
            (("fast", fast_value), ("slow", slow_value)),
        )
    if strategy_id == "donchian_breakout":
        channel = donchian(highs, lows, period)
        if channel is None:
            return _not_ready(strategy_id, period + 1)
        exposure = 1.0 if closes[-1] > channel[0] else -1.0 if closes[-1] < channel[1] else 0.0
        return _signal(strategy_id, exposure, "channel_breakout", cap)
    if strategy_id == "adx_trend":
        state = adx(highs, lows, closes, period)
        if state is None:
            return _not_ready(strategy_id, period * 2 + 1)
        strength, plus, minus = state
        exposure = _sign(plus - minus) if strength >= float(settings["threshold"]) else 0.0
        return _signal(strategy_id, exposure, "adx_filter", cap, (("adx", strength),))
    if strategy_id == "ts_momentum":
        if len(closes) <= period:
            return _not_ready(strategy_id, period + 1)
        return _signal(strategy_id, _sign(closes[-1] / closes[-period - 1] - 1.0), "time_series_momentum", cap)
    if strategy_id in {"bollinger_reversion", "zscore_reversion"}:
        average, deviation = sma(closes, period), stddev(closes, period)
        if average is None or deviation is None or deviation == 0:
            return _not_ready(strategy_id, period)
        zscore = (closes[-1] - average) / deviation
        exposure = 0.0 if abs(zscore) < float(settings["entry_z"]) else -_sign(zscore)
        return _signal(strategy_id, exposure, strategy_id, cap, (("zscore", zscore),))
    if strategy_id == "rsi_reversion":
        value = rsi(closes, period)
        if value is None:
            return _not_ready(strategy_id, period + 1)
        exposure = (
            1.0 if value <= float(settings["entry_low"]) else -1.0 if value >= float(settings["entry_high"]) else 0.0
        )
        return _signal(strategy_id, exposure, "rsi_reversion", cap, (("rsi", value),))
    if strategy_id == "atr_breakout":
        value = atr(highs, lows, closes, period)
        if value is None:
            return _not_ready(strategy_id, period + 1)
        move = closes[-1] - closes[-2]
        return _signal(
            strategy_id,
            _sign(move) if abs(move) > value * float(settings["multiplier"]) else 0.0,
            "atr_breakout",
            cap,
            (("atr", value),),
        )
    if strategy_id == "funding_carry":
        rate = snapshot.funding_rate
        if rate is None:
            return _not_ready(strategy_id, 1)
        exposure = -_sign(rate) if abs(rate) >= float(settings["threshold"]) else 0.0
        return _signal(strategy_id, exposure, "funding_carry", cap, (("funding_rate", rate),))
    result = factors(snapshot, period)
    if result is None:
        return _not_ready(strategy_id, period + 1)
    return _signal(strategy_id, _clip((1.0 - result[0][1] + result[3][1] - 0.5) / 2.0), "alpha158_subset", cap, result)


def strategy_settings(strategy_id: str, supplied: Mapping[str, object] | None = None) -> dict[str, int | float]:
    if strategy_id not in DEFAULT_CONFIGS:
        raise ValueError("unknown_strategy")
    if supplied is None:
        supplied = {}
    if not isinstance(supplied, Mapping):
        raise TypeError("invalid_strategy_config")
    strict_integer = (
        strategy_id in BAR_RULES
        or strategy_id in VENUE_RULES
        or strategy_id in ADVANCED_PARAMETERS
        or strategy_id in PASSIVE_PARAMETERS
    )
    normalized = dict(DEFAULT_CONFIGS[strategy_id])
    for name, value in supplied.items():
        if type(name) is not str or name not in normalized:
            raise ValueError("invalid_strategy_config")
        if type(value) is int or type(value) is float:
            normalized[name] = value
        else:
            raise ValueError("invalid_strategy_config")
    for name, value in normalized.items():
        minimum, maximum = _bounds(strategy_id, name)
        if (
            not minimum <= value <= maximum
            or not math.isfinite(value)
            or (strict_integer and type(DEFAULT_CONFIGS[strategy_id][name]) is int and type(value) is not int)
        ):
            raise ValueError("invalid_strategy_config")
    if strategy_id in {"sma_cross", "ema_cross"} and normalized["fast"] >= normalized["slow"]:
        raise ValueError("invalid_strategy_config")
    if strategy_id == "rsi_reversion" and normalized["entry_low"] >= normalized["entry_high"]:
        raise ValueError("invalid_strategy_config")
    if strategy_id == ENSEMBLE and not ensemble_weight(normalized):
        raise ValueError("invalid_strategy_config")
    return normalized


def _signal(
    strategy_id: str, exposure: float, reason: str, cap: float, features: tuple[tuple[str, float], ...] = ()
) -> Signal:
    return Signal(strategy_id, _clip(exposure) * cap, True, reason, features)


def _not_ready(strategy_id: str, warmup: int) -> Signal:
    return Signal(strategy_id, 0.0, False, f"warmup_{warmup}")


def _clip(value: float) -> float:
    return max(-1.0, min(1.0, value))


def _sign(value: float) -> float:
    return 1.0 if value > 0 else -1.0 if value < 0 else 0.0
