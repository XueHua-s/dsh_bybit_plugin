"""Prospective paper observations for a single reviewed historical candidate."""

import asyncio
import json
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from time import monotonic, time_ns
from typing import Protocol

from quant_data.admission_contracts import PaperFundingSettlement
from quant_data.commands import decimal_text
from quant_data.paper_trial_store import PaperTrialStore
from quant_data.postgres_owner import OwnerUnavailable
from quant_execution.bybit_paper_market import PaperMarketSample
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.models import InstrumentSpec
from quant_execution.paper_models import PaperFixture, PaperSnapshot
from quant_strategies import evaluate

from .bybit_strategy_plan import closed_candle_snapshot
from .paper_admission import PaperAdmission
from .paper_api_models import SubmitRequest
from .paper_config import PaperConfig, PaperDatabaseTarget, synthetic_config
from .paper_database import PaperDatabase
from .paper_order_mapper import map_exposure_delta
from .research_evaluation import EvaluationReport

_MS = 1_000_000
_ZERO = Decimal(0)


class TrialMarket(Protocol):
    def instrument(self) -> InstrumentSpec: ...
    def sample(self) -> PaperMarketSample: ...
    def funding(self, settled_at_ms: int) -> PaperFundingSettlement: ...


_MARKET_ISSUES = frozenset(
    {
        "transport_failed",
        "exchange_read_rejected",
        "response_invalid",
        "response_result_invalid",
        "strategy_kline_window_incomplete",
        "strategy_kline_window_unaligned",
        "strategy_kline_numeric_invalid",
        "strategy_kline_ohlc_invalid",
        "paper_public_rows_unavailable",
        "paper_public_scope_mismatch",
        "paper_public_number_invalid",
        "paper_public_clock_invalid",
        "paper_quote_symbol_mismatch",
        "paper_quote_clock_invalid",
        "paper_public_depth_unavailable",
        "paper_quote_or_funding_invalid",
        "paper_sample_nonadvancing",
        "paper_settled_funding_unavailable",
        "paper_settled_funding_mismatch",
        "paper_settled_funding_rate_invalid",
        "paper_funding_mark_unavailable",
        "paper_funding_mark_unaligned",
        "paper_funding_mark_invalid",
        "paper_funding_time_invalid",
        "research_market_funding_incomplete",
        "research_market_funding_scope_invalid",
        "research_market_funding_row_invalid",
        "research_market_funding_unaligned",
    }
)


class PaperTrialFailure(RuntimeError):
    """Reason vocabulary owned by the research owner."""

    def __init__(self, reason: str, *, market_issue: str | None = None) -> None:
        self.market_issue = market_issue
        super().__init__(reason)


def protect_trial(journal: PaperTrialStore, error: BaseException) -> None:
    if isinstance(error, PaperTrialFailure):
        journal.protect(time_ns(), str(error), market_issue=error.market_issue)
    elif isinstance(error, OwnerUnavailable):
        journal.protect(time_ns(), "database_ownership_lost")
    else:
        journal.protect(time_ns(), "research_trial_failed")


@dataclass(frozen=True, slots=True)
class PaperTrialSpec:
    session_id: str
    source_digest: str
    observations: int
    interval_seconds: int

    def __post_init__(self) -> None:
        if not 2 <= self.observations <= 60 or not 1 <= self.interval_seconds <= 600:
            raise ValueError("research_trial_schedule_invalid")

    @property
    def market_retry_seconds(self) -> int:
        return max(5, min(300, self.interval_seconds // 2))


@dataclass(frozen=True, slots=True)
class PaperSignal:
    target: Decimal | None
    facts: dict[str, object]
    exposure_fraction: Decimal = Decimal(1)


@dataclass(slots=True)
class _Performance:
    initial: Decimal
    equity: Decimal
    peak: Decimal
    drawdown: Decimal = _ZERO
    filled_orders: int = 0

    def mark(self, equity: Decimal, filled: bool) -> None:
        if not equity.is_finite() or equity <= 0:
            raise PaperTrialFailure("research_equity_unavailable")
        self.equity = equity
        self.peak = max(self.peak, equity)
        self.drawdown = max(self.drawdown, (self.peak - equity) / self.peak)
        self.filled_orders += int(filled)


async def run_paper_trial(
    database: PaperDatabaseTarget,
    trial: PaperTrialSpec,
    market: TrialMarket,
    evaluation: EvaluationReport,
    stop: asyncio.Event,
) -> dict[str, object]:
    instrument = await asyncio.to_thread(market.instrument)
    if instrument.symbol != evaluation.symbol:
        raise ValueError("research_instrument_scope_mismatch")
    started = time_ns()
    evaluation.require_paper_candidate(started // _MS)
    baseline = synthetic_config(database, trial.session_id)
    cash = baseline.fixtures[0].starting_balance
    with closing(PaperDatabase(database)) as persistence:
        journal = persistence.trial_journal(trial.session_id)
        journal.begin(
            trial.source_digest,
            started,
            {
                "symbol": evaluation.symbol,
                "strategy_id": evaluation.strategy_id,
                "version": evaluation.version,
                "implementation_sha256": evaluation.implementation_sha256,
                "defaults_sha256": evaluation.defaults_sha256,
                "observations": trial.observations,
                "interval_seconds": trial.interval_seconds,
                "market_retry_seconds": trial.market_retry_seconds,
                "instrument": _json_fields(asdict(instrument)),
                "policy": _json_fields(asdict(baseline.policy)),
                "starting_balance": str(cash),
            },
        )

        def signal_from(sample: PaperMarketSample) -> PaperSignal:
            signal = evaluate(
                evaluation.strategy_id, closed_candle_snapshot(sample.candles, float(sample.funding_rate))
            )
            return PaperSignal(Decimal(str(signal.target_exposure)) if signal.ready else None, asdict(signal))

        try:
            result, first, last = await observe_paper_trial(
                trial, market, signal_from, journal, stop, baseline, persistence, instrument, started
            )
            if stop.is_set() or result.filled_orders == 0:
                raise PaperTrialFailure("research_trial_interrupted" if stop.is_set() else "research_trial_no_fills")
            finished = time_ns()
            evidence = journal.evidence_digest()
            report = evaluation.attach_paper_receipt(
                {
                    "environment": "internal_paper",
                    "artifact_sha256": evidence,
                    "finished_at_ms": finished // _MS,
                    "passed": True,
                    "start_ms": first // _MS,
                    "end_ms": last // _MS,
                    "samples": trial.observations,
                    "trades": result.filled_orders,
                    "net_return": float(result.equity / cash - 1),
                    "max_drawdown": float(result.drawdown),
                }
            )
            journal.complete(finished, evidence, report.canonical_json())
        except (Exception, asyncio.CancelledError) as error:
            protect_trial(journal, error)
            if isinstance(error, asyncio.CancelledError):
                raise
        return journal.status()


async def observe_paper_trial(
    trial: PaperTrialSpec,
    market: TrialMarket,
    signal_from: Callable[[PaperMarketSample], PaperSignal],
    journal: PaperTrialStore,
    stop: asyncio.Event,
    baseline: PaperConfig,
    persistence: PaperDatabase,
    instrument: InstrumentSpec,
    started: int,
) -> tuple[_Performance, int, int]:
    retry_seconds = trial.market_retry_seconds
    boot = await _fresh_sample(market, started, stop, retry_seconds)
    cash = baseline.fixtures[0].starting_balance
    fixture = PaperFixture(instrument, boot.depth, cash)
    admission = PaperAdmission(replace(baseline, fixture=fixture))
    performance = _Performance(cash, cash, cash)
    await admission.open(persistence)
    try:
        status = await admission.start()
        if not status.ready:
            raise PaperTrialFailure("research_paper_not_ready")
        first = await _fresh_sample(market, max(boot.depth.timestamp_ns, time_ns()), stop, retry_seconds)
        sample = first
        due_ms = boot.next_funding_ms
        previous_window = None
        for index in range(trial.observations):
            if stop.is_set():
                raise PaperTrialFailure("research_trial_interrupted")
            if index:
                if await _wait_for_stop(stop, trial.interval_seconds):
                    raise PaperTrialFailure("research_trial_interrupted")
                sample = await _fresh_sample(market, sample.depth.timestamp_ns, stop, retry_seconds)
            sample, settlement = await _funding_at_rollover(
                market, sample, due_ms, boot.funding_period_ms, stop, retry_seconds
            )
            due_ms = sample.next_funding_ms
            await _step(
                admission,
                journal,
                sample,
                instrument.symbol,
                signal_from,
                performance,
                index,
                sample.candles.digest != previous_window,
                settlement,
            )
            if index == 0:
                first = sample
            previous_window = sample.candles.digest
        if (await admission.stop()).state != "stopped":
            raise PaperTrialFailure("research_trial_native_stop_failed")
        return performance, first.depth.timestamp_ns, sample.depth.timestamp_ns
    finally:
        await admission.close()


async def _read_market[T](read: Callable[[], T], stop: asyncio.Event, *, budget_seconds: int, failure: str) -> T:
    deadline = monotonic() + budget_seconds
    delay = 1
    while not stop.is_set():
        try:
            value = await asyncio.to_thread(read)
        except ProviderUnavailable as error:
            code = str(error)
            issue = code if code in _MARKET_ISSUES else "unavailable"
        else:
            if not stop.is_set():
                return value
            break
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise PaperTrialFailure(failure, market_issue=issue)
        if await _wait_for_stop(stop, min(delay, remaining)):
            break
        if monotonic() >= deadline:
            raise PaperTrialFailure(failure, market_issue=issue)
        delay = min(2 * delay, 15)
    raise PaperTrialFailure("research_trial_interrupted")


async def _fresh_sample(
    market: TrialMarket, after_ns: int, stop: asyncio.Event, retry_seconds: int
) -> PaperMarketSample:
    def read() -> PaperMarketSample:
        sample = market.sample()
        if not after_ns < sample.depth.timestamp_ns <= time_ns():
            raise ProviderUnavailable("paper_sample_nonadvancing")
        return sample

    return await _read_market(read, stop, budget_seconds=retry_seconds, failure="research_market_sample_unavailable")


async def _funding_at_rollover(
    market: TrialMarket, sample: PaperMarketSample, due_ms: int, period_ms: int, stop: asyncio.Event, retry_seconds: int
) -> tuple[PaperMarketSample, PaperFundingSettlement | None]:
    due_ns = due_ms * _MS
    if sample.funding_period_ms != period_ms or period_ms <= 0:
        raise PaperTrialFailure("research_trial_funding_boundary")
    if sample.next_funding_ms == due_ms:
        if time_ns() < due_ns:
            return sample, None
        sample = await _fresh_sample(market, max(sample.depth.timestamp_ns, due_ns - 1), stop, retry_seconds)
    if sample.next_funding_ms != due_ms + period_ms or time_ns() < due_ns:
        raise PaperTrialFailure("research_trial_funding_boundary")
    settlement = await _read_market(
        lambda: market.funding(due_ms),
        stop,
        budget_seconds=max(20, retry_seconds),
        failure="research_trial_settled_funding_unavailable",
    )
    fresh = await _fresh_sample(market, max(sample.depth.timestamp_ns, due_ns - 1), stop, retry_seconds)
    if (
        settlement.symbol != fresh.depth.symbol
        or settlement.settled_at_ms != due_ms
        or fresh.funding_period_ms != period_ms
        or fresh.next_funding_ms != due_ms + period_ms
        or time_ns() >= fresh.next_funding_ms * _MS
    ):
        raise PaperTrialFailure("research_trial_funding_boundary")
    return fresh, settlement


async def _wait_for_stop(stop: asyncio.Event, seconds: float) -> bool:
    try:
        await asyncio.wait_for(stop.wait(), seconds)
    except TimeoutError:
        return False
    return True


async def _step(
    admission: PaperAdmission,
    journal: PaperTrialStore,
    sample: PaperMarketSample,
    symbol: str,
    signal_from: Callable[[PaperMarketSample], PaperSignal],
    performance: _Performance,
    index: int,
    archive_window: bool,
    settlement: PaperFundingSettlement | None,
) -> None:
    if sample.candles.symbol != symbol or sample.depth.symbol != symbol:
        raise PaperTrialFailure("research_sample_symbol_mismatch")
    funding = None if settlement is None else (journal, settlement)
    await admission.advance_research_market(sample.depth, sample.funding_rate, funding)
    _, native = await admission.planning_snapshot()
    signal = signal_from(sample)
    order = (
        _proposal(admission.config, sample, native, signal.target, index, signal.exposure_fraction)
        if signal.target is not None
        else None
    )
    filled = _ZERO
    record = None
    _require_funding_window(sample)
    if order is not None:
        record = await admission.settle_research_order(await admission.submit(order))
        filled = record.cumulative_filled
    durable, native = await admission.planning_snapshot()
    if native.market_timestamp_ns != sample.depth.timestamp_ns or durable.reservations or native.open_order_ids:
        raise PaperTrialFailure("research_paper_observation_unsettled")
    _require_funding_window(sample)
    performance.mark(native.equity, filled > 0)
    window: dict[str, object] = {}
    if archive_window:
        window["candles"] = [asdict(candle) for candle in sample.candles.candles]
    journal.sample(
        time_ns(),
        _json_fields(
            {
                "quote": asdict(sample.depth),
                "sequence": sample.sequence,
                "funding_rate": sample.funding_rate,
                "next_funding_ms": sample.next_funding_ms,
                "candle_window_end_ms": sample.candles.end_ms,
                "candle_sha256": sample.candles.digest,
                "signal": signal.facts,
                "command_id": None if record is None else record.id,
                "command_state": None if record is None else record.state.value,
                "filled_quantity": filled,
                "equity": native.equity,
                "balance": durable.balance,
                "cumulative_fees": durable.cumulative_fee,
                "position_quantity": native.position_quantity,
            }
            | window
        ),
    )


def _require_funding_window(sample: PaperMarketSample) -> None:
    if time_ns() >= sample.next_funding_ms * _MS:
        raise PaperTrialFailure("research_trial_funding_boundary")


def _proposal(
    config: PaperConfig,
    market: PaperMarketSample,
    native: PaperSnapshot,
    target: Decimal,
    index: int,
    exposure_fraction: Decimal,
) -> SubmitRequest | None:
    policy, quote = config.policy, market.depth
    if native.equity <= 0 or quote.symbol is None:
        raise PaperTrialFailure("research_equity_unavailable")
    if (
        not target.is_finite()
        or not -1 <= target <= 1
        or not exposure_fraction.is_finite()
        or not 0 < exposure_fraction <= 1
    ):
        raise PaperTrialFailure("research_exposure_invalid")
    target_cap = min(
        policy.max_order_notional,
        policy.max_position_notional,
        policy.max_account_exposure,
        native.equity * policy.max_concentration_fraction,
        native.equity * policy.max_correlated_exposure_fraction,
        native.equity * exposure_fraction,
    )
    position = native.position_quantity
    desired = target * target_cap / quote.ask
    if position * desired < 0:
        desired = _ZERO  # Complete a reduction before considering the opposite target in a fresh observation.
    delta = desired - position
    price, size = (quote.ask, quote.ask_size) if delta > 0 else (quote.bid, quote.bid_size)
    notional = min(abs(delta) * price, policy.max_order_notional, size * price * policy.max_liquidity_participation)
    request_id = f"trial-{index + 1}"
    mapped = map_exposure_delta(
        request_id=request_id,
        symbol=quote.symbol,
        delta_exposure=notional.copy_sign(delta) / native.equity,
        equity=native.equity,
        instrument=config.fixture_for(quote.symbol).instrument,
        depth=quote,
        now_ns=time_ns(),
        max_age_ns=policy.snapshot_ttl_ms * _MS,
    )
    if mapped is None:
        return None
    return SubmitRequest(
        environment="internal_paper",
        session_id=config.session_id,
        request_id=request_id,
        symbol=quote.symbol,
        side="buy" if delta > 0 else "sell",
        order_type="limit",
        quantity=decimal_text(mapped.intent.quantity),
        limit_price=decimal_text(mapped.intent.price_limit),
    )


def _json_fields(value: dict[str, object]) -> dict[str, object]:
    return json.loads(json.dumps(value, default=str, allow_nan=False))
