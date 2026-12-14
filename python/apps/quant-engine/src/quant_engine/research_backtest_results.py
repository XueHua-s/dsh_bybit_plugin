"""Scope persisted reports to an exact configured replay and validate recovered evidence."""

from collections.abc import Callable
from hashlib import sha256
from importlib.metadata import version
from importlib.resources import files
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, JsonValue
from quant_data.research_artifacts import ResearchArtifactStore
from quant_data.strategy_backtest_store import StrategyBacktestStore

from .research_evaluation import Digest, defaults_digest, implementation_digest
from .research_history import artifact_digest, artifact_json
from .research_pair import pair_implementation_digest
from .research_pair_datasets import PAIR_DEFAULTS_SHA256, pair_metrics_code_digest
from .research_passive_replay import passive_implementation_digest
from .research_strategy_models import (
    ReplayDataset,
    StrategyBacktestReceipt,
    StrategyDataset,
    StrategyPairDataset,
    StrategyPassiveDataset,
    StrategyRef,
    StrategyReplay,
    StrategyStudy,
)
from .research_strategy_reports import StrategyMeasurement

_REPLAY_SOURCES = {
    "quant_engine": (
        "research_dca.py",
        "research_evaluation.py",
        "research_history.py",
        "research_metrics.py",
        "research_strategy_reports.py",
        "research_trade_performance.py",
        "research_venue_datasets.py",
        "research_venue_replay.py",
    ),
    "quant_execution": ("bybit_klines.py", "fixtures.py", "historical.py", "models.py"),
}


class _StoredReplay(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    format_version: Literal[1]
    dataset: ReplayDataset
    replay: StrategyReplay
    recipe_sha256: Digest
    assumptions: dict[str, JsonValue]
    native_trace: dict[str, JsonValue]


class _StoredStudy(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    format_version: Literal[1]
    kind: Literal["strategy_backtest_study"]
    study: StrategyStudy


class _ReplayRecipe:
    def __init__(self) -> None:
        self.implementation = implementation_digest()
        self.passive_implementation = passive_implementation_digest()
        self.pair_implementation = pair_implementation_digest()
        self.pair_metrics_code = pair_metrics_code_digest()
        self.engine_version = version("nautilus_trader")
        self.digest = artifact_digest(
            {
                "strategy_source": self.implementation,
                "engine_version": self.engine_version,
                "replay_sources": {
                    f"{package}/{name}": sha256(files(package).joinpath(name).read_bytes()).hexdigest()
                    for package, names in _REPLAY_SOURCES.items()
                    for name in names
                },
            }
        )

    def key(self, dataset: ReplayDataset, ref: StrategyRef) -> str:
        return artifact_digest(
            [1, self._scope(dataset, ref), dataset.model_dump(mode="json"), ref.model_dump(mode="json")]
        )

    def _scope(self, dataset: ReplayDataset, ref: StrategyRef) -> str:
        if isinstance(dataset, StrategyPassiveDataset):
            return artifact_digest([self.passive_implementation, self.engine_version, defaults_digest(ref.strategy_id)])
        if isinstance(dataset, StrategyPairDataset):
            return artifact_digest(
                [self.pair_implementation, self.pair_metrics_code, self.engine_version, PAIR_DEFAULTS_SHA256]
            )
        return self.digest

    def _implementation_for(self, dataset: ReplayDataset) -> str:
        if isinstance(dataset, StrategyPairDataset):
            return self.pair_implementation
        return self.passive_implementation if isinstance(dataset, StrategyPassiveDataset) else self.implementation

    def read(self, document: str, dataset: ReplayDataset, ref: StrategyRef) -> StrategyReplay:
        saved = _StoredReplay.model_validate_json(document)
        replay = saved.replay
        assumptions = saved.assumptions
        if isinstance(dataset, StrategyDataset):
            assumptions = {field: assumptions.get(field) for field in ("instrument", "costs", "splits")}
        if (
            saved.recipe_sha256 != self._scope(dataset, ref)
            or saved.dataset != dataset
            or (replay.strategy_id, replay.version) != (ref.strategy_id, ref.version)
            or replay.implementation_sha256 != self._implementation_for(dataset)
            or replay.defaults_sha256
            != (PAIR_DEFAULTS_SHA256 if isinstance(dataset, StrategyPairDataset) else defaults_digest(ref.strategy_id))
            or (isinstance(dataset, StrategyPairDataset) and replay.metrics_code_sha256 != self.pair_metrics_code)
            or replay.engine_version != self.engine_version
            or artifact_digest(assumptions) != dataset.assumptions_sha256
            or artifact_digest(saved.native_trace) != replay.windows[-1].trace_sha256
        ):
            raise ValueError("strategy_backtest_result_scope_or_trace_invalid")
        return replay

    def document(self, dataset: ReplayDataset, ref: StrategyRef, measurement: StrategyMeasurement) -> str:
        document = artifact_json(
            {
                "format_version": 1,
                "dataset": dataset.model_dump(mode="json"),
                "replay": measurement.replay.model_dump(mode="json"),
                "recipe_sha256": self._scope(dataset, ref),
                "assumptions": measurement.assumptions,
                "native_trace": measurement.native_trace,
            }
        )
        self.read(document, dataset, ref)
        return document


class BacktestResults:
    """Retain whole comparisons when configured and expose a common replay lookup."""

    def __init__(self, artifacts: ResearchArtifactStore | None) -> None:
        self._durable = None if artifacts is None else artifacts.backtests
        self._needs_migration = artifacts is not None and self._durable is None
        self._recipe = None if self._durable is None else _ReplayRecipe()
        self._memory: dict[tuple[str, StrategyRef], StrategyReplay] = {}

    def find(self, dataset: ReplayDataset, refs: tuple[StrategyRef, ...]) -> dict[StrategyRef, StrategyReplay]:
        if self._needs_migration:
            raise HTTPException(503, "strategy_backtest_store_requires_migration")
        if self._durable is None or self._recipe is None:
            return {
                ref: replay for ref in refs if (replay := self._memory.get((dataset.dataset_version, ref))) is not None
            }
        keys = {ref: self._recipe.key(dataset, ref) for ref in refs}
        records = self._durable.find(tuple(keys.values()))
        return {ref: self._recipe.read(records[key], dataset, ref) for ref, key in keys.items() if key in records}

    def retain(self, dataset: ReplayDataset, measurements: dict[StrategyRef, StrategyMeasurement]) -> None:
        if not measurements:
            return
        if self._needs_migration:
            raise HTTPException(503, "strategy_backtest_store_requires_migration")
        if self._durable is None or self._recipe is None:
            self._memory = self._memory | {
                (dataset.dataset_version, ref): measurement.replay for ref, measurement in measurements.items()
            }
            return
        documents = {
            self._recipe.key(dataset, ref): self._recipe.document(dataset, ref, measurement)
            for ref, measurement in measurements.items()
        }
        self._durable.retain(documents)

    def _study_store(self) -> StrategyBacktestStore:
        if self._durable is None:
            error = (
                "strategy_backtest_store_requires_migration"
                if self._needs_migration
                else "strategy_backtest_store_unconfigured"
            )
            raise HTTPException(503, error)
        return self._durable

    def save_study(self, run: Callable[[], StrategyStudy]) -> StrategyBacktestReceipt:
        durable = self._study_store()
        study = run()
        record = _StoredStudy(format_version=1, kind="strategy_backtest_study", study=study)
        try:
            document = artifact_json(record.model_dump(mode="json"))
            identity = sha256(document.encode("ascii")).hexdigest()
            durable.retain({identity: document})
        except (ValueError, RuntimeError):
            raise HTTPException(503, "strategy_backtest_store_unavailable") from None
        return StrategyBacktestReceipt(id=identity, study=study)

    def read_study(self, identity: str) -> StrategyBacktestReceipt:
        durable = self._study_store()
        try:
            document = durable.find((identity,)).get(identity)
            if document is None or sha256(document.encode("ascii")).hexdigest() != identity:
                raise HTTPException(404, "strategy_backtest_unknown")
            record = _StoredStudy.model_validate_json(document)
        except (ValueError, RuntimeError):
            raise HTTPException(503, "strategy_backtest_store_unavailable") from None
        return StrategyBacktestReceipt(id=identity, study=record.study)
