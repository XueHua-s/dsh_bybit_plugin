from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from quant_engine.strategy_regime import MarketQuality
from quant_engine.strategy_registry import StrategyRegistry
from quant_engine.strategy_selector import (
    Regime,
    SelectionCandidate,
    SelectionState,
    detect_regime,
    select_strategy,
)
from quant_strategies import Bar, MarketSnapshot
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA
from quant_strategies.metadata import LifecycleStatus, ValidationStatus


def snapshot(count: int = 80, *, volatile: bool = False) -> MarketSnapshot:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    closes = tuple(100.0 + index if not volatile else 100.0 * (1.08 if index % 2 else 0.92) for index in range(count))
    return MarketSnapshot(
        tuple(
            Bar(start + timedelta(minutes=index), close, close + 1, close - 1, close, 10.0)
            for index, close in enumerate(closes)
        )
    )


def approved_registry() -> StrategyRegistry:
    registry = StrategyRegistry()
    for metadata in STRATEGY_METADATA[:2]:
        registry.register(
            replace(
                metadata,
                validation_status=ValidationStatus.PAPER_PASSED,
                current_status=LifecycleStatus.APPROVED,
                approval_ref=f"review-{metadata.strategy_id}",
            ),
            DEFAULT_CONFIGS[metadata.strategy_id],
        )
    return registry


def candidate(
    strategy_id: str,
    score: float,
    *,
    regimes: tuple[Regime, ...] = (Regime.TREND_UP,),
    evaluated_at_ms: int = 100_000,
    out_of_sample_samples: int = 64,
) -> SelectionCandidate:
    return SelectionCandidate(
        strategy_id,
        "0.1.0",
        score,
        0.8,
        2.0,
        f"evaluation://{strategy_id}/0.1.0",
        evaluated_at_ms,
        out_of_sample_samples,
        regimes,
    )


def test_regime_detector_is_bounded_and_fail_closed() -> None:
    up = detect_regime(snapshot())
    assert up.regime is Regime.TREND_UP
    assert up.trend_score is not None and 0.0 < up.trend_score <= 1.0
    assert detect_regime(snapshot(10)).regime is Regime.UNKNOWN
    assert detect_regime(snapshot(80, volatile=True)).regime is Regime.VOLATILE


def _ranging(amplitude: float, *, final_close: float | None = None) -> MarketSnapshot:
    series = snapshot()
    closes = [100 + (-amplitude if index % 2 else amplitude) for index in range(len(series.bars))]
    if final_close is not None:
        closes[-1] = final_close
    return MarketSnapshot(
        tuple(
            Bar(bar.timestamp, close, close + amplitude, close - amplitude, close, 10)
            for bar, close in zip(series.bars, closes, strict=True)
        )
    )


@pytest.mark.parametrize(
    ("amplitude", "final_close", "regime", "trigger"),
    [
        (0.01, None, Regime.LOW_VOLATILITY, None),
        (0.5, None, Regime.RANGE, None),
        (0.01, 101, Regime.BREAKOUT, None),
        (0.01, 99, Regime.BREAKOUT, None),
        (0.01, 107, Regime.MARKET_STRESS, "regime_close_shock"),
    ],
)
def test_candle_regime_has_a_causal_channel(
    amplitude: float, final_close: float | None, regime: Regime, trigger: str | None
) -> None:
    evidence = detect_regime(_ranging(amplitude, final_close=final_close))
    assert (evidence.regime, evidence.trigger) == (regime, trigger)
    assert evidence.sample_size == 21 and evidence.median_prior_range is not None


@pytest.mark.parametrize(
    ("bid", "ask", "bid_size", "mark", "min_notional", "regime", "reason"),
    [
        ("99.85", "100.15", "1", "100", "10", Regime.ABNORMAL_LIQUIDITY, "regime_wide_spread"),
        ("100", "100.01", "0.005", "100", "0.1", Regime.ABNORMAL_LIQUIDITY, "regime_thin_book"),
        ("100", "100.01", "0.05", "100", "10", Regime.ABNORMAL_LIQUIDITY, "regime_thin_book"),
        ("100", "100.01", "1", "102", "10", Regime.MARKET_STRESS, "regime_mark_dislocation"),
    ],
)
def test_market_quality_abstains_before_evaluating_any_candidate(
    bid: str, ask: str, bid_size: str, mark: str, min_notional: str, regime: Regime, reason: str
) -> None:
    quality = MarketQuality.from_top(
        bid=Decimal(bid),
        ask=Decimal(ask),
        bid_size=Decimal(bid_size),
        ask_size=Decimal(1),
        mark=Decimal(mark),
        min_quantity=Decimal("0.01"),
        min_notional=Decimal(min_notional),
    )

    def unexpected(_candidate: SelectionCandidate) -> MarketSnapshot:
        raise AssertionError("strategy evaluated while regime required abstention")

    previous = SelectionState("sma_cross", "0.1.0", 100_000)
    result = select_strategy(
        snapshot(),
        (candidate("sma_cross", 0.7),),
        approved_registry(),
        100_000,
        previous=previous,
        market_for=unexpected,
        market_quality=quality,
    )
    assert (result.kind, result.regime.regime, result.reason) == ("abstain", regime, reason)
    assert result.strategy_id is None and result.signal is None
    with pytest.raises(ValueError, match="invalid_supported_regimes"):
        candidate("sma_cross", 0.7, regimes=(regime,))


def test_new_regimes_require_explicit_candidate_scope() -> None:
    registry = approved_registry()
    approved = (candidate("sma_cross", 1.0), candidate("ema_cross", 0.6, regimes=(Regime.LOW_VOLATILITY,)))
    result = select_strategy(_ranging(0.01), approved, registry, 100_000)
    assert result.kind == "selected" and result.strategy_id == "ema_cross"
    result = select_strategy(_ranging(0.01, final_close=101), approved, registry, 100_000)
    assert result.kind == "abstain" and result.reason == "no_validated_strategy"


def test_selector_requires_approved_paper_validated_records() -> None:
    registry = StrategyRegistry()
    metadata = STRATEGY_METADATA[0]
    registry.register(metadata, DEFAULT_CONFIGS[metadata.strategy_id])
    result = select_strategy(snapshot(), (candidate(metadata.strategy_id, 1.0),), registry, 100_000)
    assert result.kind == "abstain"
    assert result.reason == "no_validated_strategy"


def test_selector_scores_candidates_and_retains_with_hysteresis() -> None:
    registry = approved_registry()
    first = select_strategy(
        snapshot(),
        (candidate("sma_cross", 0.7), candidate("ema_cross", 0.6)),
        registry,
        100_000,
    )
    assert first.kind == "selected"
    assert first.strategy_id == "sma_cross"
    assert first.evaluation_ref == "evaluation://sma_cross/0.1.0"
    assert first.signal is not None and first.signal.ready
    state = SelectionState(first.strategy_id or "", first.version or "", 100_000)
    retained = select_strategy(
        snapshot(),
        (candidate("sma_cross", 0.7), candidate("ema_cross", 0.72)),
        registry,
        100_001,
        previous=state,
    )
    assert retained.kind == "retained"
    assert retained.strategy_id == "sma_cross"
    still_retained = select_strategy(
        snapshot(),
        (candidate("sma_cross", 0.7), candidate("ema_cross", 0.72)),
        registry,
        100_000 + 15 * 60_000,
        previous=state,
    )
    assert still_retained.kind == "retained" and still_retained.strategy_id == "sma_cross"
    switched = select_strategy(
        snapshot(),
        (candidate("sma_cross", 0.7), candidate("ema_cross", 0.9)),
        registry,
        100_000 + 15 * 60_000 + 1,
        previous=state,
    )
    assert switched.kind == "selected"
    assert switched.strategy_id == "ema_cross"


def test_selector_abstains_during_cooldown_when_incumbent_loses_eligibility() -> None:
    registry = approved_registry()
    state = SelectionState("sma_cross", "0.1.0", 100_000)
    candidates = (candidate("sma_cross", 0.7, regimes=(Regime.RANGE,)), candidate("ema_cross", 0.9))
    reverse_clock = select_strategy(snapshot(), candidates, registry, 99_999, previous=state)
    assert reverse_clock.kind == "abstain" and reverse_clock.reason == "selection_clock_reversed"
    cooling = select_strategy(snapshot(), candidates, registry, 100_001, previous=state)
    assert cooling.kind == "abstain" and cooling.reason == "strategy_switch_cooldown"
    settled = select_strategy(snapshot(), candidates, registry, 100_000 + 15 * 60_000, previous=state)
    assert settled.kind == "selected" and settled.strategy_id == "ema_cross"


def test_selector_filters_regime_and_negative_scores() -> None:
    registry = approved_registry()
    result = select_strategy(
        snapshot(),
        (candidate("sma_cross", 0.5, regimes=(Regime.RANGE,)), candidate("ema_cross", -1.0)),
        registry,
        100_000,
    )
    assert result.kind == "abstain"
    assert result.reason == "score_below_minimum"


@pytest.mark.parametrize("score", [-0.04, 0.0])
@pytest.mark.parametrize("confidence,cost", [(1.0, 0.0), (0.8, 11.0), (0.0, 10_000.0)])
def test_confidence_and_cost_metadata_cannot_create_positive_edge(score: float, confidence: float, cost: float) -> None:
    item = replace(candidate("sma_cross", score), confidence=confidence, expected_cost_bps=cost)
    result = select_strategy(snapshot(), (item,), approved_registry(), 100_000)
    assert result.kind == "abstain" and result.reason == "score_below_minimum"


def test_scores_keep_net_risk_adjusted_units_and_stable_ties() -> None:
    registry = approved_registry()
    costly = replace(candidate("sma_cross", 0.001), confidence=0.0, expected_cost_bps=10_000.0)
    chosen = select_strategy(snapshot(), (costly,), registry, 100_000)
    assert chosen.strategy_id == "sma_cross" and chosen.score == 0.001 and chosen.confidence == 0.0
    low = replace(candidate("ema_cross", 0.0009), confidence=1.0, expected_cost_bps=0.0)
    assert select_strategy(snapshot(), (low, costly), registry, 100_000).strategy_id == "sma_cross"
    tied = replace(low, oos_score=costly.oos_score)
    for items in ((tied, costly), (costly, tied)):
        assert select_strategy(snapshot(), items, registry, 100_000).strategy_id == "ema_cross"


@pytest.mark.parametrize("score", [float("nan"), float("inf"), None])
def test_undefined_score_never_becomes_a_selection_candidate(score: object) -> None:
    with pytest.raises(ValueError, match="invalid_oos_score"):
        replace(candidate("sma_cross", 0.1), oos_score=score)  # type: ignore[arg-type]


def test_selector_rejects_stale_future_and_small_oos_evidence() -> None:
    registry = approved_registry()
    now_ms = 1_800_000_000_000
    stale = candidate("sma_cross", 1.0, evaluated_at_ms=now_ms - 31 * 24 * 60 * 60 * 1000)
    result = select_strategy(snapshot(), (stale,), registry, now_ms)
    assert result.kind == "abstain"
    assert result.reason == "stale_evaluation_evidence"
    future = candidate("sma_cross", 1.0, evaluated_at_ms=now_ms + 1)
    assert select_strategy(snapshot(), (future,), registry, now_ms).reason == "stale_evaluation_evidence"

    try:
        candidate("sma_cross", 1.0, out_of_sample_samples=29)
    except ValueError as error:
        assert str(error) == "invalid_evaluation_provenance"
    else:
        raise AssertionError("small OOS samples must be rejected")
