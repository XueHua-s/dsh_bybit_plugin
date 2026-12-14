"""Check the boundaries around the optional post-allocation adjustment."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from quant_engine.bybit_strategy_adjustment import (
    AdjustmentApproval,
    AdjustmentFeedback,
    BoundStrategyAdjustment,
    StrategyAdjustmentRule,
)
from quant_engine.bybit_strategy_plan import TestnetStrategyChoice as _Choice
from quant_engine.bybit_strategy_plan import _AdjustmentInput, _apply_adjustments
from quant_engine.strategy_regime import MarketQuality, Regime, RegimeEvidence
from quant_engine.strategy_selector import SelectionDecision
from quant_execution.bybit_klines import HOUR_MS
from quant_portfolio import PortfolioPolicy, PositionExposure, TargetProposal, plan_targets
from quant_strategies import Bar, MarketSnapshot


@pytest.mark.parametrize(
    ("scenario", "current", "expected_reason"),
    [
        ("current", 0.0, "applied"),
        ("expires_now", 0.0, "feedback_stale"),
        ("same_window_delivered_in_future", 0.0, "feedback_stale"),
        ("unavailable", 0.0, "feedback_unavailable"),
        ("regime_mismatch", 0.0, "no_qualified_decline"),
        ("reducing", 0.16, "no_baseline_increase"),
        ("reversing", -0.05, "no_baseline_increase"),
    ],
)
def test_adjustment_leaves_other_targets_and_existing_exits_intact(
    scenario: str, current: float, expected_reason: str
) -> None:
    now = 100 * HOUR_MS
    digest = "a" * 64
    evaluation = f"sha256:{digest}"
    symbol, other = "BTCUSDT", "ETHUSDT"
    baseline = plan_targets(
        (
            TargetProposal(symbol, "sma_cross", "0.1.0", 0.18, 0.9, evaluation, now + 1),
            TargetProposal(other, "sma_cross", "0.1.0", 0.12, 0.9, evaluation, now + 1),
        ),
        (PositionExposure(symbol, current),) if current else (),
        PortfolioPolicy(max_gross_exposure=0.20, max_single_exposure=0.20, max_turnover=1, now_ms=now),
    )
    rule = StrategyAdjustmentRule(
        symbol=symbol,
        strategy_id="sma_cross",
        baseline=AdjustmentApproval(revision=1, evaluation_sha256=digest),
        schedule_sha256=digest,
        max_feedback_age_hours=2,
        increase_scale_bps=5000,
    )
    selection = SelectionDecision(
        "selected",
        RegimeEvidence(Regime.TREND_UP, 1.0, 0.01, 21),
        "sma_cross",
        "0.1.0",
        None,
        1.0,
        evaluation,
        now,
        "highest_validated_score",
        0.9,
    )
    choice = _Choice(
        symbol=symbol,
        candle_sha256=digest,
        window_end_ms=now,
        funding_observed_at_ms=now,
        funding_rate=0.0,
        regime=Regime.TREND_UP,
        reason=selection.reason,
        strategy_id=selection.strategy_id,
        strategy_version=selection.version,
        evaluation_ref=evaluation,
        signal_exposure=0.18,
    )
    snapshot = MarketSnapshot((Bar(datetime.fromtimestamp(now / 1000, UTC), 10, 10, 10, 10, 1),))
    facts = _AdjustmentInput(
        BoundStrategyAdjustment(rule, None), selection, snapshot, {}, MarketQuality(1, 50, 1), False
    )
    feedback = AdjustmentFeedback(
        "b" * 64,
        "c" * 64,
        now - HOUR_MS,
        now - HOUR_MS + 1,
        {("sma_cross", "0.1.0", evaluation, Regime.TREND_UP.value): Decimal(-40)},
    )
    observations = {
        "expires_now": replace(feedback, end_ms=now - 2 * HOUR_MS),
        "same_window_delivered_in_future": replace(feedback, recorded_at_ms=now + 1),
        "unavailable": None,
        "regime_mismatch": replace(feedback, declines={("sma_cross", "0.1.0", evaluation, "range"): Decimal(-40)}),
    }
    plan, (chosen, _) = _apply_adjustments(
        baseline,
        [choice, choice.model_copy(update={"symbol": other})],
        {symbol: facts},
        {(symbol, digest): observations.get(scenario, feedback)},
        now,
        0.5,
    )
    assert chosen.adjustment is not None and chosen.adjustment.reason == expected_reason
    assert plan.transitions[1] == baseline.transitions[1]
    assert plan.transitions[1].target_exposure == pytest.approx(0.08)
    if expected_reason == "applied":
        assert plan.transitions[0].target_exposure == pytest.approx(0.06)
        assert plan.gross_exposure < baseline.gross_exposure and plan.turnover < baseline.turnover
    else:
        assert plan == baseline
