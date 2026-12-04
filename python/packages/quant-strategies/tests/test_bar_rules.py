from datetime import UTC, datetime, timedelta
from math import exp, log
from random import Random

import pytest
from quant_strategies import Bar, MarketSnapshot, evaluate
from quant_strategies.families import STRATEGY_METADATA

_START = datetime(2026, 1, 1, tzinfo=UTC)


def market(prices: list[float], *, starts_at: datetime = _START) -> MarketSnapshot:
    return MarketSnapshot(
        tuple(
            Bar(starts_at + timedelta(hours=index), price, price, price, price, 10)
            for index, price in enumerate(prices)
        )
    )


def test_trend_strength_scales_direction_by_path_efficiency() -> None:
    settings = {"period": 3, "max_exposure": 0.3}
    assert evaluate("trend_strength", market([100, 103, 102, 104]), settings).target_exposure == pytest.approx(0.2)
    assert evaluate("trend_strength", market([104, 101, 102, 100]), settings).target_exposure == pytest.approx(-0.2)
    sideways = evaluate("trend_strength", market([100, 103, 98, 101]), settings)
    assert sideways.ready and sideways.target_exposure == 0.0


def test_fractional_rate_of_change_has_a_threshold_and_handles_extreme_prices() -> None:
    settings = {"period": 2, "min_return": 0.05}
    up = evaluate("rate_of_change", market([100, 105, 110]), settings)
    assert dict(up.features)["fractional_roc"] == pytest.approx(0.1)
    assert up.target_exposure == 1.0
    assert evaluate("rate_of_change", market([100, 100, 98]), settings).target_exposure == 0.0
    assert evaluate("rate_of_change", market([100, 95, 90]), settings).target_exposure == -1.0
    extreme = evaluate("rate_of_change", market([1e-300, 1.0, 1e300]), settings)
    assert not extreme.ready and extreme.reason == "nonfinite_bar_measurement"
    with pytest.raises(ValueError, match="invalid_strategy_config"):
        evaluate("rate_of_change", market([100, 105, 110]), {"period": 2.5})


def test_multi_timeframe_uses_complete_utc_groups_and_rejects_missing_bars() -> None:
    original = [float(100 + index) for index in range(41)]
    rising = evaluate("multi_timeframe_momentum", market(original))
    reversed_base = evaluate("multi_timeframe_momentum", market([*original[:-1], 50]))
    assert rising.ready and rising.target_exposure == 1.0
    assert reversed_base.ready and reversed_base.target_exposure == 0.0
    assert dict(rising.features)["higher_log_return"] == pytest.approx(log(139 / 107))
    assert dict(rising.features)["higher_log_return"] == dict(reversed_base.features)["higher_log_return"]
    complete = market(original).bars
    gapped = MarketSnapshot(complete[:30] + complete[31:])
    assert evaluate("multi_timeframe_momentum", gapped).reason == "irregular_base_bars"
    offset = market(original, starts_at=_START + timedelta(seconds=5))
    assert evaluate("multi_timeframe_momentum", offset).reason == "irregular_base_bars"


def test_ar1_scores_current_move_against_one_fixed_prior_fit() -> None:
    generator = Random(5)
    history = [0.0]
    for _ in range(40):
        history.append(0.5 * history[-1] + generator.uniform(-0.01, 0.01))
    prices = [100 * exp(value) for value in history]
    high = evaluate("statistical_mean_reversion", market([*prices, 120]))
    low = evaluate("statistical_mean_reversion", market([*prices, 80]))
    assert high.target_exposure == -1.0 and low.target_exposure == 1.0
    coefficient = dict(high.features)["ar_coefficient"]
    assert 0 < coefficient < 0.95
    assert coefficient == dict(low.features)["ar_coefficient"]
    assert evaluate("statistical_mean_reversion", market([100] * 42)).reason == "ar1_insufficient_variation"
    trending = market([exp(index / 100) for index in range(42)])
    assert evaluate("statistical_mean_reversion", trending).reason == "ar1_not_mean_reverting"


def _from_returns(returns: list[float]) -> MarketSnapshot:
    prices = [100.0]
    for change in returns:
        prices.append(prices[-1] * exp(change))
    return market(prices)


def test_disjoint_volatility_windows_distinguish_expansion_contraction_and_middle() -> None:
    baseline = [-0.01, 0.01] * 10
    expanded = _from_returns(baseline + [0.03, -0.02, 0.05, -0.03, 0.06, 0.04])
    quiet = _from_returns(baseline + [0.002] * 6)
    normal = _from_returns(baseline + [-0.009, 0.011] * 3)
    signal = evaluate("volatility_expansion", expanded)
    assert signal.target_exposure == 1.0
    assert dict(signal.features)["baseline_volatility"] == pytest.approx(0.01)
    assert evaluate("volatility_expansion", quiet).target_exposure == 0.0
    regime = evaluate("volatility_regime", expanded)
    assert regime.target_exposure == 0.0 and regime.reason == "high_volatility_flat"
    assert evaluate("volatility_regime", quiet).target_exposure == -1.0
    assert evaluate("volatility_regime", normal).target_exposure == 1.0
    assert evaluate("volatility_regime", market([100] * 27)).target_exposure == 0.0


@pytest.mark.parametrize(
    ("strategy_id", "warmup"),
    [
        ("trend_strength", 21),
        ("rate_of_change", 13),
        ("multi_timeframe_momentum", 39),
        ("statistical_mean_reversion", 42),
        ("volatility_expansion", 27),
        ("volatility_regime", 27),
    ],
)
def test_catalog_warmup_matches_each_rule(strategy_id: str, warmup: int) -> None:
    definition = next(item for item in STRATEGY_METADATA if item.strategy_id == strategy_id)
    assert definition.warmup_period == warmup
    warming = evaluate(strategy_id, market([100.0] * (warmup - 1)))
    assert not warming.ready and warming.reason == f"warmup_{warmup}"
    ready = evaluate(strategy_id, market([100.0] * warmup))
    assert ready.ready and ready.target_exposure == 0.0
