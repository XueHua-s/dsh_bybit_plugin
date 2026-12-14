"""Predeclared parameter grids with chronological native calibration and holdout."""

from dataclasses import asdict, dataclass
from itertools import product
from math import isfinite, prod
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_strategies import ConfigField
from quant_strategies.advanced import DCA
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA

from .research_evaluation import OpaqueRef, implementation_digest
from .research_history import HistoricalInput, HistoricalReplay, ReplayWindow, WindowEvidence, artifact_digest
from .research_vectorbt import VectorScreen, screen_candidates
from .strategy_selector import MIN_OOS_SAMPLE_COUNT

_MAX_CANDIDATES = 16
_METHOD = "expanding_sharpe_embargo_v1"
_Numeric = int | Annotated[float, Field(allow_inf_nan=False)]
_Axis = Annotated[list[_Numeric], Field(min_length=1, max_length=_MAX_CANDIDATES)]


class ParameterGrid(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    format_version: Literal[1]
    axes: Annotated[dict[OpaqueRef, _Axis], Field(min_length=1, max_length=4)]


@dataclass(frozen=True, slots=True)
class _Candidate:
    candidate_sha256: str
    configuration: dict[str, int | float]
    is_default: bool


@dataclass(frozen=True, slots=True)
class _Measurement:
    candidate_sha256: str
    window: WindowEvidence

    def document(self) -> dict[str, object]:
        return {"candidate_sha256": self.candidate_sha256, **asdict(self.window)}

    def eligible_score(self) -> float | None:
        metrics = self.window.metrics
        score, fills = metrics["hourly_sharpe_annualized"], metrics["filled_orders"]
        if (
            self.window.signal_ready_samples == self.window.samples
            and metrics["historical_equity_impaired"] is False
            and isinstance(fills, int)
            and fills > 0
            and isinstance(score, float)
            and isfinite(score)
            and score > 0
        ):
            return score
        return None


def _axis_values(rule: ConfigField, values: list[int | float]) -> list[int | float]:
    minimum, maximum = rule.minimum, rule.maximum
    if minimum is None or maximum is None or rule.kind not in {"integer", "number"}:
        raise ValueError("research_grid_axis_unsupported")
    if any(
        (rule.kind == "integer" and type(value) is not int) or not minimum <= value <= maximum or not isfinite(value)
        for value in values
    ):
        raise ValueError("research_grid_value_invalid")
    normalized = sorted(values if rule.kind == "integer" else [float(value) for value in values])
    if len(set(normalized)) != len(values):
        raise ValueError("research_grid_duplicate_value")
    return normalized


def _candidates(strategy_id: str, grid: ParameterGrid) -> tuple[list[_Candidate], dict[str, list[int | float]]]:
    strategy = next((item for item in STRATEGY_METADATA if item.strategy_id == strategy_id), None)
    if strategy is None:
        raise ValueError("research_grid_strategy_unknown")
    fields = {field.name: field for field in strategy.configuration_schema if field.name != "max_exposure"}
    if not grid.axes.keys() <= fields.keys():
        raise ValueError("research_grid_axis_unsupported")
    axes = {name: _axis_values(fields[name], values) for name, values in sorted(grid.axes.items())}
    if prod(map(len, axes.values())) > _MAX_CANDIDATES:
        raise ValueError("research_grid_candidate_limit")

    default = DEFAULT_CONFIGS[strategy_id]
    implementation = implementation_digest()
    candidates: dict[str, _Candidate] = {}
    configurations = [default, *(default | dict(zip(axes, row, strict=True)) for row in product(*axes.values()))]
    for configuration in configurations:
        candidate_id = artifact_digest([strategy_id, implementation, configuration])
        candidates[candidate_id] = _Candidate(candidate_id, configuration, configuration == default)
    if not 2 <= len(candidates) <= _MAX_CANDIDATES:
        raise ValueError("research_grid_candidate_limit")
    return sorted(candidates.values(), key=lambda item: item.candidate_sha256), axes


def _blocks(job: HistoricalInput) -> tuple[tuple[ReplayWindow, ...], ReplayWindow, int]:
    split, first = job.splits, job.first_replay_index
    gap = job.costs.delay_hours + 1
    launch = first + split.historical_bars
    terminal = len(job.candles) - 1
    holdout = ReplayWindow("holdout", terminal - split.holdout_bars, terminal)
    development = tuple(
        ReplayWindow("development", start, min(start + split.fold_bars, holdout.first - gap))
        for start in range(launch, holdout.first, split.fold_bars)
    )
    if split.historical_bars - gap < MIN_OOS_SAMPLE_COUNT or any(
        window.end - window.first < MIN_OOS_SAMPLE_COUNT for window in development
    ):
        raise ValueError("research_grid_insufficient_embargoed_samples")
    return development, holdout, gap


def _measure(prepared: dict[str, HistoricalReplay], window: ReplayWindow) -> list[_Measurement]:
    return [_Measurement(candidate_id, replay.measure(window)[0]) for candidate_id, replay in prepared.items()]


def _selection(
    prepared: dict[str, HistoricalReplay], calibration: ReplayWindow, screening: VectorScreen | None
) -> tuple[str | None, dict[str, object]]:
    measured = _measure(prepared, calibration)
    eligible = [(score, row.candidate_sha256) for row in measured if (score := row.eligible_score()) is not None]
    winner = min(eligible, key=lambda item: (-item[0], item[1]), default=None)
    chosen = winner[1] if winner else None
    document: dict[str, object] = {
        "candidate_sha256": chosen,
        "hourly_sharpe_annualized": winner[0] if winner else None,
        "calibration": [row.document() for row in measured],
    }
    if screening is not None:
        document["vectorbt"] = screening.evidence
    return chosen, document | {"selection_sha256": artifact_digest([_METHOD, document])}


def run_parameter_sensitivity(
    job: HistoricalInput, strategy_id: str, grid: ParameterGrid, *, vectorbt_shortlist: int | None = None
) -> dict[str, object]:
    """Measure sensitivity without exposing the final holdout to the selector."""
    if vectorbt_shortlist is not None:
        if type(vectorbt_shortlist) is not int or not 1 <= vectorbt_shortlist <= _MAX_CANDIDATES:
            raise ValueError("research_vectorbt_shortlist_limit")
        if strategy_id == DCA:
            raise ValueError("research_vectorbt_requires_exposure_targets")
    candidates, axes = _candidates(strategy_id, grid)
    baseline_id = next(candidate.candidate_sha256 for candidate in candidates if candidate.is_default)
    development, holdout, gap = _blocks(job)
    prepared = {
        candidate.candidate_sha256: HistoricalReplay(
            job, strategy_id, candidate.configuration, through_index=development[-1].end
        )
        for candidate in candidates
    }

    def calibrate(calibration: ReplayWindow) -> tuple[str | None, dict[str, object], dict[str, HistoricalReplay]]:
        screening = (
            None
            if vectorbt_shortlist is None
            else screen_candidates(job, prepared, calibration, count=vectorbt_shortlist, baseline_id=baseline_id)
        )
        finalists = (
            prepared
            if screening is None
            else {candidate: replay for candidate, replay in prepared.items() if candidate in screening.selected}
        )
        chosen, selection = _selection(finalists, calibration, screening)
        return chosen, selection, finalists

    folds = []
    for window in development:
        calibration = ReplayWindow("calibration", job.first_replay_index, window.first - gap)
        _, selection, finalists = calibrate(calibration)
        folds.append({"selection": selection, "validation": [row.document() for row in _measure(finalists, window)]})

    calibration = ReplayWindow("calibration", job.first_replay_index, holdout.first - gap)
    chosen, selection, _ = calibrate(calibration)
    holdout_replays = {
        candidate.candidate_sha256: HistoricalReplay(job, strategy_id, candidate.configuration)
        for candidate in candidates
        if candidate.is_default or candidate.candidate_sha256 == chosen
    }
    baseline = prepared[baseline_id]
    report: dict[str, object] = {
        **baseline.identity,
        "purpose": "research_parameter_sensitivity",
        "method": _METHOD,
        "engine": "nautilus_trader",
        "engine_version": baseline.engine_version,
        "source": job.source,
        "assumptions": baseline.assumptions(),
        "embargo_hours": gap,
        "axes": axes,
        "candidates": [asdict(candidate) for candidate in candidates],
        "default_candidate_sha256": baseline_id,
        "development": folds,
        "holdout": {
            "selection": selection,
            "validation": [row.document() for row in _measure(holdout_replays, holdout)],
        },
    }
    if vectorbt_shortlist is not None:
        report["vectorbt_shortlist"] = vectorbt_shortlist
    return report | {"artifact_sha256": artifact_digest(report)}
