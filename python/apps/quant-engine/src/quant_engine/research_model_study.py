"""Purged walk-forward estimation and an independent native holdout."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from importlib.metadata import version
from importlib.resources import files
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from quant_strategies import Bar, MarketSnapshot
from quant_strategies.alpha158 import QLIB_SOURCE, factors

from .research_evaluation import implementation_digest
from .research_history import (
    HistoricalInput,
    HistoricalReplay,
    ReplayWindow,
    artifact_digest,
    market_input_digests,
    replay_research_targets,
)
from .research_metrics import execution_trace
from .research_ridge import FeatureVector, RidgeFit, fit_ridge
from .strategy_selector import MIN_OOS_SAMPLE_COUNT

_PERIOD = 5
_FEATURES = ("ROC5", "MA5", "STD5", "RSV5", "SUMP5")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_FACTOR_QUANTUM = Decimal("0.000000000001")
_BPS = Decimal(10_000)
_ZERO = Decimal(0)
_Penalty = Annotated[float, Field(gt=0, le=100, allow_inf_nan=False)]


class ModelStudySpec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    format_version: Literal[1]
    horizon_hours: Annotated[int, Field(ge=1, le=12)]
    penalties: Annotated[list[_Penalty], Field(min_length=2, max_length=6)]

    @model_validator(mode="after")
    def distinct_penalties(self) -> Self:
        if len(self.penalties) != len(set(self.penalties)):
            raise ValueError("model_study_duplicate_penalty")
        return self


@dataclass(frozen=True, slots=True)
class _Sample:
    entry_ms: int
    cutoff_ms: int
    label_end_ms: int
    inputs: FeatureVector
    label_bps: Decimal


def _sample(job: HistoricalInput, entry: int, horizon: int) -> _Sample:
    cutoff = entry - job.costs.delay_hours
    bars = tuple(
        Bar(
            _EPOCH + timedelta(milliseconds=row.start_ms),
            float(row.open),
            float(row.high),
            float(row.low),
            float(row.close),
            float(row.volume),
        )
        for row in job.candles[cutoff - _PERIOD - 1 : cutoff]
    )
    calculated = factors(MarketSnapshot(bars), _PERIOD)
    if calculated is None or tuple(name for name, _ in calculated) != _FEATURES:
        raise ValueError("model_study_factors_unavailable")
    with localcontext(prec=34, rounding=ROUND_HALF_EVEN):
        inputs = tuple(Decimal(str(value)).quantize(_FACTOR_QUANTUM) for _, value in calculated)
        initial, terminal = job.candles[entry], job.candles[entry + horizon]
        return _Sample(
            initial.start_ms,
            job.candles[cutoff].start_ms,
            terminal.start_ms,
            inputs,
            (terminal.open / initial.open - 1) * _BPS,
        )


def _study_windows(job: HistoricalInput, horizon: int) -> tuple[tuple[ReplayWindow, ...], ReplayWindow]:
    split = job.splits
    first = job.first_replay_index
    holdout_start = len(job.candles) - 1 - split.holdout_bars
    gap = horizon + job.costs.delay_hours
    development = tuple(
        ReplayWindow("development", start, min(start + split.fold_bars, holdout_start - gap))
        for start in range(first + split.historical_bars, holdout_start, split.fold_bars)
    )
    holdout = ReplayWindow("holdout", holdout_start, len(job.candles) - horizon)
    if split.historical_bars - gap < MIN_OOS_SAMPLE_COUNT or any(
        window.end - window.first < MIN_OOS_SAMPLE_COUNT for window in (*development, holdout)
    ):
        raise ValueError("model_study_insufficient_purged_samples")
    return development, holdout


def _training(
    job: HistoricalInput, window: ReplayWindow, horizon: int
) -> tuple[tuple[_Sample, ...], dict[str, object]]:
    first = job.first_replay_index
    cutoff = window.first - job.costs.delay_hours
    last_exclusive = cutoff - horizon
    train = tuple(_sample(job, index, horizon) for index in range(first, last_exclusive))
    if len(train) < MIN_OOS_SAMPLE_COUNT or train[-1].label_end_ms >= job.candles[cutoff].start_ms:
        raise ValueError("model_study_training_boundary")
    return train, {
        "rows": len(train),
        "purged_rows": window.first - last_exclusive,
        "first_entry_ms": train[0].entry_ms,
        "last_entry_ms": train[-1].entry_ms,
        "last_label_end_ms": train[-1].label_end_ms,
        "evaluation_signal_cutoff_ms": job.candles[cutoff].start_ms,
        "samples_sha256": artifact_digest([asdict(row) for row in train]),
    }


def _fit(train: tuple[_Sample, ...], penalty: Decimal) -> RidgeFit:
    return fit_ridge(tuple(row.inputs for row in train), tuple(row.label_bps for row in train), penalty)


def _score(rows: tuple[_Sample, ...], predictions: tuple[Decimal, ...]) -> tuple[Decimal, dict[str, object]]:
    errors = tuple(prediction - row.label_bps for row, prediction in zip(rows, predictions, strict=True))
    sse = sum((error**2 for error in errors), _ZERO)
    return sse, {
        "samples": len(rows),
        "mse_bps2": sse / len(rows),
        "mae_bps": sum(map(abs, errors), _ZERO) / len(rows),
    }


def run_model_study(job: HistoricalInput, spec: ModelStudySpec) -> dict[str, object]:
    """Choose a penalty on purged development folds, then evaluate one held-out fit."""
    job.require_closed()
    penalties = sorted(Decimal(str(value)) for value in spec.penalties)
    development, holdout = _study_windows(job, spec.horizon_hours)
    totals = dict.fromkeys(penalties, _ZERO)
    folds = []
    for window in development:
        train, boundary = _training(job, window, spec.horizon_hours)
        observations = tuple(_sample(job, i, spec.horizon_hours) for i in range(window.first, window.end))
        alternatives = []
        for penalty in penalties:
            model = _fit(train, penalty)
            forecasts = tuple(model.predict(row.inputs) for row in observations)
            squared_error, measures = _score(observations, forecasts)
            totals[penalty] += squared_error
            alternatives.append({"penalty": penalty, "model_sha256": artifact_digest(asdict(model)), **measures})
        folds.append(
            {
                "training": boundary,
                "first_entry_ms": observations[0].entry_ms,
                "last_label_end_ms": observations[-1].label_end_ms,
                "candidates": alternatives,
            }
        )
    winner = min(penalties, key=lambda penalty: (totals[penalty], penalty))
    train, boundary = _training(job, holdout, spec.horizon_hours)
    model = _fit(train, winner)
    model_identity = asdict(model) | {"penalty": winner, "training_sha256": boundary["samples_sha256"]}
    observations = tuple(_sample(job, i, spec.horizon_hours) for i in range(holdout.first, holdout.end))
    predictions = tuple(model.predict(row.inputs) for row in observations)
    _, scores = _score(observations, predictions)
    _, mean_scores = _score(observations, (model.intercept,) * len(observations))
    costs = job.costs
    threshold = 2 * (costs.taker_fee_bps + costs.half_spread_bps + costs.slippage_bps + costs.market_impact_bps)
    targets = {
        i: prediction.compare(_ZERO) if abs(prediction) > threshold else _ZERO
        for i, prediction in enumerate(predictions, start=holdout.first)
    }
    execution, trace = replay_research_targets(job, holdout, targets)
    baseline, _ = HistoricalReplay(job, "alpha158_subset").measure(holdout)
    package = files("quant_engine")
    report: dict[str, object] = {
        "format_version": 1,
        "purpose": "research_purged_model_study",
        "method": "ridge_alpha158_walk_forward_v1",
        "symbol": job.symbol,
        "dataset_version": job.dataset_version,
        "source": job.source,
        **market_input_digests(job),
        "model_code_sha256": artifact_digest(
            {
                name: package.joinpath(name).read_text(encoding="utf-8")
                for name in ("research_model_study.py", "research_ridge.py")
            }
        ),
        "feature_code_sha256": implementation_digest(),
        "factor_reference": QLIB_SOURCE,
        "features": _FEATURES,
        "engine": "nautilus_trader",
        "engine_version": version("nautilus_trader"),
        "spec": {"horizon_hours": spec.horizon_hours, "penalties": penalties},
        "signal_delay_hours": costs.delay_hours,
        "prediction_deadband_bps": threshold,
        "development": folds,
        "selection": {
            "penalty": winner,
            "criterion": "pooled_development_squared_error",
            "candidates": [{"penalty": penalty, "squared_error_bps2": totals[penalty]} for penalty in penalties],
        },
        "holdout": {
            "training": boundary,
            "fit": model_identity,
            "fit_sha256": artifact_digest(model_identity),
            "metrics": scores,
            "training_mean_baseline": mean_scores,
            "predictions": [
                {
                    "entry_ms": row.entry_ms,
                    "signal_cutoff_ms": row.cutoff_ms,
                    "label_end_ms": row.label_end_ms,
                    "forecast_bps": prediction,
                    "observed_bps": row.label_bps,
                    "target_exposure": target,
                }
                for row, prediction, target in zip(observations, predictions, targets.values(), strict=True)
            ],
            "native": asdict(execution),
            "native_trace": execution_trace(trace),
            "native_factor_baseline": asdict(baseline),
        },
    }
    return report | {"artifact_sha256": artifact_digest(report)}
