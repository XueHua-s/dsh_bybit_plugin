"""Plan targets from host-attested strategies, validated market and signed account evidence."""

import asyncio
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Context, localcontext
from math import fsum
from time import time_ns
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field
from quant_data.native_strategy_activation import StrategyFocus
from quant_data.native_strategy_selection import StoredStrategySelection
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_http_provider import BybitReadOnlyProvider
from quant_execution.bybit_klines import HOUR_MS, ClosedKlines
from quant_execution.bybit_native_market import NativeStressMarket
from quant_portfolio import PortfolioPlan, PositionExposure, plan_targets
from quant_strategies import Bar, MarketSnapshot

from .bybit_strategy_adjustment import (
    ActiveStrategyAdjustments,
    AdjustmentFeedback,
    BoundStrategyAdjustment,
    TestnetStrategyAdjustment,
    adjust_strategy_target,
)
from .bybit_strategy_policy import TestnetStrategyPolicy
from .native_risk_context import portfolio_positions
from .portfolio import selection_to_proposal
from .research_evaluation import Digest, TestnetSymbol
from .strategy_regime import MarketQuality, Regime
from .strategy_review import CandidateTiming
from .strategy_selector import SelectionDecision, SelectionReason, SelectionState

MAX_PLAN_SYMBOLS = 4
_MS = 1_000_000
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Weight = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]


class StrategyPlanUnavailable(ValueError):
    pass


class _PlanModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TestnetRegimeEvidence(_PlanModel):
    method: Literal["closed_bar_v2"] = "closed_bar_v2"
    candle_sha256: Digest
    window_end_ms: _Counter
    quote_observed_at_ms: _Counter
    mark_observed_at_ms: _Counter
    trend_score: _Weight | None
    volatility: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None
    sample_size: Annotated[int, Field(ge=0, le=21)]
    latest_log_return: Annotated[float, Field(allow_inf_nan=False)] | None
    median_prior_range: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None
    spread_bps: Annotated[float, Field(ge=0, le=20_000, allow_inf_nan=False)]
    top_of_book_minimum_multiple: Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]
    mark_mid_gap_bps: Annotated[float, Field(ge=0, le=20_000, allow_inf_nan=False)]
    quote_mid_usdt: Annotated[str, Field(pattern=r"^[0-9]{1,31}(\.[0-9]{1,24})?$")] | None = None


class TestnetStrategyChoice(_PlanModel):
    symbol: TestnetSymbol
    candle_sha256: Digest
    window_end_ms: _Counter
    funding_observed_at_ms: _Counter
    funding_rate: Annotated[float, Field(ge=-0.1, le=0.1, allow_inf_nan=False)]
    regime: Regime
    reason: SelectionReason
    strategy_id: str | None
    strategy_version: str | None
    evaluation_ref: str | None
    signal_exposure: _Weight | None
    regime_evidence: TestnetRegimeEvidence | None = None
    adjustment: TestnetStrategyAdjustment | None = Field(default=None, exclude_if=lambda value: value is None)


class TestnetTargetStep(_PlanModel):
    target_exposure: _Weight
    delta_exposure: _Weight
    phase: Literal["reduce", "increase", "hold"]


class TestnetTargetChange(_PlanModel):
    symbol: TestnetSymbol
    current_exposure: _Weight
    target_exposure: _Weight
    proposal_target_exposure: _Weight | None
    reason: Literal["rebalance", "reverse_requires_recheck", "hold", "abstain"]
    steps: Annotated[tuple[TestnetTargetStep, ...], Field(min_length=1, max_length=2)]
    strategy_id: str | None
    evidence_ref: str | None


class TestnetStrategyPlan(_PlanModel):
    environment: Literal["testnet"] = "testnet"
    session_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
    generation: _Counter
    entry_revision: _Counter
    reconciliation_revision: _Counter
    as_of_ms: _Counter
    choices: Annotated[list[TestnetStrategyChoice], Field(min_length=1, max_length=MAX_PLAN_SYMBOLS)]
    changes: Annotated[list[TestnetTargetChange], Field(max_length=64)]
    gross_exposure: Annotated[float, Field(ge=0, le=64, allow_inf_nan=False)]
    turnover: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    warnings: Annotated[list[str], Field(max_length=70)]


class _MarketSource(Protocol):
    def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket: ...


type _Capture = Callable[[], tuple[int, ReconciliationRecord]]
type _InputKey = tuple[str, CandidateTiming | None]


@dataclass(frozen=True, slots=True)
class _SignalInput:
    candles: ClosedKlines
    settled_funding: tuple[int, float] | None


@dataclass(frozen=True, slots=True)
class _AdjustmentInput:
    approval: BoundStrategyAdjustment
    selection: SelectionDecision
    market: MarketSnapshot
    delayed: dict[CandidateTiming, MarketSnapshot]
    quality: MarketQuality
    pinned: bool


class TestnetStrategyPlanner:
    """Own the evidence join and portfolio planning for one protected owner."""

    def __init__(
        self,
        policy: TestnetStrategyPolicy,
        provider: BybitReadOnlyProvider,
        market: _MarketSource,
        *,
        focus: Callable[[int, int], dict[str, StrategyFocus]] | None = None,
        selected: Callable[[tuple[str, ...]], dict[str, StoredStrategySelection]] | None = None,
        adjustments: ActiveStrategyAdjustments | None = None,
    ) -> None:
        self._policy = policy
        self._provider = provider
        self._market = market
        self._active = asyncio.Lock()
        self._focus = focus
        self._selected = selected
        self._adjustments = adjustments

    @property
    def symbols(self) -> tuple[str, ...]:
        return self._policy.symbols

    async def plan(self, symbols: tuple[str, ...], capture: _Capture) -> TestnetStrategyPlan:
        chosen = set(symbols)
        if not 1 <= len(symbols) <= MAX_PLAN_SYMBOLS or len(chosen) != len(symbols) or not chosen <= set(self.symbols):
            raise StrategyPlanUnavailable("strategy_symbols_out_of_scope")
        if self._active.locked():
            raise StrategyPlanUnavailable("strategy_plan_busy")
        async with self._active:
            start_revision, start = capture()
            focus = {} if self._focus is None else self._focus(start.generation, start_revision)
            selected = {} if self._selected is None else self._selected(symbols)
            end_ms = time_ns() // _MS // HOUR_MS * HOUR_MS
            keys: tuple[_InputKey, ...] = tuple(
                (symbol, timing)
                for symbol in sorted(symbols)
                for timing in (None, *self._policy.timings(symbol, focus.get(symbol)))
            )
            outcomes, feedback = await asyncio.gather(
                asyncio.gather(
                    *(asyncio.to_thread(self._signal_input, key, end_ms) for key in keys),
                    return_exceptions=True,
                ),
                self._read_feedback(symbols),
            )
            windows = {key: item for key, item in zip(keys, outcomes, strict=True) if isinstance(item, _SignalInput)}
            if len(windows) != len(keys):
                raise StrategyPlanUnavailable("strategy_kline_unavailable")
            entry_revision, current = capture()
            now_ns = time_ns()
            now_ms = now_ns // _MS
            if (
                start_revision != entry_revision
                or start.generation != current.generation
                or end_ms != now_ms // HOUR_MS * HOUR_MS
                or (self._focus is not None and focus != self._focus(current.generation, entry_revision))
                or (self._selected is not None and selected != self._selected(symbols))
            ):
                raise StrategyPlanUnavailable("strategy_plan_fence_changed")
            return self._allocate(symbols, windows, entry_revision, current, now_ns, focus, selected, feedback)

    async def _read_feedback(self, symbols: tuple[str, ...]) -> dict[tuple[str, str], AdjustmentFeedback | None]:
        if self._adjustments is None:
            return {}
        return await asyncio.to_thread(self._adjustments.read_for, symbols)

    def _signal_input(self, key: _InputKey, end_ms: int) -> _SignalInput:
        symbol, timing = key
        if timing is None:
            return _SignalInput(self._provider.closed_linear_klines(symbol, end_ms), None)
        cutoff = end_ms - timing.delay_hours * HOUR_MS
        period = timing.funding_interval_hours * HOUR_MS
        settled = cutoff // period * period
        return _SignalInput(
            self._provider.closed_linear_klines(symbol, cutoff),
            (settled, float(self._provider.settled_linear_funding(symbol, settled))),
        )

    def _allocate(
        self,
        symbols: tuple[str, ...],
        windows: dict[_InputKey, _SignalInput],
        entry_revision: int,
        snapshot: ReconciliationRecord,
        now_ns: int,
        focus: dict[str, StrategyFocus],
        selected: dict[str, StoredStrategySelection],
        feedback: dict[tuple[str, str], AdjustmentFeedback | None],
    ) -> TestnetStrategyPlan:
        now_ms = now_ns // _MS
        positions = portfolio_positions(snapshot, now_ms)
        choices = []
        proposals = []
        adjustments: dict[str, _AdjustmentInput] = {}
        for symbol in sorted(symbols):
            window = windows[(symbol, None)].candles
            native = self._market.stress_market(symbol, now_ns)
            quote = native.quote
            if quote.symbol != symbol:
                raise StrategyPlanUnavailable("strategy_quote_symbol_mismatch")
            with localcontext(Context(prec=80)):
                quote_mid = format((quote.ask + quote.bid) / 2, "f")
            quality = MarketQuality.from_top(
                bid=quote.bid,
                ask=quote.ask,
                bid_size=quote.bid_size,
                ask_size=quote.ask_size,
                mark=native.mark,
                min_quantity=quote.min_quantity,
                min_notional=quote.min_notional,
            )
            funding = float(quote.funding_rate)
            funding_ms = quote.funding_observed_at_ns // _MS
            market = closed_candle_snapshot(window, funding)
            delayed = {
                timing: closed_candle_snapshot(evidence.candles, evidence.settled_funding[1])
                for (scope, timing), evidence in windows.items()
                if scope == symbol and timing is not None and evidence.settled_funding is not None
            }
            saved = selected.get(symbol)
            previous = None if saved is None else SelectionState(saved.strategy_id, saved.version, saved.selected_at_ms)
            selection = self._policy.select(
                symbol, market, now_ms, delayed, focus=focus.get(symbol), previous=previous, market_quality=quality
            )
            chosen = windows[(symbol, self._policy.selected_timing(symbol, selection))]
            if chosen.settled_funding is not None:
                funding_ms, funding = chosen.settled_funding
            proposal = selection_to_proposal(symbol, selection)
            if proposal is not None:
                proposals.append(proposal)
            if self._adjustments is not None and selection.strategy_id is not None:
                binding = self._adjustments.rules.get((symbol, selection.strategy_id))
                if binding is not None:
                    adjustments[symbol] = _AdjustmentInput(
                        binding, selection, market, delayed, quality, symbol in focus
                    )
            choices.append(
                TestnetStrategyChoice(
                    symbol=symbol,
                    candle_sha256=chosen.candles.digest,
                    window_end_ms=chosen.candles.end_ms,
                    funding_observed_at_ms=funding_ms,
                    funding_rate=funding,
                    regime=selection.regime.regime,
                    reason=selection.reason,
                    strategy_id=selection.strategy_id,
                    strategy_version=selection.version,
                    evaluation_ref=selection.evaluation_ref,
                    signal_exposure=None if proposal is None else proposal.target_exposure,
                    regime_evidence=TestnetRegimeEvidence(
                        candle_sha256=window.digest,
                        window_end_ms=window.end_ms,
                        quote_observed_at_ms=quote.quote_observed_at_ns // _MS,
                        mark_observed_at_ms=native.mark_observed_at_ns // _MS,
                        trend_score=selection.regime.trend_score,
                        volatility=selection.regime.volatility,
                        sample_size=selection.regime.sample_size,
                        latest_log_return=selection.regime.latest_log_return,
                        median_prior_range=selection.regime.median_prior_range,
                        spread_bps=quality.spread_bps,
                        top_of_book_minimum_multiple=quality.top_of_book_minimum_multiple,
                        mark_mid_gap_bps=quality.mark_mid_gap_bps,
                        quote_mid_usdt=quote_mid,
                    ),
                )
            )
        limits = self._policy.limits(now_ms)
        plan = plan_targets(proposals, positions, limits)
        if adjustments:
            plan, choices = _apply_adjustments(plan, choices, adjustments, feedback, now_ms, limits.minimum_confidence)
        return TestnetStrategyPlan(
            session_id=snapshot.session_id,
            generation=snapshot.generation,
            entry_revision=entry_revision,
            reconciliation_revision=snapshot.revision,
            as_of_ms=now_ms,
            choices=choices,
            changes=[TestnetTargetChange.model_validate(asdict(item)) for item in plan.transitions],
            gross_exposure=plan.gross_exposure,
            turnover=plan.turnover,
            warnings=list(plan.warnings),
        )


def _apply_adjustments(
    plan: PortfolioPlan,
    choices: list[TestnetStrategyChoice],
    inputs: dict[str, _AdjustmentInput],
    feedback: dict[tuple[str, str], AdjustmentFeedback | None],
    now_ms: int,
    minimum_confidence: float,
) -> tuple[PortfolioPlan, list[TestnetStrategyChoice]]:
    by_symbol = {choice.symbol: choice for choice in choices}
    transitions = []
    for transition in plan.transitions:
        symbol = transition.symbol
        facts = inputs.get(symbol)
        if facts is None:
            transitions.append(transition)
            continue
        adjusted = adjust_strategy_target(
            facts.approval,
            transition,
            facts.selection,
            feedback.get((symbol, facts.approval.rule.schedule_sha256)),
            pinned=facts.pinned,
            now_ms=now_ms,
            evaluate_variant=lambda variant, facts=facts, symbol=symbol: variant.proposal(
                symbol,
                facts.market,
                facts.delayed,
                facts.quality,
                now_ms,
                minimum_confidence,
            ),
        )
        transitions.append(adjusted.transition)
        updates: dict[str, object] = {"adjustment": adjusted.audit}
        if adjusted.selected_variant is not None:
            updates.update(
                evaluation_ref=adjusted.selected_variant.evidence_ref,
                signal_exposure=adjusted.selected_variant.target_exposure,
            )
        by_symbol[symbol] = by_symbol[symbol].model_copy(update=updates)
    targets = tuple(
        PositionExposure(item.symbol, item.target_exposure) for item in transitions if abs(item.target_exposure) > 1e-12
    )
    updated = replace(
        plan,
        targets=targets,
        transitions=tuple(transitions),
        gross_exposure=fsum(abs(item.exposure) for item in targets),
        turnover=round(fsum(abs(item.target_exposure - item.current_exposure) for item in transitions), 12),
    )
    return updated, [by_symbol[choice.symbol] for choice in choices]


def closed_candle_snapshot(window: ClosedKlines, funding: float) -> MarketSnapshot:
    return MarketSnapshot(
        tuple(
            Bar(
                _EPOCH + timedelta(milliseconds=candle.start_ms),
                float(candle.open),
                float(candle.high),
                float(candle.low),
                float(candle.close),
                float(candle.volume),
            )
            for candle in window.candles
        ),
        funding,
    )
