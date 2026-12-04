from datetime import UTC, datetime, timedelta

import pytest
from quant_strategies import STRATEGIES, Bar, MarketSnapshot, evaluate
from quant_strategies.advanced import DCA, ensemble_signal
from quant_strategies.families import STRATEGY_METADATA
from quant_strategies.models import Signal
from quant_strategies.passive import PASSIVE_STRATEGIES
from quant_strategies.venue_rules import VENUE_RULES


def snapshot(count: int = 80, funding_rate: float | None = None) -> MarketSnapshot:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    bars = tuple(
        Bar(start + timedelta(minutes=index), 100 + index, 101 + index, 99 + index, 100 + index, 10)
        for index in range(count)
    )
    return MarketSnapshot(bars, funding_rate)


def test_catalog_has_metadata_and_all_outputs_are_bounded() -> None:
    market = snapshot(funding_rate=0.0005)
    assert tuple(item.strategy_id for item in STRATEGY_METADATA) == STRATEGIES
    for strategy_id in STRATEGIES:
        signal = evaluate(strategy_id, market)
        assert signal.strategy_id == strategy_id
        assert -1 <= signal.target_exposure <= 1
        assert signal.ready == (
            strategy_id != DCA and strategy_id not in VENUE_RULES and strategy_id not in PASSIVE_STRATEGIES
        )


def test_ensemble_attribution_respects_agreement_and_disabled_members() -> None:
    market = snapshot()
    signal = evaluate("ensemble", market, {"max_exposure": 0.5})
    expected = 0.5 * (
        0.4 * evaluate("trend_strength", market).target_exposure
        + 0.4 * evaluate("multi_timeframe_momentum", market).target_exposure
        + 0.2 * evaluate("zscore_reversion", market).target_exposure
    )
    assert signal.ready and signal.target_exposure == pytest.approx(expected)
    assert dict(signal.features)["agreement"] == pytest.approx(0.8)
    abstained = evaluate("ensemble", market, {"min_agreement": 0.9})
    assert abstained.ready and abstained.target_exposure == 0
    immature = evaluate("ensemble", snapshot(25))
    assert not immature.ready and immature.reason == "ensemble_component_unavailable:multi_timeframe_momentum"
    trend_only = evaluate("ensemble", snapshot(25), {"momentum_weight": 0, "reversion_weight": 0})
    assert trend_only.ready and trend_only.target_exposure == evaluate("trend_strength", snapshot(25)).target_exposure
    with pytest.raises(ValueError, match="invalid_strategy_config"):
        evaluate("ensemble", market, {"trend_weight": 0, "momentum_weight": 0, "reversion_weight": 0})


def test_dca_needs_explicit_offline_schedule() -> None:
    result = evaluate(DCA, snapshot())
    assert not result.ready and result.target_exposure == 0 and result.reason == "dca_offline_schedule_required"
    with pytest.raises(ValueError, match="invalid_strategy_config"):
        evaluate(DCA, snapshot(), {"installments": 6.0})


def test_ensemble_accepts_unanimous_uneven_weights_at_full_agreement() -> None:
    settings = {
        "trend_weight": 0.06,
        "momentum_weight": 0.05,
        "reversion_weight": 0.03,
        "min_agreement": 1.0,
        "max_exposure": 1.0,
    }
    signal = ensemble_signal(snapshot(), settings, lambda strategy, _: Signal(strategy, 1.0, True, "fixture"))
    assert signal.target_exposure == pytest.approx(1.0)
    assert dict(signal.features)["agreement"] == 1.0


def test_warmup_is_explicit_and_has_no_exposure() -> None:
    signal = evaluate("ema_cross", snapshot(5))
    assert signal.ready is False
    assert signal.target_exposure == 0


@pytest.mark.parametrize("strategy_id", STRATEGIES)
def test_unknown_config_and_nonfinite_values_fail_closed(strategy_id: str) -> None:
    with pytest.raises(ValueError, match="invalid_strategy_config"):
        evaluate(strategy_id, snapshot(), {"unexpected": 1})
    with pytest.raises(ValueError, match="invalid_strategy_config"):
        evaluate(strategy_id, snapshot(), {"max_exposure": float("nan")})


def test_funding_strategy_needs_funding_evidence() -> None:
    signal = evaluate("funding_carry", snapshot())
    assert signal.ready is False
    assert signal.target_exposure == 0


def test_funding_direction_and_exposure_cap_are_explicit() -> None:
    assert evaluate("funding_carry", snapshot(funding_rate=0.0005)).target_exposure == -1
    assert evaluate("funding_carry", snapshot(funding_rate=-0.0005)).target_exposure == 1
    assert evaluate("ema_cross", snapshot(), {"max_exposure": 0.25}).target_exposure == 0.25


def test_snapshot_rejects_unordered_or_invalid_bars() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    bar = Bar(start, 1, 2, 1, 2, 0)
    with pytest.raises(ValueError, match="unordered_market_snapshot"):
        MarketSnapshot((bar, bar))
    with pytest.raises(ValueError, match="invalid_bar_ohlc"):
        Bar(start, 3, 2, 1, 2, 1)
