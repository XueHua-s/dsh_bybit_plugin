"""Build causal historical research windows and replay them with native matching."""

import hashlib
import json
import re
from bisect import bisect_right
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from importlib.metadata import version
from itertools import pairwise
from time import time_ns
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from quant_execution.bybit_klines import HOUR_MS, WINDOW
from quant_execution.historical import HistoricalResult, HistoricalStep, replay_history
from quant_execution.models import InstrumentSpec, Quote
from quant_strategies import Bar, MarketSnapshot, evaluate
from quant_strategies.advanced import DCA
from quant_strategies.families import STRATEGY_METADATA
from quant_strategies.passive import PASSIVE_STRATEGIES

from .research_dca import DcaSchedule
from .research_economics import native_economics
from .research_evaluation import EvaluationReport, OpaqueRef, TestnetSymbol, defaults_digest, implementation_digest
from .research_metrics import execution_trace, replay_metrics

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_NS_PER_MS = 1_000_000
_BPS = Decimal(10_000)
_NUMERIC_PATTERN = r"^-?[0-9]{1,18}(?:\.[0-9]{1,12})?$"
_NUMERIC = re.compile(_NUMERIC_PATTERN)
_DecimalText = Annotated[str, Field(pattern=_NUMERIC_PATTERN)]


def _decimal(value: object) -> Decimal:
    if not isinstance(value, str) or _NUMERIC.fullmatch(value) is None:
        raise ValueError("historical_decimal_string_required")
    return Decimal(value)


_PARSE_DECIMAL = BeforeValidator(_decimal, json_schema_input_type=_DecimalText)
_Positive = Annotated[Decimal, _PARSE_DECIMAL, Field(gt=0, le=1_000_000_000)]
_Nonnegative = Annotated[Decimal, _PARSE_DECIMAL, Field(ge=0, le=1_000_000_000)]
_Fraction = Annotated[Decimal, _PARSE_DECIMAL, Field(gt=0, le=1)]
_CostBps = Annotated[Decimal, _PARSE_DECIMAL, Field(ge=0, le=500)]
_Time = Annotated[int, Field(gt=0, le=2**53 - 1)]
_Bars = Annotated[int, Field(ge=30, le=1024)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class _Candle(_Model):
    start_ms: _Time
    open: _Positive
    high: _Positive
    low: _Positive
    close: _Positive
    volume: _Nonnegative

    @model_validator(mode="after")
    def ohlc(self) -> Self:
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close):
            raise ValueError("historical_candle_ohlc_invalid")
        return self


class _Funding(_Model):
    timestamp_ms: _Time
    rate: Annotated[Decimal, _PARSE_DECIMAL, Field(ge=Decimal("-0.1"), le=Decimal("0.1"))]


class _Instrument(_Model):
    price_increment: _Positive
    size_increment: _Positive
    min_quantity: _Positive
    max_quantity: _Positive
    min_notional: _Positive

    @model_validator(mode="after")
    def aligned_quantities(self) -> Self:
        if self.min_quantity > self.max_quantity or any(
            quantity % self.size_increment for quantity in (self.min_quantity, self.max_quantity)
        ):
            raise ValueError("historical_size_rules_invalid")
        return self


class _Costs(_Model):
    initial_cash: _Positive
    taker_fee_bps: _CostBps
    maker_fee_bps: _CostBps
    half_spread_bps: _CostBps
    slippage_bps: _CostBps
    market_impact_bps: _CostBps
    depth_fraction: _Fraction
    max_depth_quantity: _Positive
    exposure_fraction: _Fraction
    delay_hours: Annotated[int, Field(ge=1, le=24)]


class _Split(_Model):
    historical_bars: _Bars
    holdout_bars: _Bars
    fold_bars: _Bars
    folds: Annotated[int, Field(ge=2, le=16)]


class HistoricalInput(_Model):
    format_version: Literal[1]
    symbol: TestnetSymbol
    dataset_version: OpaqueRef
    source: Literal["bybit_testnet_public", "bybit_demo_archive", "offline_fixture"]
    funding_interval_hours: Annotated[int, Field(ge=1, le=24)]
    funding: Annotated[list[_Funding], Field(min_length=1, max_length=4096)]
    candles: Annotated[list[_Candle], Field(min_length=WINDOW + 122, max_length=4096)]
    instrument: _Instrument
    costs: _Costs
    splits: _Split

    @property
    def first_replay_index(self) -> int:
        return WINDOW + self.costs.delay_hours

    def require_closed(self) -> None:
        if self.candles[-1].start_ms + HOUR_MS > time_ns() // _NS_PER_MS:
            raise ValueError("historical_candle_not_closed")

    @model_validator(mode="after")
    def complete_series(self) -> Self:
        first, last = self.candles[0].start_ms, self.candles[-1].start_ms
        period = self.funding_interval_hours * HOUR_MS
        start = (first + period - 1) // period * period
        if first % HOUR_MS or any(right.start_ms - left.start_ms != HOUR_MS for left, right in pairwise(self.candles)):
            raise ValueError("historical_candles_unaligned")
        if tuple(item.timestamp_ms for item in self.funding) != tuple(range(start, last + 1, period)):
            raise ValueError("historical_funding_coverage_incomplete")
        expected = (
            self.first_replay_index
            + self.splits.historical_bars
            + self.splits.holdout_bars
            + (self.splits.fold_bars * self.splits.folds)
            + 1
        )
        if len(self.candles) != expected:
            raise ValueError("historical_split_coverage_mismatch")
        return self


@dataclass(frozen=True, slots=True)
class ReplayWindow:
    phase: str
    first: int
    end: int
    train_first: int | None = None


@dataclass(frozen=True, slots=True)
class ResearchDraft:
    hypothesis: str
    isolation: dict[str, object]
    confidence: float
    regimes: list[str]


@dataclass(frozen=True, slots=True)
class WindowEvidence:
    phase: str
    start_ms: int
    end_ms: int
    samples: int
    signal_ready_samples: int
    trace_sha256: str
    metrics: dict[str, int | float | bool | None]
    train_start_ms: int | None
    train_end_ms: int | None

    def receipt(self, artifact_sha256: str, finished_at_ms: int) -> dict[str, object]:
        return {
            "artifact_sha256": artifact_sha256,
            "finished_at_ms": finished_at_ms,
            "passed": self.signal_ready_samples == self.samples and not self.metrics["historical_equity_impaired"],
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "samples": self.samples,
            "trades": self.metrics["filled_orders"],
            "net_return": self.metrics["net_return"],
            "max_drawdown": self.metrics["max_drawdown"],
        }


def _split_windows(job: HistoricalInput) -> tuple[ReplayWindow, ...]:
    start, split = job.first_replay_index, job.splits
    holdout = start + split.historical_bars
    first_fold = holdout + split.holdout_bars
    history = ReplayWindow("backtest", start, holdout)
    oos = ReplayWindow("out_of_sample", holdout, first_fold)
    folds = tuple(
        ReplayWindow("walk_forward", begin, begin + split.fold_bars, begin - job.costs.delay_hours - WINDOW)
        for begin in range(first_fold, len(job.candles) - 1, split.fold_bars)
    )
    return history, oos, *folds, ReplayWindow("native", start, len(job.candles) - 1)


def artifact_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False, default=str)


def artifact_digest(value: object) -> str:
    return hashlib.sha256(artifact_json(value).encode("ascii")).hexdigest()


def _step_book(job: HistoricalInput, index: int) -> Quote:
    candle, previous = job.candles[index], job.candles[index - 1]
    rules, costs = job.instrument, job.costs
    friction = (costs.half_spread_bps + costs.slippage_bps + costs.market_impact_bps) / _BPS
    bid_units = (candle.open * (1 - friction) / rules.price_increment).to_integral_value(rounding=ROUND_FLOOR)
    ask_units = (candle.open * (1 + friction) / rules.price_increment).to_integral_value(rounding=ROUND_CEILING)
    depth = min(previous.volume * costs.depth_fraction, costs.max_depth_quantity)
    units = (depth / rules.size_increment).to_integral_value(rounding=ROUND_FLOOR)
    bid, ask = bid_units * rules.price_increment, ask_units * rules.price_increment
    return Quote(bid, ask, units * rules.size_increment, candle.start_ms * _NS_PER_MS)


def _strategy_steps(
    job: HistoricalInput,
    strategy_id: str,
    settings: Mapping[str, int | float] | None = None,
    *,
    through_index: int | None = None,
) -> tuple[dict[int, HistoricalStep], int]:
    terminal = len(job.candles) - 1 if through_index is None else through_index
    if not job.first_replay_index < terminal < len(job.candles):
        raise ValueError("historical_replay_extent_invalid")
    signal_candles = () if strategy_id == DCA else job.candles[:terminal]
    bars = tuple(
        Bar(
            _EPOCH + timedelta(milliseconds=row.start_ms),
            float(row.open),
            float(row.high),
            float(row.low),
            float(row.close),
            float(row.volume),
        )
        for row in signal_candles
    )
    funding = {
        item.timestamp_ms: item.rate for item in job.funding if item.timestamp_ms <= job.candles[terminal].start_ms
    }
    funding_times = tuple(funding)
    steps: dict[int, HistoricalStep] = {}
    ready_count = 0
    for index in range(job.first_replay_index, terminal + 1):
        candle = job.candles[index]
        target = None
        if index < terminal and strategy_id != DCA:
            cutoff = index - job.costs.delay_hours
            known = bisect_right(funding_times, job.candles[cutoff].start_ms) - 1
            rate = None if known < 0 else float(funding[funding_times[known]])
            snapshot = MarketSnapshot(bars[cutoff - WINDOW : cutoff], rate)
            signal = evaluate(strategy_id, snapshot, settings)
            if signal.ready:
                target = Decimal(str(signal.target_exposure))
                ready_count += 1
        steps[index] = HistoricalStep(
            _step_book(job, index), candle.open, target, funding.get(candle.start_ms, Decimal(0))
        )
    return steps, ready_count


def _window_evidence(
    interval: ReplayWindow,
    job: HistoricalInput,
    instrument: InstrumentSpec,
    steps: Mapping[int, HistoricalStep],
    dca: DcaSchedule | None = None,
) -> tuple[WindowEvidence, HistoricalResult]:
    terminal = steps[interval.end]
    active = tuple(steps[index] for index in range(interval.first, interval.end))
    if dca is not None:
        active = dca.apply(active)
    run = replay_history(
        instrument,
        (
            *active,
            HistoricalStep(terminal.quote, terminal.mark, None, terminal.funding_rate),
        ),
        initial_cash=job.costs.initial_cash,
        exposure_fraction=job.costs.exposure_fraction,
    )
    return WindowEvidence(
        interval.phase,
        job.candles[interval.first].start_ms,
        job.candles[interval.end].start_ms,
        interval.end - interval.first,
        sum(step.target is not None or step.buy_budget is not None for step in active),
        artifact_digest(execution_trace(run)),
        replay_metrics(run, job.costs.initial_cash, slippage_bps=job.costs.slippage_bps),
        None if interval.train_first is None else job.candles[interval.train_first].start_ms,
        None if interval.train_first is None else job.candles[interval.first - job.costs.delay_hours].start_ms,
    ), run


def _replay_instrument(job: HistoricalInput) -> InstrumentSpec:
    rules = job.instrument
    return InstrumentSpec(
        job.symbol,
        job.symbol.removesuffix("USDT"),
        rules.price_increment,
        rules.size_increment,
        rules.min_quantity,
        rules.max_quantity,
        rules.min_notional,
        maker_fee=job.costs.maker_fee_bps / _BPS,
        taker_fee=job.costs.taker_fee_bps / _BPS,
    )


def _replay_identity(job: HistoricalInput, strategy_id: str, instrument: InstrumentSpec) -> dict[str, object]:
    definition = next((item for item in STRATEGY_METADATA if item.strategy_id == strategy_id), None)
    if definition is None:
        raise ValueError("historical_strategy_unknown")
    if "1h" not in definition.timeframes:
        raise ValueError("historical_strategy_requires_non_candle_inputs")
    return {
        "format_version": 1,
        "symbol": job.symbol,
        "dataset_version": job.dataset_version,
        "strategy_id": definition.strategy_id,
        "version": definition.version,
        "source_repository": definition.source_repository,
        "license": definition.license,
        "implementation_sha256": implementation_digest(),
        "defaults_sha256": defaults_digest(strategy_id),
        **_market_digests(job, instrument),
    }


def _market_digests(job: HistoricalInput, instrument: InstrumentSpec) -> dict[str, str]:
    return {
        "data_sha256": artifact_digest(job.model_dump(mode="json", exclude={"instrument", "costs", "splits"})),
        "cost_model_sha256": artifact_digest(
            {
                "model": "hourly_open_ioc_v1",
                "instrument": asdict(instrument),
                "costs": job.costs.model_dump(mode="json"),
            }
        ),
    }


class HistoricalReplay:
    """A causal market series prepared for one fixed strategy configuration."""

    def __init__(
        self,
        job: HistoricalInput,
        strategy_id: str,
        settings: Mapping[str, int | float] | None = None,
        *,
        through_index: int | None = None,
    ) -> None:
        if strategy_id in PASSIVE_STRATEGIES:
            raise ValueError("passive_strategy_requires_order_tape")
        job.require_closed()
        self._job = job
        self._instrument = _replay_instrument(job)
        self.identity = _replay_identity(job, strategy_id, self._instrument)
        self.engine_version = version("nautilus_trader")
        self._steps, self.ready_count = _strategy_steps(job, strategy_id, settings, through_index=through_index)
        self._dca = (
            DcaSchedule(job.costs.initial_cash, job.costs.exposure_fraction, settings) if strategy_id == DCA else None
        )
        if self._dca is not None:
            self.identity["schedule_sha256"] = artifact_digest(self._dca.evidence())
            self.ready_count = self._dca.planned(len(self._steps) - 1)

    def measure(self, window: ReplayWindow) -> tuple[WindowEvidence, HistoricalResult]:
        if not self._job.first_replay_index <= window.first < window.end - 1 or window.end not in self._steps:
            raise ValueError("historical_replay_window_invalid")
        return _window_evidence(window, self._job, self._instrument, self._steps, self._dca)

    def measure_partitions(self) -> Iterator[tuple[WindowEvidence, HistoricalResult]]:
        return (self.measure(window) for window in _split_windows(self._job))

    def targets(self, window: ReplayWindow) -> tuple[Decimal | None, ...]:
        return tuple(self._steps[index].target for index in range(window.first, window.end))

    def assumptions(self) -> dict[str, object]:
        return {
            "model": "hourly_open_ioc_v1",
            "instrument": self._job.instrument.model_dump(mode="json"),
            "costs": self._job.costs.model_dump(mode="json"),
            "splits": self._job.splits.model_dump(),
            "funding_interval_hours": self._job.funding_interval_hours,
            **({"contribution_schedule": self._dca.evidence()} if self._dca is not None else {}),
        }


def market_input_digests(job: HistoricalInput) -> dict[str, str]:
    return _market_digests(job, _replay_instrument(job))


def replay_research_targets(
    job: HistoricalInput, window: ReplayWindow, targets: Mapping[int, Decimal]
) -> tuple[WindowEvidence, HistoricalResult]:
    """Apply explicit research exposures to the same offline fill and cost model."""
    expected = range(window.first, window.end)
    if (
        not job.first_replay_index <= window.first < window.end - 1
        or window.end >= len(job.candles)
        or set(targets) != set(expected)
    ):
        raise ValueError("historical_research_target_coverage")
    funding = {item.timestamp_ms: item.rate for item in job.funding}
    steps = {
        index: HistoricalStep(
            _step_book(job, index),
            job.candles[index].open,
            targets.get(index),
            funding.get(job.candles[index].start_ms, Decimal(0)),
        )
        for index in range(window.first, window.end + 1)
    }
    return _window_evidence(window, job, _replay_instrument(job), steps)


def run_historical_experiment(
    job: HistoricalInput, strategy_id: str, *, draft: ResearchDraft | None = None
) -> dict[str, object]:
    started = time_ns() // _NS_PER_MS
    if draft is not None:
        if strategy_id == DCA:
            raise ValueError("dca_requires_offline_research")
        isolated_at = draft.isolation.get("finished_at_ms")
        if type(isolated_at) is not int or isolated_at > started:
            raise ValueError("historical_isolation_receipt_not_ready")
    replay = HistoricalReplay(job, strategy_id)
    windows = list(replay.measure_partitions())
    identity, engine_version = replay.identity, replay.engine_version
    finished = time_ns() // _NS_PER_MS
    report_windows = []
    for item, _ in windows:
        document = asdict(item)
        document["artifact_sha256"] = artifact_digest([identity, engine_version, document])
        report_windows.append(document)
    result = {
        **identity,
        "engine": "nautilus_trader",
        "engine_version": engine_version,
        "source": job.source,
        "assumptions": replay.assumptions(),
        "signal_ready_samples": replay.ready_count,
        "windows": report_windows,
        "final_trace": execution_trace(windows[-1][1]),
    }
    if draft is not None:
        economics = native_economics(job, [item for item, _ in windows])
        receipts = [
            item.receipt(row["artifact_sha256"], finished) | {"economics_sha256": economics.digest()}
            for (item, _), row in zip(windows, report_windows, strict=True)
        ]
        backtest, oos, *folds, native = receipts
        score = windows[1][0].metrics["hourly_sharpe_annualized"]
        expected_bps = (
            job.costs.taker_fee_bps + job.costs.half_spread_bps + job.costs.slippage_bps + job.costs.market_impact_bps
        )
        report = EvaluationReport.model_validate(
            {
                **identity,
                "hypothesis": draft.hypothesis,
                "market": "linear",
                "interval": "1h",
                "model_version": "deterministic-built-in",
                "isolated": draft.isolation,
                "economics": economics.model_dump(mode="json"),
                "backtest": backtest,
                "out_of_sample": {
                    **oos,
                    "score": None if score is None else max(-100, min(100, score)),
                    "confidence": draft.confidence,
                    "expected_cost_bps": float(expected_bps),
                    "regimes": draft.regimes,
                },
                "walk_forward": [
                    receipt | {"train_start_ms": row["train_start_ms"], "train_end_ms": row["train_end_ms"]}
                    for receipt, row in zip(folds, report_windows[2:-1], strict=True)
                ],
                "native": {**native, "engine": "nautilus_trader"},
            }
        )
        result["evaluation"] = report.model_dump(mode="json")
    return result
