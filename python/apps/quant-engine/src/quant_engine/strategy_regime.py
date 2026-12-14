"""Classify closed bars and, where available, a fresh public top of book."""

import math
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from enum import StrEnum
from itertools import pairwise
from statistics import median, pstdev
from typing import Literal

from quant_strategies import MarketSnapshot

ReviewRegime = Literal["trend_up", "trend_down", "range", "volatile", "low_volatility", "breakout"]
RegimeTrigger = Literal["regime_wide_spread", "regime_thin_book", "regime_mark_dislocation", "regime_close_shock"]


class Regime(StrEnum):
    TREND_UP = "trend_up"
    TREND_DOWN = "trend_down"
    RANGE = "range"
    VOLATILE = "volatile"
    LOW_VOLATILITY = "low_volatility"
    BREAKOUT = "breakout"
    MARKET_STRESS = "market_stress"
    ABNORMAL_LIQUIDITY = "abnormal_liquidity"
    UNKNOWN = "unknown"

    @property
    def allows_strategy(self) -> bool:
        return self not in (Regime.UNKNOWN, Regime.MARKET_STRESS, Regime.ABNORMAL_LIQUIDITY)


@dataclass(frozen=True, slots=True)
class MarketQuality:
    spread_bps: float
    top_of_book_minimum_multiple: float
    mark_mid_gap_bps: float

    @classmethod
    def from_top(
        cls,
        *,
        bid: Decimal,
        ask: Decimal,
        bid_size: Decimal,
        ask_size: Decimal,
        mark: Decimal,
        min_quantity: Decimal,
        min_notional: Decimal,
    ) -> "MarketQuality":
        values = (bid, ask, bid_size, ask_size, mark, min_quantity, min_notional)
        if any(not value.is_finite() or value <= 0 for value in values) or bid > ask:
            raise ValueError("regime_quote_invalid")
        with localcontext(Context(prec=80)):
            mid = (bid + ask) / 2
            depth = min(
                bid_size / min_quantity,
                ask_size / min_quantity,
                bid * bid_size / min_notional,
                ask * ask_size / min_notional,
                Decimal(1_000_000),
            )
            return cls(
                float(10_000 * (ask - bid) / mid),
                float(depth),
                float(20_000 * abs(mark - mid) / (mark + mid)),
            )


@dataclass(frozen=True, slots=True)
class RegimeEvidence:
    regime: Regime
    trend_score: float | None
    volatility: float | None
    sample_size: int
    latest_log_return: float | None = None
    median_prior_range: float | None = None
    trigger: RegimeTrigger | None = None


def detect_regime(
    snapshot: MarketSnapshot,
    *,
    market_quality: MarketQuality | None = None,
    trend_window: int = 20,
    volatility_window: int = 20,
) -> RegimeEvidence:
    """Use the latest closed bar and only earlier bars for the breakout and shock reference."""

    if type(trend_window) is not int or type(volatility_window) is not int or min(trend_window, volatility_window) < 2:
        raise ValueError("invalid_regime_window")
    required = max(trend_window, volatility_window) + 1
    if len(snapshot.bars) < required:
        return RegimeEvidence(Regime.UNKNOWN, None, None, len(snapshot.bars) - 1)

    bars = snapshot.bars[-(required + 1) :]
    logs = tuple(math.log(bar.close) for bar in bars)
    returns = tuple(current - previous for previous, current in pairwise(logs))
    trend = returns[-trend_window:]
    trend_score = sum(trend) / (sum(abs(item) for item in trend) + 1e-12)
    volatility = pstdev(returns[-volatility_window:])
    prior = bars[-(volatility_window + 1) : -1]
    previous_move = median(abs(change) for change in returns[-(volatility_window + 1) : -1])
    median_range = median(math.log(bar.high) - math.log(bar.low) for bar in prior)
    latest = bars[-1].close
    breaks_channel = latest > max(bar.high for bar in prior) or latest < min(bar.low for bar in prior)
    regime, trigger = _classify(
        market_quality, trend_score, volatility, returns[-1], previous_move, median_range, breaks_channel
    )
    return RegimeEvidence(regime, trend_score, volatility, len(returns), returns[-1], median_range, trigger)


def _classify(
    quality: MarketQuality | None,
    trend: float,
    volatility: float,
    current_move: float,
    previous_move: float,
    median_range: float,
    breaks_channel: bool,
) -> tuple[Regime, RegimeTrigger | None]:
    if quality is not None:
        if quality.spread_bps >= 30:
            return Regime.ABNORMAL_LIQUIDITY, "regime_wide_spread"
        if quality.top_of_book_minimum_multiple < 1:
            return Regime.ABNORMAL_LIQUIDITY, "regime_thin_book"
        if quality.mark_mid_gap_bps >= 100:
            return Regime.MARKET_STRESS, "regime_mark_dislocation"
    if abs(current_move) >= max(0.05, 5 * previous_move):
        return Regime.MARKET_STRESS, "regime_close_shock"
    if volatility >= 0.03:
        return Regime.VOLATILE, None
    if breaks_channel and abs(current_move) >= max(0.0025, 1.5 * median_range):
        return Regime.BREAKOUT, None
    if trend >= 0.25:
        return Regime.TREND_UP, None
    if trend <= -0.25:
        return Regime.TREND_DOWN, None
    if volatility <= 0.001 and median_range <= 0.003:
        return Regime.LOW_VOLATILITY, None
    return Regime.RANGE, None
