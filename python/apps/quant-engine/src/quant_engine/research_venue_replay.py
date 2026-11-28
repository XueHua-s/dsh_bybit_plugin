"""Replay sealed dealer-independent venue snapshots in the common Nautilus IOC engine."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator
from quant_execution.historical import HistoricalStep, replay_history
from quant_execution.models import InstrumentSpec, Quote
from quant_strategies import evaluate
from quant_strategies.venue_rules import VENUE_RULES

from .bybit_operator_frame import parse_json_object
from .research_evaluation import defaults_digest, implementation_digest
from .research_files import read_file
from .research_history import _PARSE_DECIMAL, _CostBps, _Fraction, _Instrument, _Positive, artifact_digest
from .research_metrics import execution_trace, replay_metrics
from .research_venue_archive import ArchiveModel, Timestamp, VenueArchive, VenueArchiveSample

_BPS = Decimal(10_000)
_ZERO = Decimal(0)
_NS_PER_MS = 1_000_000
_MODEL = "observed_touch_delayed_ioc_v1"
_Count = Annotated[int, Field(ge=2, le=1024)]


class VenueReplayCosts(ArchiveModel):
    initial_cash: _Positive
    maker_fee_bps: _CostBps
    taker_fee_bps: _CostBps
    slippage_bps: _CostBps
    market_impact_bps: _CostBps
    depth_fraction: _Fraction
    max_depth_quantity: _Positive
    exposure_fraction: _Fraction
    delay_ms: Annotated[int, Field(ge=1, le=60_000)]


class VenueReplaySplits(ArchiveModel):
    development_samples: _Count
    holdout_samples: _Count
    fold_samples: _Count
    folds: Annotated[int, Field(ge=2, le=16)]

    @property
    def total_samples(self) -> int:
        return self.development_samples + self.holdout_samples + self.fold_samples * self.folds


class VenueFundingSettlement(ArchiveModel):
    timestamp_ms: Timestamp
    rate: Annotated[Decimal, _PARSE_DECIMAL, Field(ge=Decimal("-0.1"), le=Decimal("0.1"))]
    mark: _Positive


class VenueReplaySpec(ArchiveModel):
    format_version: Literal[1]
    strategies: Annotated[tuple[str, ...], Field(min_length=1, max_length=5)]
    instrument: _Instrument
    costs: VenueReplayCosts
    splits: VenueReplaySplits
    funding_interval_minutes: Annotated[int, Field(ge=60, le=1440)]
    settled_funding: Annotated[tuple[VenueFundingSettlement, ...], Field(max_length=72)]

    @model_validator(mode="after")
    def valid_assumptions(self) -> Self:
        if (
            len(set(self.strategies)) != len(self.strategies)
            or not set(self.strategies) <= VENUE_RULES.keys()
            or self.funding_interval_minutes % 60
        ):
            raise ValueError("venue_replay_assumptions_invalid")
        return self


def load_venue_spec(path: Path) -> VenueReplaySpec:
    raw = read_file(path, 65_536)
    parse_json_object(raw)
    return VenueReplaySpec.model_validate_json(raw)


@dataclass(frozen=True, slots=True)
class _Window:
    phase: str
    first: int
    end: int


def _windows(splits: VenueReplaySplits) -> tuple[_Window, ...]:
    holdout = splits.development_samples
    folds = holdout + splits.holdout_samples
    return (
        _Window("development", 0, holdout),
        _Window("out_of_sample", holdout, folds),
        *(
            _Window("walk_forward", start, start + splits.fold_samples)
            for start in range(folds, splits.total_samples, splits.fold_samples)
        ),
        _Window("native", 0, splits.total_samples),
    )


def _funding_steps(spec: VenueReplaySpec, times: tuple[int, ...]) -> dict[int, VenueFundingSettlement]:
    period = spec.funding_interval_minutes * 60_000
    first_settlement = (times[0] + period - 1) // period * period
    actual = tuple(row.timestamp_ms for row in spec.settled_funding)
    expected = tuple(range(first_settlement, times[-1] + 1, period))
    if actual != expected:
        raise ValueError("venue_replay_settled_funding_incomplete")
    return {bisect_left(times, row.timestamp_ms): row for row in spec.settled_funding}


def _quote(sample: VenueArchiveSample, spec: VenueReplaySpec, *, novel: bool) -> tuple[Quote, Decimal]:
    book = sample.execution_book()
    rules, costs = spec.instrument, spec.costs
    if book.best_bid % rules.price_increment or book.best_ask % rules.price_increment:
        raise ValueError("venue_replay_book_tick_mismatch")
    impact = (costs.slippage_bps + costs.market_impact_bps) / _BPS
    bid_units = (book.best_bid * (1 - impact) / rules.price_increment).to_integral_value(rounding=ROUND_FLOOR)
    ask_units = (book.best_ask * (1 + impact) / rules.price_increment).to_integral_value(rounding=ROUND_CEILING)
    depth = min(book.bid_sizes[0], book.ask_sizes[0]) * costs.depth_fraction
    depth = min(depth, costs.max_depth_quantity) if novel else _ZERO
    lots = (depth / rules.size_increment).to_integral_value(rounding=ROUND_FLOOR)
    if bid_units <= 0:
        raise ValueError("venue_replay_adjusted_price_invalid")
    quote = Quote(
        bid_units * rules.price_increment,
        ask_units * rules.price_increment,
        lots * rules.size_increment,
        sample.captured_at_ms * _NS_PER_MS,
    )
    return quote, (book.best_bid + book.best_ask) / 2


class VenueReplay:
    """Prepare one immutable input and identical simulated books for strategy comparisons."""

    def __init__(self, archive: VenueArchive, spec: VenueReplaySpec) -> None:
        if len(archive.samples) != spec.splits.total_samples + 1:
            raise ValueError("venue_replay_partition_coverage_mismatch")
        self.archive = archive
        self.spec = spec
        self.times = tuple(sample.captured_at_ms for sample in archive.samples)
        self.book_times = tuple(sample.execution_book().event_time_ms for sample in archive.samples)
        self.funding = _funding_steps(spec, self.times)
        self.quotes = tuple(
            _quote(sample, spec, novel=index == 0 or self.book_times[index] > self.book_times[index - 1])
            for index, sample in enumerate(archive.samples)
        )
        rules = spec.instrument
        self.instrument = InstrumentSpec(
            archive.symbol,
            archive.symbol.removesuffix("USDT"),
            rules.price_increment,
            rules.size_increment,
            rules.min_quantity,
            rules.max_quantity,
            rules.min_notional,
            maker_fee=spec.costs.maker_fee_bps / _BPS,
            taker_fee=spec.costs.taker_fee_bps / _BPS,
        )

    def steps(
        self, window: _Window, exposures: tuple[Decimal | None, ...]
    ) -> tuple[tuple[HistoricalStep, ...], tuple[int | None, ...]]:
        steps: list[HistoricalStep] = []
        signaled_at: list[int | None] = []
        for index in range(window.first, window.end + 1):
            quote, mark = self.quotes[index]
            target = None
            observed_at = None
            cutoff = self.book_times[index] - self.spec.costs.delay_ms
            source = bisect_right(self.times, cutoff, lo=window.first, hi=index) - 1
            if index < window.end and source >= window.first and exposures[source] is not None:
                target = exposures[source]
                observed_at = self.times[source]
            settled = self.funding.get(index)
            steps.append(
                HistoricalStep(
                    quote,
                    mark,
                    target,
                    _ZERO if settled is None else settled.rate,
                    None if settled is None else settled.mark,
                )
            )
            signaled_at.append(observed_at)
        return tuple(steps), tuple(signaled_at)

    def compare_strategy(self, strategy: str, identity: dict[str, object]) -> dict[str, object]:
        signals = tuple(evaluate(strategy, sample.observation) for sample in self.archive.samples)
        exposures = tuple(Decimal(str(signal.target_exposure)) if signal.ready else None for signal in signals)
        windows = []
        trace: dict[str, object] = {}
        for window in _windows(self.spec.splits):
            steps, decisions = self.steps(window, exposures)
            result = replay_history(
                self.instrument,
                steps,
                initial_cash=self.spec.costs.initial_cash,
                exposure_fraction=self.spec.costs.exposure_fraction,
            )
            trace = execution_trace(result) | {
                "decisions": [
                    {
                        "captured_at_ms": self.times[index],
                        "book_event_ms": self.book_times[index],
                        "decision_captured_at_ms": decision,
                        "target": step.target,
                        "depth": step.quote.size,
                    }
                    for index, (step, decision) in enumerate(zip(steps, decisions, strict=True), start=window.first)
                ]
            }
            evidence = {
                "phase": window.phase,
                "start_ms": self.times[window.first],
                "end_ms": self.times[window.end],
                "samples": window.end - window.first,
                "signal_ready_samples": sum(step.target is not None for step in steps[:-1]),
                "executable_samples": sum(step.target is not None and step.quote.size > 0 for step in steps[:-1]),
                "trace_sha256": artifact_digest(trace),
                "metrics": replay_metrics(
                    result, self.spec.costs.initial_cash, slippage_bps=self.spec.costs.slippage_bps, hourly=False
                ),
            }
            windows.append(evidence | {"artifact_sha256": artifact_digest([identity, strategy, evidence])})
        return {
            "strategy_id": strategy,
            "defaults_sha256": defaults_digest(strategy),
            "windows": windows,
            "native_trace": trace,
        }

    def compare(self, archive_digest: str, strategies: tuple[str, ...]) -> dict[str, object]:
        if not strategies or not set(strategies) <= set(self.spec.strategies):
            raise ValueError("venue_replay_strategy_unconfigured")
        document = self.spec.model_dump(mode="json")
        identity = self.archive.identity(archive_digest) | {
            "model": _MODEL,
            "engine": "nautilus_trader",
            "engine_version": version("nautilus_trader"),
            "spec_sha256": artifact_digest(document),
            "implementation_sha256": implementation_digest(),
        }
        return identity | {
            "assumptions": document,
            "research_only": True,
            "deployment_eligible": False,
            "strategies": [self.compare_strategy(strategy, identity) for strategy in strategies],
        }


def run_venue_replay(archive: VenueArchive, archive_digest: str, spec: VenueReplaySpec) -> dict[str, object]:
    return VenueReplay(archive, spec).compare(archive_digest, spec.strategies)
