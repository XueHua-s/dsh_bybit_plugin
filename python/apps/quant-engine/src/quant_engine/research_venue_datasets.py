"""Register operator-configured venue replays and expose summaries by identity."""

from dataclasses import dataclass
from pathlib import Path

from .bybit_operator_frame import require_object
from .research_history import artifact_digest
from .research_strategy_models import StrategyRef, StrategyVenueDataset
from .research_strategy_reports import StrategyMeasurement, measure_replay
from .research_venue_archive import load_venue_archive
from .research_venue_replay import VenueReplay, load_venue_spec


@dataclass(frozen=True, slots=True)
class VenueDataset:
    manifest: StrategyVenueDataset
    replay: VenueReplay

    def compare(self, refs: tuple[StrategyRef, ...]) -> tuple[StrategyMeasurement, ...]:
        digest = self.manifest.archive_bytes_sha256
        report = self.replay.compare(digest, tuple(ref.strategy_id for ref in refs))
        if report["archive_sha256"] != digest or report["spec_sha256"] != self.manifest.assumptions_sha256:
            raise ValueError("strategy_replay_scope_changed")
        comparisons = report["strategies"]
        if not isinstance(comparisons, list):
            raise TypeError("strategy_replay_comparisons_missing")
        common = {key: report[key] for key in ("engine", "engine_version", "implementation_sha256", "assumptions")}
        projected = []
        for item, ref in zip(comparisons, refs, strict=True):
            measured = require_object(item)
            if measured["strategy_id"] != ref.strategy_id:
                raise ValueError("strategy_replay_scope_changed")
            projected.append(measure_replay(measured | common | {"version": ref.version}, market_events=True))
        return tuple(projected)


def _load_pair(paths: tuple[Path, Path]) -> VenueDataset:
    archive_path, spec_path = paths
    archive, digest = load_venue_archive(archive_path)
    spec = load_venue_spec(spec_path)
    replay = VenueReplay(archive, spec)
    return VenueDataset(
        StrategyVenueDataset(
            kind="market_events",
            dataset_version=archive.dataset_version,
            symbol=archive.symbol,
            source=archive.source,
            samples=len(archive.samples),
            interval_ms=archive.interval_ms,
            first_capture_ms=archive.samples[0].captured_at_ms,
            last_capture_ms=archive.samples[-1].captured_at_ms,
            archive_bytes_sha256=digest,
            assumptions_sha256=artifact_digest(spec.model_dump(mode="json")),
            capture_implementation_sha256=archive.capture_implementation_sha256,
            strategy_ids=spec.strategies,
        ),
        replay,
    )


def load_venue_datasets(pairs: list[tuple[Path, Path]]) -> tuple[VenueDataset, ...]:
    if len(pairs) > 4:
        raise ValueError("too_many_venue_datasets")
    try:
        return tuple(_load_pair(pair) for pair in pairs)
    except (OSError, ValueError, ArithmeticError) as error:
        raise ValueError("invalid_venue_dataset") from error
