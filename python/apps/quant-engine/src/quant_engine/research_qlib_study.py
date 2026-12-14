"""Qlib factor and model research with independent native execution evidence."""

from dataclasses import asdict
from decimal import Decimal
from importlib.metadata import version
from importlib.resources import files

from .research_history import (
    HistoricalInput,
    HistoricalReplay,
    ReplayWindow,
    artifact_digest,
    market_input_digests,
    replay_research_targets,
)
from .research_metrics import execution_trace
from .research_model_study import ModelStudySpec, _Sample, _score, _study_windows
from .research_qlib_backend import FACTOR_SOURCE, MODEL_SOURCE, RELEASE, factor_rows, fit_predict
from .strategy_selector import MIN_OOS_SAMPLE_COUNT

_ZERO = Decimal(0)
_BPS = Decimal(10_000)


def _fold_rows(
    samples: dict[int, _Sample], window: ReplayWindow
) -> tuple[tuple[_Sample, ...], tuple[_Sample, ...], dict[str, object]]:
    evaluation = tuple(samples[index] for index in range(window.first, window.end))
    cutoff = evaluation[0].cutoff_ms
    prefix = tuple(samples[index] for index in range(next(iter(samples)), window.first))
    train = tuple(row for row in prefix if row.label_end_ms < cutoff)
    if len(train) < MIN_OOS_SAMPLE_COUNT:
        raise ValueError("research_qlib_insufficient_training")
    return (
        train,
        evaluation,
        {
            "rows": len(train),
            "purged_rows": len(prefix) - len(train),
            "first_entry_ms": train[0].entry_ms,
            "last_entry_ms": train[-1].entry_ms,
            "last_label_end_ms": train[-1].label_end_ms,
            "evaluation_signal_cutoff_ms": cutoff,
            "samples_sha256": artifact_digest([asdict(row) for row in train]),
        },
    )


def run_qlib_study(job: HistoricalInput, spec: ModelStudySpec) -> dict[str, object]:
    job.require_closed()
    horizon = spec.horizon_hours
    development, holdout = _study_windows(job, horizon)
    delay = job.costs.delay_hours
    entries = range(job.first_replay_index, holdout.end)
    expressions, factors = factor_rows(job, range(entries.start - delay - 1, entries.stop - delay - 1))
    samples = {
        entry: _Sample(
            entry_ms=job.candles[entry].start_ms,
            cutoff_ms=job.candles[entry - delay].start_ms,
            label_end_ms=job.candles[entry + horizon].start_ms,
            inputs=inputs,
            label_bps=(job.candles[entry + horizon].open / job.candles[entry].open - 1) * _BPS,
        )
        for entry, inputs in zip(entries, factors, strict=True)
    }
    penalties = sorted(Decimal(str(value)) for value in spec.penalties)
    totals = dict.fromkeys(penalties, _ZERO)
    folds = []
    for window in development:
        train, evaluation, boundary = _fold_rows(samples, window)
        candidates = []
        for penalty in penalties:
            fit, forecasts = fit_predict(job.symbol, train, evaluation, penalty)
            squared_error, metrics = _score(evaluation, forecasts)
            totals[penalty] += squared_error
            candidates.append({"penalty": penalty, "model_sha256": artifact_digest(fit), **metrics})
        folds.append(
            {
                "training": boundary,
                "first_entry_ms": evaluation[0].entry_ms,
                "last_label_end_ms": evaluation[-1].label_end_ms,
                "candidates": candidates,
            }
        )
    winner = min(penalties, key=lambda penalty: (totals[penalty], penalty))
    train, evaluation, boundary = _fold_rows(samples, holdout)
    fit, predictions = fit_predict(job.symbol, train, evaluation, winner)
    fit["training_sha256"] = boundary["samples_sha256"]
    _, scores = _score(evaluation, predictions)
    training_mean = sum((row.label_bps for row in train), _ZERO) / len(train)
    _, baseline = _score(evaluation, (training_mean,) * len(evaluation))
    costs = job.costs
    threshold = 2 * (costs.taker_fee_bps + costs.half_spread_bps + costs.slippage_bps + costs.market_impact_bps)
    targets = {
        entry: prediction.compare(_ZERO) if abs(prediction) > threshold else _ZERO
        for entry, prediction in enumerate(predictions, start=holdout.first)
    }
    execution, trace = replay_research_targets(job, holdout, targets)
    factor_baseline, _ = HistoricalReplay(job, "alpha158_subset").measure(holdout)
    package = files("quant_engine")
    report: dict[str, object] = {
        "format_version": 1,
        "purpose": "research_qlib_factor_model_study",
        "method": "qlib_alpha158_ridge_walk_forward_v1",
        "symbol": job.symbol,
        "dataset_version": job.dataset_version,
        "source": job.source,
        **market_input_digests(job),
        "study_code_sha256": artifact_digest(
            {
                name: package.joinpath(name).read_text(encoding="utf-8")
                for name in ("research_qlib_backend.py", "research_qlib_study.py", "research_model_study.py")
            }
        ),
        "research_engine": {
            "name": "qlib",
            "version": RELEASE,
            "libraries": {name: version(name) for name in ("numpy", "pandas", "scikit-learn")},
            "factor_source": FACTOR_SOURCE,
            "model_source": MODEL_SOURCE,
            "factors": [{"name": name, "expression": expression} for name, expression in expressions.items()],
            "factor_frequency": "60min",
        },
        "engine": "nautilus_trader",
        "engine_version": version("nautilus_trader"),
        "spec": {"horizon_hours": horizon, "penalties": penalties},
        "signal_delay_hours": delay,
        "prediction_deadband_bps": threshold,
        "development": folds,
        "selection": {
            "penalty": winner,
            "criterion": "pooled_development_squared_error",
            "candidates": [{"penalty": penalty, "squared_error_bps2": totals[penalty]} for penalty in penalties],
        },
        "holdout": {
            "training": boundary,
            "fit": fit,
            "fit_sha256": artifact_digest(fit),
            "metrics": scores,
            "training_mean_baseline": baseline,
            "predictions": [
                {
                    "entry_ms": row.entry_ms,
                    "signal_cutoff_ms": row.cutoff_ms,
                    "label_end_ms": row.label_end_ms,
                    "forecast_bps": prediction,
                    "observed_bps": row.label_bps,
                    "target_exposure": target,
                }
                for row, prediction, target in zip(evaluation, predictions, targets.values(), strict=True)
            ],
            "native": asdict(execution),
            "native_trace": execution_trace(trace),
            "native_factor_baseline": asdict(factor_baseline),
        },
    }
    return report | {"artifact_sha256": artifact_digest(report)}
