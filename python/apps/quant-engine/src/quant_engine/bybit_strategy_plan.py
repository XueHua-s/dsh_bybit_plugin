"""Plan targets from host-attested strategies, validated market and signed account evidence."""

import asyncio
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from time import time_ns
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_http_provider import BybitReadOnlyProvider
from quant_execution.bybit_klines import HOUR_MS, ClosedKlines
from quant_execution.bybit_native_market import NativeStressMarket
from quant_portfolio import plan_targets
from quant_strategies import Bar, MarketSnapshot

from .bybit_strategy_policy import TestnetStrategyPolicy
from .native_risk_context import portfolio_positions
from .portfolio import selection_to_proposal
from .research_evaluation import Digest, TestnetSymbol
from .strategy_review import CandidateTiming
from .strategy_selector import Regime

MAX_PLAN_SYMBOLS = 4
_MS = 1_000_000
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Weight = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]


class StrategyPlanUnavailable(ValueError):
    pass


class _PlanModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TestnetStrategyChoice(_PlanModel):
    symbol: TestnetSymbol
    candle_sha256: Digest
    window_end_ms: _Counter
    funding_observed_at_ms: _Counter
    funding_rate: Annotated[float, Field(ge=-0.1, le=0.1, allow_inf_nan=False)]
    regime: Regime
    reason: str
    strategy_id: str | None
    strategy_version: str | None
    evaluation_ref: str | None
    signal_exposure: _Weight | None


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


class TestnetStrategyPlanner:
    """Own the evidence join and portfolio planning for one protected owner."""

    def __init__(self, policy: TestnetStrategyPolicy, provider: BybitReadOnlyProvider, market: _MarketSource) -> None:
        self._policy = policy
        self._provider = provider
        self._market = market
        self._active = asyncio.Lock()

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
            end_ms = time_ns() // _MS // HOUR_MS * HOUR_MS
            keys: tuple[_InputKey, ...] = tuple(
                (symbol, timing) for symbol in sorted(symbols) for timing in (None, *self._policy.timings(symbol))
            )
            outcomes = await asyncio.gather(
                *(asyncio.to_thread(self._signal_input, key, end_ms) for key in keys),
                return_exceptions=True,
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
            ):
                raise StrategyPlanUnavailable("strategy_plan_fence_changed")
            return self._allocate(symbols, windows, entry_revision, current, now_ns)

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
    ) -> TestnetStrategyPlan:
        now_ms = now_ns // _MS
        positions = portfolio_positions(snapshot, now_ms)
        choices = []
        proposals = []
        for symbol in sorted(symbols):
            window = windows[(symbol, None)].candles
            quote = self._market.stress_market(symbol, now_ns).quote
            funding = float(quote.funding_rate)
            funding_ms = quote.funding_observed_at_ns // _MS
            market = closed_candle_snapshot(window, funding)
            delayed = {
                timing: closed_candle_snapshot(evidence.candles, evidence.settled_funding[1])
                for (scope, timing), evidence in windows.items()
                if scope == symbol and timing is not None and evidence.settled_funding is not None
            }
            selection = self._policy.select(symbol, market, now_ms, delayed)
            chosen = windows[(symbol, self._policy.selected_timing(symbol, selection))]
            if chosen.settled_funding is not None:
                funding_ms, funding = chosen.settled_funding
            proposal = selection_to_proposal(symbol, selection)
            if proposal is not None:
                proposals.append(proposal)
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
                )
            )
        plan = plan_targets(proposals, positions, self._policy.limits(now_ms))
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
