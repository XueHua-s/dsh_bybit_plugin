"""Advance one research-only candidate experiment through immutable reviews."""

import json
from dataclasses import replace

from quant_data.model_evidence_store import ModelEvidenceDocument

from .bybit_operator_frame import parse_json_object, require_object
from .research_history import HistoricalInput, artifact_digest
from .research_model_study import _PERIOD, ModelStudySpec, _study_windows, run_model_study


def experiment_status(report: dict[str, object]) -> dict[str, object]:
    state = report.get("scheduled_experiment")
    if state is None:
        return {}
    return {key: value for key, value in require_object(state).items() if key != "study"}


def advance_model_experiment(
    evidence: ModelEvidenceDocument, previous: dict[str, object], job: HistoricalInput
) -> ModelEvidenceDocument:
    """Attach a durable transition to the same review that triggered or measured it."""
    report = parse_json_object(evidence.report_text.encode("utf-8"))
    experiment = experiment_status(previous)
    if experiment.get("state") == "queued":
        experiment = _measure(experiment, report, job)
    elif report["candidate_experiment"] is not None and previous.get("state") in (None, "within_tolerances"):
        rows = _observations(report["predictions"], "cutoff_ms")
        experiment = {
            "state": "queued",
            "trigger_end_ms": require_object(report["spec"])["end_ms"],
            "trigger_dataset_sha256": report["dataset_bytes_sha256"],
            "trigger_last_label_ms": rows[-1][2],
            "incumbent_version_sha256": report["version_sha256"],
            "spec": require_object(report["candidate_experiment"])["spec"],
        }
    if not experiment:
        return evidence
    report.pop("artifact_sha256")
    report["scheduled_experiment"] = experiment
    checksum = artifact_digest(report)
    text = json.dumps(
        report | {"artifact_sha256": checksum}, default=str, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return replace(evidence, artifact_sha256=checksum, report_text=text)


def _measure(experiment: dict[str, object], incumbent: dict[str, object], job: HistoricalInput) -> dict[str, object]:
    spec = ModelStudySpec.model_validate(experiment["spec"])
    _, holdout = _study_windows(job, spec.horizon_hours)
    first_feature = job.candles[holdout.first - job.costs.delay_hours - _PERIOD - 1].start_ms
    last_label = experiment["trigger_last_label_ms"]
    if type(last_label) is not int or experiment["incumbent_version_sha256"] != incumbent["version_sha256"]:
        raise ValueError("scheduled_experiment_trigger_mismatch")
    if first_feature <= last_label:
        return experiment
    study = run_model_study(job, spec)
    candidate = require_object(study["holdout"])
    prior_rows = _observations(incumbent["predictions"], "cutoff_ms")
    if _observations(candidate["predictions"], "signal_cutoff_ms") != prior_rows:
        raise ValueError("scheduled_experiment_holdout_mismatch")
    return experiment | {
        "state": "completed",
        "completed_end_ms": require_object(incumbent["spec"])["end_ms"],
        "dataset_sha256": incumbent["dataset_bytes_sha256"],
        "holdout_first_feature_ms": first_feature,
        "holdout_first_entry_ms": prior_rows[0][0],
        "holdout_last_label_ms": prior_rows[-1][2],
        "holdout_samples": len(prior_rows),
        "candidate_fit_sha256": candidate["fit_sha256"],
        "study_sha256": study["artifact_sha256"],
        "incumbent": _outcome(incumbent),
        "candidate": _outcome(candidate),
        "study": study,
    }


def _observations(rows: object, cutoff: str) -> list[tuple[object, object, object, str]]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("scheduled_experiment_observations_missing")
    observations = (require_object(row) for row in rows)
    return [(row["entry_ms"], row[cutoff], row["label_end_ms"], str(row["observed_bps"])) for row in observations]


def _outcome(report: dict[str, object]) -> dict[str, object]:
    native = require_object(require_object(report["native"])["metrics"])
    return {
        "forecast_mae_bps": require_object(report["metrics"])["mae_bps"],
        "native_net_return": native["net_return"],
        "historical_equity_impaired": native["historical_equity_impaired"],
    }
