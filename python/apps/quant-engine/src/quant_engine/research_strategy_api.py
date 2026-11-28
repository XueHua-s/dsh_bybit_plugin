"""Local research catalogue and runs. The caller can select identities only."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from quant_execution.bybit_klines import HOUR_MS
from quant_strategies.metadata import StrategyRecord

from .builtin_strategies import register_builtin_strategies
from .bybit_operator_frame import parse_json_object
from .research_backtest_results import BacktestResults
from .research_evaluation import OpaqueRef
from .research_history import HistoricalInput, artifact_digest, market_input_digests, run_historical_experiment
from .research_parquet import historical_bytes
from .research_passive_datasets import PassiveDataset
from .research_strategy_models import (
    StrategyBacktestRequest,
    StrategyCatalog,
    StrategyDataset,
    StrategyDetail,
    StrategyEntry,
    StrategyField,
    StrategyMetric,
    StrategyRef,
    StrategySetting,
    StrategyStudy,
)
from .research_strategy_reports import StrategyMeasurement, measure_replay
from .research_venue_datasets import VenueDataset
from .strategy_registry import RegistryValidationError, StrategyRegistry

STRATEGY_BACKTEST_PATH = "/api/v1/research/strategy-backtests"
type EventDataset = VenueDataset | PassiveDataset


class StrategyResearchError(BaseModel):
    detail: str


def _load_dataset(path: Path) -> tuple[HistoricalInput, StrategyDataset]:
    raw = historical_bytes(path)
    data = HistoricalInput.model_validate(parse_json_object(raw))
    data.require_closed()
    digests = market_input_digests(data)
    manifest = StrategyDataset(
        dataset_version=data.dataset_version,
        symbol=data.symbol,
        source=data.source,
        candles=len(data.candles),
        first_bar_ms=data.candles[0].start_ms,
        last_close_ms=data.candles[-1].start_ms + HOUR_MS,
        archive_bytes_sha256=sha256(raw).hexdigest(),
        data_sha256=digests["data_sha256"],
        cost_model_sha256=digests["cost_model_sha256"],
        assumptions_sha256=artifact_digest(data.model_dump(mode="json", include={"instrument", "costs", "splits"})),
    )
    return data, manifest


def load_strategy_datasets(paths: list[Path]) -> tuple[tuple[HistoricalInput, StrategyDataset], ...]:
    if len(paths) > 8:
        raise ValueError("too_many_strategy_datasets")
    try:
        return tuple(_load_dataset(path) for path in paths)
    except (OSError, ValueError) as error:
        raise ValueError("invalid_strategy_dataset") from error


def _measure(data: HistoricalInput, manifest: StrategyDataset, ref: StrategyRef) -> StrategyMeasurement:
    report = run_historical_experiment(data, ref.strategy_id)
    if (
        report["data_sha256"] != manifest.data_sha256
        or report["cost_model_sha256"] != manifest.cost_model_sha256
        or report["version"] != ref.version
    ):
        raise ValueError("strategy_replay_scope_changed")
    return measure_replay(report)


class StrategyResearch:
    """One immutable catalogue, bounded replay concurrency, and completed observations."""

    def __init__(
        self,
        datasets: tuple[tuple[HistoricalInput, StrategyDataset], ...],
        venue_datasets: tuple[EventDataset, ...] = (),
        results: BacktestResults | None = None,
    ) -> None:
        self._registry = StrategyRegistry()
        self._entries = register_builtin_strategies(self._registry)
        self._datasets = {manifest.dataset_version: (data, manifest) for data, manifest in datasets}
        self._venue = {dataset.manifest.dataset_version: dataset for dataset in venue_datasets}
        if (
            len(self._datasets) != len(datasets)
            or len(self._venue) != len(venue_datasets)
            or self._datasets.keys() & self._venue.keys()
        ):
            raise ValueError("duplicate_strategy_dataset_version")
        self._running = Lock()
        self._results = BacktestResults(None) if results is None else results

    def catalog(self) -> StrategyCatalog:
        return StrategyCatalog(
            strategies=tuple(
                StrategyEntry.model_validate(item.metadata, from_attributes=True) for item in self._entries
            ),
            datasets=(
                *(manifest for _, manifest in self._datasets.values()),
                *(dataset.manifest for dataset in self._venue.values()),
            ),
        )

    def _record(self, ref: StrategyRef) -> StrategyRecord:
        try:
            return self._registry.get(ref.strategy_id, ref.version)
        except RegistryValidationError as error:
            raise HTTPException(404, "strategy_version_not_found") from error

    def detail(self, ref: StrategyRef) -> StrategyDetail:
        record = self._record(ref)
        metadata = asdict(record.metadata)
        metadata.pop("approval_ref")
        metadata["configuration_schema"] = tuple(
            StrategyField.model_validate(asdict(field)) for field in record.metadata.configuration_schema
        )
        metadata["backtest_metrics"] = tuple(
            StrategyMetric(name=name, value=value) for name, value in record.metadata.backtest_metrics
        )
        defaults = tuple(StrategySetting(name=key, value=value) for key, value in record.configuration)
        return StrategyDetail.model_validate({**metadata, "defaults": defaults})

    def dataset(self, version: str) -> tuple[HistoricalInput, StrategyDataset]:
        dataset = self._datasets.get(version)
        if dataset is None:
            raise HTTPException(404, "strategy_dataset_not_found")
        return dataset

    def performance(self, dataset_version: str, ref: StrategyRef) -> StrategyStudy:
        venue = self._venue.get(dataset_version)
        manifest = self.dataset(dataset_version)[1] if venue is None else venue.manifest
        self._record(ref)
        try:
            replay = self._results.find(manifest, (ref,)).get(ref)
        except (ValueError, RuntimeError) as error:
            raise HTTPException(503, "strategy_replay_unavailable") from error
        if replay is None:
            raise HTTPException(404, "strategy_performance_not_measured")
        return StrategyStudy(dataset=manifest, replays=(replay,), research_only=True, deployment_eligible=False)

    def run(self, request: StrategyBacktestRequest) -> StrategyStudy:
        version = request.dataset_version
        venue = self._venue.get(version)
        manifest = self.dataset(version)[1] if venue is None else venue.manifest
        for ref in request.strategies:
            record = self._record(ref)
            compatible = (
                "1h" in record.metadata.timeframes if venue is None else ref.strategy_id in venue.manifest.strategy_ids
            )
            if not compatible:
                raise HTTPException(422, "strategy_dataset_incompatible")
        with self.native_run():
            try:
                refs = tuple(request.strategies)
                existing = self._results.find(manifest, refs)
                pending = tuple(ref for ref in refs if ref not in existing)
                measured = self._compare(version, venue, pending) if pending else ()
                new = dict(zip(pending, measured, strict=True))
                completed = existing | {ref: result.replay for ref, result in new.items()}
                study = StrategyStudy(
                    dataset=manifest,
                    replays=tuple(completed[ref] for ref in refs),
                    research_only=True,
                    deployment_eligible=False,
                )
                self._results.retain(manifest, new)
                return study
            except (ValueError, KeyError, RuntimeError, TypeError, ArithmeticError) as error:
                raise HTTPException(503, "strategy_replay_unavailable") from error

    def _compare(
        self, version: str, venue: EventDataset | None, refs: tuple[StrategyRef, ...]
    ) -> tuple[StrategyMeasurement, ...]:
        if venue is not None:
            return venue.compare(refs)
        data, manifest = self.dataset(version)
        return tuple(_measure(data, manifest, ref) for ref in refs)

    @contextmanager
    def native_run(self) -> Iterator[None]:
        if not self._running.acquire(blocking=False):
            raise HTTPException(409, "strategy_replay_busy")
        try:
            yield
        finally:
            self._running.release()


def strategy_research_router(research: StrategyResearch) -> APIRouter:
    routes = APIRouter()
    missing: dict[int | str, dict[str, object]] = {404: {"model": StrategyResearchError}}

    @routes.get("/api/v1/research/strategies")
    def strategies() -> StrategyCatalog:
        return research.catalog()

    @routes.get("/api/v1/research/strategies/{strategy_id}/{version}", responses=missing)
    def strategy(
        strategy_id: Annotated[str, Field(max_length=64)], version: Annotated[str, Field(max_length=64)]
    ) -> StrategyDetail:
        return research.detail(StrategyRef(strategy_id=strategy_id, version=version))

    @routes.get(
        "/api/v1/research/strategy-performance/{dataset_version}/{strategy_id}/{version}",
        responses={**missing, 503: {"model": StrategyResearchError}},
    )
    def strategy_performance(dataset_version: OpaqueRef, strategy_id: str, version: str) -> StrategyStudy:
        return research.performance(dataset_version, StrategyRef(strategy_id=strategy_id, version=version))

    @routes.post(
        STRATEGY_BACKTEST_PATH,
        responses={**missing, **{code: {"model": StrategyResearchError} for code in (409, 413, 422, 503)}},
    )
    def strategy_backtests(request: StrategyBacktestRequest) -> StrategyStudy:
        return research.run(request)

    return routes
