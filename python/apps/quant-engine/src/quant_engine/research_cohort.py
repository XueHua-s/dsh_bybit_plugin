"""Freeze public instrument membership before comparative native replay."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import time_ns
from typing import Annotated, Literal, Self

from pydantic import Field, field_serializer, model_validator
from quant_execution.bybit_klines import HOUR_MS, WINDOW
from quant_execution.bybit_paper_market import BybitPaperMarket
from quant_strategies.families import STRATEGY_METADATA
from quant_strategies.passive import PASSIVE_STRATEGIES

from .instrument_catalog import InstrumentCatalog
from .research_evaluation import Digest, OpaqueRef, TestnetSymbol
from .research_files import publish_file_once
from .research_history import HistoricalInput, HistoricalReplay, _Costs, _Split, _Time, artifact_digest, artifact_json
from .research_history_capture import cost_document, history_document
from .research_venue_archive import ArchiveModel

MAX_COHORT_MEMBERS = 8
_MIN_COHORT_MEMBERS = 2
_MAX_TRADING_SYMBOLS = 3_000
_PAGE_ROWS = 100
_NS_PER_MS = 1_000_000
_HOURLY_STRATEGIES = frozenset(item.strategy_id for item in STRATEGY_METADATA if "1h" in item.timeframes).difference(
    PASSIVE_STRATEGIES
)


class CohortEvidenceError(ValueError):
    """A fixed reason that is safe to show at the research CLI boundary."""


class CohortStudySpec(ArchiveModel):
    format_version: Literal[1]
    members: Annotated[list[TestnetSymbol], Field(min_length=_MIN_COHORT_MEMBERS, max_length=MAX_COHORT_MEMBERS)]
    strategies: Annotated[list[OpaqueRef], Field(min_length=1, max_length=8)]
    costs: _Costs
    splits: _Split

    @field_serializer("costs")
    def _serialize_costs(self, costs: _Costs) -> dict[str, str | int]:
        return cost_document(costs)

    @property
    def bars(self) -> int:
        split = self.splits
        return (
            WINDOW
            + self.costs.delay_hours
            + split.historical_bars
            + split.holdout_bars
            + split.fold_bars * split.folds
            + 1
        )

    @model_validator(mode="after")
    def validate_declaration(self) -> Self:
        if len(set(self.members)) != len(self.members):
            raise ValueError("cohort_duplicate_member")
        if len(set(self.strategies)) != len(self.strategies) or not _HOURLY_STRATEGIES.issuperset(self.strategies):
            raise ValueError("cohort_invalid_strategies")
        if self.bars > 4096:
            raise ValueError("cohort_window_too_large")
        return self


class FrozenCohort(ArchiveModel):
    format_version: Literal[1]
    environment: Literal["testnet"]
    source: Literal["bybit_v5_public_instruments"]
    observed_at_ms: _Time
    trading_symbols: Annotated[
        list[TestnetSymbol], Field(min_length=_MIN_COHORT_MEMBERS, max_length=_MAX_TRADING_SYMBOLS)
    ]
    spec: CohortStudySpec
    artifact_sha256: Digest

    @property
    def first_signal_cutoff_ms(self) -> int:
        return (self.observed_at_ms // HOUR_MS + 1) * HOUR_MS

    @property
    def first_bar_ms(self) -> int:
        return self.first_signal_cutoff_ms - WINDOW * HOUR_MS

    @property
    def end_ms(self) -> int:
        return self.first_bar_ms + self.spec.bars * HOUR_MS

    @model_validator(mode="after")
    def verify_freeze(self) -> Self:
        roster = set(self.trading_symbols)
        if self.trading_symbols != sorted(roster) or not roster.issuperset(self.spec.members):
            raise ValueError("cohort_roster_inconsistent")
        if self.first_bar_ms <= 0 or self.end_ms > 2**53 - 1:
            raise ValueError("cohort_window_invalid")
        if artifact_digest(self.model_dump(mode="json", exclude={"artifact_sha256"})) != self.artifact_sha256:
            raise ValueError("cohort_digest_mismatch")
        return self

    def scope(self) -> dict[str, object]:
        return {
            "cohort_sha256": self.artifact_sha256,
            "observed_at_ms": self.observed_at_ms,
            "trading_symbol_count": len(self.trading_symbols),
            "members": self.spec.members,
            "strategies": self.spec.strategies,
            "first_signal_cutoff_ms": self.first_signal_cutoff_ms,
            "first_bar_ms": self.first_bar_ms,
            "end_ms_exclusive": self.end_ms,
        }


class CohortArchive(ArchiveModel):
    format_version: Literal[1]
    cohort_sha256: Digest
    series: Annotated[list[HistoricalInput], Field(min_length=_MIN_COHORT_MEMBERS, max_length=MAX_COHORT_MEMBERS)]


def freeze_cohort(spec: CohortStudySpec, destination: Path, catalog: InstrumentCatalog) -> dict[str, object]:
    page = catalog.page("linear", _PAGE_ROWS, None)
    observed, first = page.observed_at_ms, page
    instruments = list(first.instruments)
    while page.next_cursor is not None:
        page = catalog.page("linear", _PAGE_ROWS, page.next_cursor)
        if not page.instruments or len(instruments) + len(page.instruments) > _MAX_TRADING_SYMBOLS:
            raise CohortEvidenceError("cohort_catalogue_incomplete")
        if page.observed_at_ms != observed:
            raise CohortEvidenceError("cohort_catalogue_changed")
        instruments.extend(page.instruments)
    trading = sorted(entry.symbol for entry in instruments if entry.status == "Trading")
    if not set(trading).issuperset(spec.members):
        raise CohortEvidenceError("cohort_member_not_trading")
    body = {
        "format_version": 1,
        "environment": first.environment,
        "source": first.source,
        "observed_at_ms": observed,
        "trading_symbols": trading,
        "spec": spec.model_dump(mode="json"),
    }
    sealed = body | {"artifact_sha256": artifact_digest(body)}
    cohort = FrozenCohort.model_validate(sealed)
    publish_file_once(destination, (artifact_json(sealed) + "\n").encode("ascii"))
    return cohort.scope()


def _validate_replay_inputs(cohort: FrozenCohort, series: list[HistoricalInput]) -> dict[str, HistoricalInput]:
    members = cohort.spec.members
    by_symbol = {job.symbol: job for job in series}
    if len(series) != len(members) or set(by_symbol) != set(members):
        raise CohortEvidenceError("cohort_members_incomplete_or_substituted")
    for job in series:
        if job.source != "bybit_testnet_public":
            raise CohortEvidenceError("cohort_market_source_mismatch")
        if job.costs != cohort.spec.costs or job.splits != cohort.spec.splits:
            raise CohortEvidenceError("cohort_assumptions_mismatch")
        if job.candles[0].start_ms != cohort.first_bar_ms or job.candles[-1].start_ms + HOUR_MS != cohort.end_ms:
            raise CohortEvidenceError("cohort_window_mismatch")
        job.require_closed()
    return by_symbol


def collect_cohort(cohort: FrozenCohort, destination: Path) -> dict[str, object]:
    if cohort.end_ms > time_ns() // _NS_PER_MS:
        raise CohortEvidenceError("cohort_window_open")
    spec = cohort.spec

    def collect(symbol: str) -> dict[str, object]:
        history = BybitPaperMarket(symbol).history(cohort.first_bar_ms, cohort.end_ms)
        return history_document(history, symbol, cohort.end_ms, spec.costs, spec.splits)

    with ThreadPoolExecutor(max_workers=4) as pool:
        document = {
            "format_version": 1,
            "cohort_sha256": cohort.artifact_sha256,
            "series": list(pool.map(collect, spec.members)),
        }
    archive = CohortArchive.model_validate(document)
    _validate_replay_inputs(cohort, archive.series)
    encoded = (artifact_json(document) + "\n").encode("ascii")
    publish_file_once(destination, encoded)
    return cohort.scope() | {"archive_bytes_sha256": sha256(encoded).hexdigest(), "candles_per_member": spec.bars}


def replay_cohort(cohort: FrozenCohort, series: list[HistoricalInput]) -> dict[str, object]:
    by_symbol = _validate_replay_inputs(cohort, series)
    results = []
    for strategy in cohort.spec.strategies:
        for symbol in cohort.spec.members:
            replay = HistoricalReplay(by_symbol[symbol], strategy)
            results.append(
                {
                    **replay.identity,
                    "engine_version": replay.engine_version,
                    "windows": [asdict(window) for window, _ in replay.measure_partitions()],
                }
            )
    report: dict[str, object] = {
        "format_version": 1,
        "purpose": "frozen_cohort_research",
        "engine": "nautilus_trader",
        **cohort.scope(),
        "costs": cost_document(cohort.spec.costs),
        "splits": cohort.spec.splits.model_dump(mode="json"),
        "results": results,
    }
    return report | {"artifact_sha256": artifact_digest(report)}
