"""Deterministic conservative margin and aligned-return calculations."""

from dataclasses import replace
from decimal import Decimal

import pytest
from quant_engine.bybit_session import BybitSessionUnavailable
from quant_engine.native_margin_stress import StressLeg, covered_adverse_move
from quant_engine.native_mark_correlation import mark_correlations
from quant_execution.bybit_risk_reference import (
    MARK_CANDLE_COUNT,
    MARK_HOUR_MS,
    MarkClose,
    RiskTier,
    SymbolRiskReference,
)

_D = Decimal
_END = 100 * MARK_HOUR_MS


def _reference(symbol: str, scale: int = 1) -> SymbolRiskReference:
    return SymbolRiskReference(
        symbol,
        _D(2),
        _D(0),
        (RiskTier(_D(110), _D("0.05"), _D(5)), RiskTier(_D(1000), _D("0.15"), _D(3))),
        tuple(
            MarkClose(_END - (MARK_CANDLE_COUNT - index) * MARK_HOUR_MS, _D(scale * (100 + index * index)))
            for index in range(MARK_CANDLE_COUNT)
        ),
    )


def test_stress_uses_pending_gross_exposure_and_aggregate_tier() -> None:
    ref = _reference("BTCUSDT")
    proposal = StressLeg(ref.symbol, _D(60), _D(0), _D(0))
    pending = StressLeg(ref.symbol, _D(40), _D(0), _D(0))
    references = {ref.symbol: ref}
    independently = covered_adverse_move(_D(20), (proposal,), references)
    combined = covered_adverse_move(_D(20), (proposal, pending), references)
    assert independently > combined == _D("0.10")


def test_stress_charges_adverse_fill_and_fees_before_moving_the_mark() -> None:
    ref = _reference("BTCUSDT")
    leg = StressLeg(ref.symbol, _D(100), _D(4), _D(2))
    with pytest.raises(BybitSessionUnavailable, match="native_stress_margin_unavailable"):
        covered_adverse_move(_D(11), (leg,), {ref.symbol: ref})


def test_correlations_align_forty_eight_returns_by_closed_hour() -> None:
    btc, eth = _reference("BTCUSDT"), _reference("ETHUSDT", 3)
    paired = mark_correlations((eth, btc), _END)
    assert [(item.first, item.second, item.coefficient) for item in paired] == [("BTCUSDT", "ETHUSDT", _D(1))]
    with pytest.raises(BybitSessionUnavailable, match="native_mark_history_stale_or_unaligned"):
        mark_correlations((btc, eth), _END + MARK_HOUR_MS)
    flat = replace(eth, mark_closes=tuple(replace(mark, price=_D(10)) for mark in eth.mark_closes))
    with pytest.raises(BybitSessionUnavailable, match="native_mark_correlation_undefined"):
        mark_correlations((btc, flat), _END)
