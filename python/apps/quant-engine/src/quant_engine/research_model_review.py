"""Review a registered fit after its original holdout has fully resolved."""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_data.model_evidence_store import ModelEvidenceDocument
from quant_execution.bybit_klines import HOUR_MS

from .bybit_operator_frame import parse_json_object, require_object
from .research_evaluation import Digest, implementation_digest
from .research_history import (
    HistoricalInput,
    HistoricalReplay,
    ReplayWindow,
    artifact_digest,
    market_input_digests,
    replay_research_targets,
)
from .research_model_artifacts import fit_code_digest
from .research_model_study import ModelStudySpec, _sample, _score
from .research_ridge import RidgeFit
from .strategy_selector import MIN_OOS_SAMPLE_COUNT

_BPS = Decimal(10_000)
_ZERO = Decimal(0)
_Vector = tuple[Decimal, Decimal, Decimal, Decimal, Decimal]
_Tolerance = Annotated[int, Field(ge=1, le=10_000)]


def model_review_ready_at_ms(end_ms: int, horizon_hours: int) -> int:
    """Wait for the final label candle and public data publication."""
    return end_ms + horizon_hours * HOUR_MS + 5_000


class FrozenReviewSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    format_version: Literal[1]
    end_ms: Annotated[int, Field(gt=0, le=2**53 - 1, multiple_of=HOUR_MS)]
    forecast_gap_increase_bps: _Tolerance
    native_gap_increase_bps: _Tolerance


class _RetainedFit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    mean: _Vector
    scale: tuple[Annotated[Decimal, Field(gt=0)], ...] = Field(min_length=5, max_length=5)
    intercept: Decimal
    coefficients: _Vector
    penalty: Annotated[Decimal, Field(gt=0, le=100)]
    training_sha256: Digest


@dataclass(frozen=True, slots=True)
class OriginalModelReview:
    prior: dict[str, object]
    holdout: dict[str, object]
    samples: int
    horizon_hours: int
    last_label_ms: int


def original_model_review(
    registered: dict[str, object],
    training_evidence: dict[str, object],
) -> OriginalModelReview:
    manifest = require_object(registered["manifest"])
    version_key = registered["version_sha256"]
    report_text = training_evidence.get("report_text")
    if (
        training_evidence.get("kind") != "purged_model"
        or training_evidence.get("version_sha256") != version_key
        or not isinstance(report_text, str)
    ):
        raise ValueError("model_review_training_evidence_mismatch")
    prior = parse_json_object(report_text.encode("utf-8"))
    holdout = require_object(prior["holdout"])
    predictions = holdout["predictions"]
    if not isinstance(predictions, list) or not MIN_OOS_SAMPLE_COUNT <= len(predictions) <= 168:
        raise ValueError("model_review_sample_count_invalid")
    horizon = manifest["horizon_hours"]
    last_label = require_object(predictions[-1])["label_end_ms"]
    if type(horizon) is not int or not 1 <= horizon <= 12 or type(last_label) is not int:
        raise ValueError("model_review_training_evidence_invalid")
    return OriginalModelReview(prior, holdout, len(predictions), horizon, last_label)


def review_runtime_matches(manifest: dict[str, object]) -> bool:
    """A retained fit requires the feature, fitting and replay implementations it was reviewed with."""
    expected = {
        "feature_code_sha256": implementation_digest(),
        "fit_code_sha256": fit_code_digest(),
        "engine_version": version("nautilus_trader"),
    }
    return all(manifest.get(key) == value for key, value in expected.items())


def review_model(
    job: HistoricalInput,
    spec: FrozenReviewSpec,
    registered: dict[str, object],
    training_evidence: dict[str, object],
    dataset_bytes_sha256: str,
) -> ModelEvidenceDocument:
    original = original_model_review(registered, training_evidence)
    manifest = require_object(registered["manifest"])
    version_key = registered["version_sha256"]
    prior, holdout = original.prior, original.holdout
    market = market_input_digests(job)
    expected = {
        "symbol": job.symbol,
        "cost_model_sha256": market["cost_model_sha256"],
        "fit_sha256": holdout["fit_sha256"],
    }
    if (
        not review_runtime_matches(manifest)
        or any(manifest.get(key) != value for key, value in expected.items())
        or job.source != prior["source"]
    ):
        raise ValueError("model_review_scope_mismatch")

    count, horizon, last_label = original.samples, original.horizon_hours, original.last_label_ms
    job.require_closed()
    start = spec.end_ms - count * HOUR_MS
    first = (start - job.candles[0].start_ms) // HOUR_MS
    end = first + count
    if first < job.first_replay_index or end + horizon - 1 >= len(job.candles):
        raise ValueError("model_review_window_unavailable")
    if job.candles[first - job.costs.delay_hours].start_ms <= last_label:
        raise ValueError("model_review_overlaps_original_holdout")

    fit = _RetainedFit.model_validate(manifest["fit"])
    model = RidgeFit(fit.mean, fit.scale, fit.intercept, fit.coefficients)
    rows = tuple(_sample(job, index, horizon) for index in range(first, end))
    outcomes = tuple(model.predict(row.inputs) for row in rows)
    _, forecasts = _score(rows, outcomes)
    _, mean = _score(rows, (fit.intercept,) * count)
    band = Decimal(str(prior["prediction_deadband_bps"]))
    targets = {i: value.compare(_ZERO) if abs(value) > band else _ZERO for i, value in enumerate(outcomes, first)}
    window = ReplayWindow("frozen_review", first, end)
    result, _ = replay_research_targets(job, window, targets)
    baseline, _ = HistoricalReplay(job, "alpha158_subset", through_index=end).measure(window)
    checks = _checks(holdout, forecasts, mean, result.metrics, baseline.metrics, spec)
    degraded = any(check["triggered"] for check in checks.values())
    impaired = bool(result.metrics["historical_equity_impaired"] or baseline.metrics["historical_equity_impaired"])
    if impaired:
        state = "impaired"
    else:
        state = "degraded" if degraded else "within_tolerances"
    candidate = (
        {
            "action": "repeat_purged_study",
            "comparison_version_sha256": version_key,
            "spec": ModelStudySpec.model_validate(
                {"format_version": 1, **require_object(prior["spec"])}, strict=False
            ).model_dump(mode="json"),
        }
        if state != "within_tolerances"
        else None
    )
    report = {
        "format_version": 1,
        "purpose": "research_frozen_model_review",
        "version_sha256": version_key,
        "training_evidence_sha256": training_evidence["evidence_sha256"],
        "review_code_sha256": artifact_digest(Path(__file__).read_text(encoding="utf-8")),
        "state": state,
        "symbol": job.symbol,
        "dataset_version": job.dataset_version,
        "dataset_bytes_sha256": dataset_bytes_sha256,
        "source": job.source,
        **market,
        "last_original_label_ms": last_label,
        "spec": spec.model_dump(mode="json"),
        "metrics": forecasts,
        "training_mean_baseline": mean,
        "native": asdict(result),
        "native_factor_baseline": asdict(baseline),
        "checks": checks,
        "candidate_experiment": candidate,
        "predictions": [
            {
                "entry_ms": row.entry_ms,
                "cutoff_ms": row.cutoff_ms,
                "label_end_ms": row.label_end_ms,
                "forecast_bps": value,
                "observed_bps": row.label_bps,
                "target_exposure": target,
            }
            for row, value, target in zip(rows, outcomes, targets.values(), strict=True)
        ],
    }
    key = artifact_digest(report)
    text = json.dumps(
        report | {"artifact_sha256": key}, default=str, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return ModelEvidenceDocument("frozen_review", key, text, {})


def _checks(
    holdout: dict[str, object],
    forecasts: dict[str, object],
    mean: dict[str, object],
    result: Mapping[str, object],
    baseline: Mapping[str, object],
    spec: FrozenReviewSpec,
) -> dict[str, dict[str, object]]:
    def difference(left: Mapping[str, object], right: Mapping[str, object], key: str) -> Decimal:
        return Decimal(str(left[key])) - Decimal(str(right[key]))

    prior_mae = difference(
        require_object(holdout["metrics"]), require_object(holdout["training_mean_baseline"]), "mae_bps"
    )
    prior_result = require_object(require_object(holdout["native"])["metrics"])
    prior_baseline = require_object(require_object(holdout["native_factor_baseline"])["metrics"])
    return {
        name: {
            "prior_gap_bps": prior,
            "current_gap_bps": current,
            "gap_increase_bps": current - prior,
            "triggered": current > 0 and current - prior >= tolerance,
        }
        for name, prior, current, tolerance in (
            ("forecast_error", prior_mae, difference(forecasts, mean, "mae_bps"), spec.forecast_gap_increase_bps),
            (
                "native_return",
                difference(prior_baseline, prior_result, "net_return") * _BPS,
                difference(baseline, result, "net_return") * _BPS,
                spec.native_gap_increase_bps,
            ),
        )
    }
