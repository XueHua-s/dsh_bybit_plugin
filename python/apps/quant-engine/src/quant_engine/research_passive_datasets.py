"""Operator-configured passive tapes and independent strategy replay windows."""

from dataclasses import dataclass
from importlib.metadata import version
from itertools import accumulate, pairwise
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field
from quant_strategies.passive import PASSIVE_STRATEGIES, PassiveStrategyId

from .bybit_operator_frame import parse_json_object
from .research_evaluation import defaults_digest
from .research_files import read_file
from .research_history import artifact_digest
from .research_passive_archive import MAX_RECORDS, DepthRecord, PassiveArchive, TradesRecord, load_passive_archive
from .research_passive_replay import PassiveReplayInputs, measure_passive_run, passive_implementation_digest
from .research_strategy_models import StrategyPassiveDataset, StrategyRef
from .research_strategy_reports import StrategyMeasurement, measure_replay
from .research_venue_archive import ArchiveModel

_MS_NS = 1_000_000
_DepthCount = Annotated[int, Field(ge=2, le=MAX_RECORDS)]
_Phase = Literal["backtest", "out_of_sample", "walk_forward", "native"]


class PassiveSplits(ArchiveModel):
    development_depth_records: _DepthCount
    holdout_depth_records: _DepthCount
    fold_depth_records: _DepthCount
    folds: Annotated[int, Field(ge=2, le=16)]

    def sizes(self) -> tuple[int, ...]:
        return (self.development_depth_records, self.holdout_depth_records, *([self.fold_depth_records] * self.folds))


class PassiveDatasetSpec(PassiveReplayInputs):
    splits: PassiveSplits


@dataclass(frozen=True, slots=True)
class _Window:
    phase: _Phase
    bounds: tuple[int, int]
    start_ms: int
    end_ms: int
    depth_count: int


def _windows(archive: PassiveArchive, sizes: tuple[int, ...]) -> tuple[_Window, ...]:
    indices = tuple(index for index, record in enumerate(archive.records) if isinstance(record, DepthRecord))
    if sum(sizes) != len(indices):
        raise ValueError("passive_replay_split_coverage_mismatch")
    boundaries = tuple(accumulate(sizes, initial=0))
    offsets = tuple(indices[depth] for depth in boundaries[:-1]) + (len(archive.records),)
    stamps = tuple(archive.records[index].received_ns // _MS_NS for index in offsets[:-1]) + (
        archive.ended_ns // _MS_NS,
    )
    if any(start >= end for start, end in pairwise(stamps)):
        raise ValueError("passive_replay_split_has_no_duration")
    phases: tuple[_Phase, ...] = ("backtest", "out_of_sample", *("walk_forward" for _ in sizes[2:]))
    return (
        *(
            _Window(phase, bounds, start, end, size)
            for phase, bounds, (start, end), size in zip(
                phases, pairwise(offsets), pairwise(stamps), sizes, strict=True
            )
        ),
        _Window("native", (0, len(archive.records)), stamps[0], stamps[-1], len(indices)),
    )


@dataclass(frozen=True, slots=True)
class PassiveDataset:
    manifest: StrategyPassiveDataset
    archive: PassiveArchive
    settings: PassiveDatasetSpec
    windows: tuple[_Window, ...]

    def compare(self, refs: tuple[StrategyRef, ...]) -> tuple[StrategyMeasurement, ...]:
        installed: dict[str, PassiveStrategyId] = {identifier: identifier for identifier in PASSIVE_STRATEGIES}
        implementation = passive_implementation_digest()
        engine_version = version("nautilus_trader")
        return tuple(self._measure(ref, installed[ref.strategy_id], implementation, engine_version) for ref in refs)

    def _measure(
        self, ref: StrategyRef, strategy: PassiveStrategyId, implementation: str, engine_version: str
    ) -> StrategyMeasurement:
        measurements = []
        trace: dict[str, object] = {}
        for window in self.windows:
            trace, metrics, skipped = measure_passive_run(self.archive, self.settings, strategy, window.bounds)
            metrics |= {f"skipped_{cause}": count for cause, count in skipped.items()}
            trace_id = artifact_digest(trace)
            measurements.append(
                {
                    "phase": window.phase,
                    "start_ms": window.start_ms,
                    "end_ms": window.end_ms,
                    "samples": window.depth_count,
                    "signal_ready_samples": window.depth_count,
                    "train_start_ms": None,
                    "train_end_ms": None,
                    "trace_sha256": trace_id,
                    "artifact_sha256": artifact_digest(
                        [
                            self.manifest.archive_bytes_sha256,
                            self.manifest.assumptions_sha256,
                            implementation,
                            engine_version,
                            strategy,
                            window.phase,
                            window.bounds,
                            metrics,
                            trace_id,
                        ]
                    ),
                    "metrics": metrics,
                }
            )
        return measure_replay(
            {
                **ref.model_dump(),
                "engine": "nautilus_trader",
                "engine_version": engine_version,
                "implementation_sha256": implementation,
                "defaults_sha256": defaults_digest(strategy),
                "windows": measurements,
                "assumptions": self.settings.model_dump(mode="json"),
                "final_trace": trace,
            }
        )


def _load_pair(archive_path: Path, spec_path: Path) -> PassiveDataset:
    archive, digest = load_passive_archive(archive_path)
    source = read_file(spec_path, 65_536)
    parse_json_object(source)
    settings = PassiveDatasetSpec.model_validate_json(source)
    if settings.quote_budget_usdt > settings.initial_cash * settings.exposure_fraction:
        raise ValueError("passive_replay_quote_budget_exceeds_allocation")
    windows = _windows(archive, settings.splits.sizes())
    whole = windows[-1]
    manifest = StrategyPassiveDataset(
        kind="passive_tape",
        dataset_version=archive.dataset_version,
        symbol=archive.symbol,
        source=archive.source,
        depth_records=whole.depth_count,
        trades=sum(len(record.trades) for record in archive.records if isinstance(record, TradesRecord)),
        first_capture_ms=whole.start_ms,
        last_capture_ms=whole.end_ms,
        archive_bytes_sha256=digest,
        assumptions_sha256=artifact_digest(settings.model_dump(mode="json")),
        capture_implementation_sha256=archive.capture_implementation_sha256,
        strategy_ids=("grid", "market_making"),
    )
    return PassiveDataset(manifest, archive, settings, windows)


def load_passive_datasets(pairs: list[tuple[Path, Path]]) -> tuple[PassiveDataset, ...]:
    if len(pairs) > 4:
        raise ValueError("too_many_passive_datasets")
    try:
        return tuple(_load_pair(archive, spec) for archive, spec in pairs)
    except (OSError, ValueError, ArithmeticError, ConnectionError) as error:
        raise ValueError("invalid_passive_dataset") from error
