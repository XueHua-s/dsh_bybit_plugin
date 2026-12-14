from dataclasses import replace
from decimal import Decimal

import pytest
from quant_strategies import evaluate
from quant_strategies.venue_observation import (
    BookObservation,
    LinearMarketObservation,
    LiquidationObservation,
    MatchedTrade,
    PerpetualTick,
)
from quant_strategies.venue_rules import VENUE_RULES

_NOW = 100_000
_D = Decimal
_TICK = PerpetualTick(_NOW, _D("101"), _D("100"), _D("0.0002"), _D("202"))
_BASE = PerpetualTick(_NOW - 60_500, _D("100"), None, None, _D("200"))
_BOOK = BookObservation(_NOW, _D("100"), _D("100.1"), (_D(3),) * 5, (_D(1),) * 5)
_LIQ = LiquidationObservation(_D(9), _D(1), 2)
_TRADES = (
    MatchedTrade(_NOW, _D(110), _D(1)),
    MatchedTrade(_NOW - 100, _D(100), _D(6)),
    MatchedTrade(_NOW - 200, _D(100), _D(2)),
)
_SAMPLE = LinearMarketObservation(_NOW, _TICK, _BASE, _BOOK, _LIQ, _TRADES)


@pytest.mark.parametrize(
    ("strategy", "exposure", "feature", "measurement"),
    [
        ("funding_basis", -1, "basis_bps", 100.0),
        ("open_interest_momentum", 1, "open_interest_change", 0.01),
        ("liquidation_imbalance", -1, "forced_flow_imbalance", -0.8),
        ("order_book_imbalance", 1, "book_imbalance", 0.5),
        ("volume_profile", -1, "matched_base_size", 9.0),
    ],
)
def test_venue_rules_use_exact_inputs_and_scale_their_targets(
    strategy: str, exposure: int, feature: str, measurement: float
) -> None:
    signal = evaluate(strategy, _SAMPLE, {"max_exposure": 0.25})
    assert signal.ready and signal.target_exposure == exposure * 0.25
    assert dict(signal.features)[feature] == pytest.approx(measurement)


def test_contradictory_funding_flat_interest_long_or_short_flows_and_wide_book() -> None:
    opposite = replace(_TICK, funding_rate=_D("-0.0002"))
    assert evaluate("funding_basis", replace(_SAMPLE, ticker=opposite)).target_exposure == 0
    flat_oi = replace(_TICK, open_interest=_BASE.open_interest)
    assert evaluate("open_interest_momentum", replace(_SAMPLE, ticker=flat_oi)).target_exposure == 0
    old = replace(_BASE, event_time_ms=_NOW - 70_000)
    assert not evaluate("open_interest_momentum", replace(_SAMPLE, interest_reference=old)).ready
    short = replace(_LIQ, long_size=_D(1), short_size=_D(9))
    assert evaluate("liquidation_imbalance", replace(_SAMPLE, liquidations=short)).target_exposure == 1
    wide = replace(_BOOK, best_ask=_D("120"))
    assert evaluate("order_book_imbalance", replace(_SAMPLE, book=wide)).target_exposure == 0


def test_profile_differentiates_flat_tied_and_missing_samples() -> None:
    profile = dict(evaluate("volume_profile", _SAMPLE).features)
    assert profile["point_of_control_bin"] == 0
    assert profile["latest_bin"] == 7
    assert profile["bin_0_base_size"] == 8
    one_price = replace(_SAMPLE, trades=_TRADES[1:])
    assert evaluate("volume_profile", one_price).target_exposure == 0
    tied = replace(_SAMPLE, trades=(replace(_TRADES[0], size=_D(6)), _TRADES[1]))
    signal = evaluate("volume_profile", tied)
    assert signal.target_exposure == 0 and dict(signal.features)["point_of_control_bin"] == -1
    assert not evaluate("volume_profile", replace(_SAMPLE, trades=())).ready


@pytest.mark.parametrize("strategy", VENUE_RULES)
def test_absent_observation_abstains(strategy: str) -> None:
    signal = evaluate(strategy, LinearMarketObservation(_NOW, None, None, None, None, None))
    assert not signal.ready and signal.target_exposure == 0
