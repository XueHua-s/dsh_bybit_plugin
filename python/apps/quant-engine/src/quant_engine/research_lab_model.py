"""Project frozen-model evaluation and verified ledger evidence without raw report text."""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from sqlite3 import Connection, connect

from quant_data.migrations import revision_is_at_least
from quant_data.model_evidence_store import MODEL_EVIDENCE_REVISION, ModelEvidenceDocument, ModelEvidenceStore
from quant_data.postgres_runtime import postgres_service_engine
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from .bybit_operator_frame import parse_json_object, require_object
from .research_lab_models import (
    ForecastMetrics,
    LabReport,
    ModelCheck,
    ModelEvaluationRequest,
    ModelEvaluationSummary,
    RegisteredEvidenceSummary,
)
from .research_strategy_models import StrategyDataset, StrategyMetric


class ResearchModelLedger:
    """Read model evidence from an already migrated source ledger."""

    def __init__(self, source: Path | str) -> None:
        self._engine = (
            _readonly_sqlite(source)
            if isinstance(source, Path)
            else postgres_service_engine(source).execution_options(postgresql_readonly=True)
        )
        try:
            with self._engine.connect() as connection:
                if not revision_is_at_least(connection, MODEL_EVIDENCE_REVISION):
                    raise ValueError("research_model_database_requires_migration")
        except SQLAlchemyError:
            self._engine.dispose()
            raise RuntimeError("research_model_database_unavailable") from None
        except BaseException:
            self._engine.dispose()
            raise
        self.records = ModelEvidenceStore(sessionmaker(self._engine))

    def close(self) -> None:
        self._engine.dispose()

    def summary(self, key: str) -> LabReport:
        row = self.records.evidence(key)
        summary = RegisteredEvidenceSummary.model_validate(
            {
                "kind": "registered_model_evidence",
                "version_sha256": row["version_sha256"],
                "evidence_kind": row["kind"],
                "artifact_sha256": row["artifact_sha256"],
                "report_bytes_sha256": row["report_bytes_sha256"],
            }
        )
        return LabReport.model_validate(
            {
                "report_sha256": row["evidence_sha256"],
                "created_at_ms": row["recorded_at_ms"],
                "summary": summary,
                "research_only": True,
                "deployment_eligible": False,
            }
        )


def _readonly_sqlite(path: Path) -> Engine:
    target = path.expanduser().resolve(strict=True)
    if not target.is_file():
        raise ValueError("research_model_database_invalid")

    def open_readonly() -> Connection:
        return connect(f"{target.as_uri()}?mode=ro", uri=True, check_same_thread=False)

    return create_engine("sqlite://", creator=open_readonly, poolclass=NullPool)


def _decimal(value: object) -> str:
    if not isinstance(value, (float, str, int)) or isinstance(value, bool):
        raise TypeError("invalid_lab_metric")
    result = Decimal(str(value))
    exponent = result.as_tuple().exponent
    if not isinstance(exponent, int) or result.adjusted() >= 28 or exponent < -36:
        raise ValueError("invalid_lab_metric")
    return format(result, "f")


def _forecast(raw: object) -> ForecastMetrics:
    row = require_object(raw)
    return ForecastMetrics.model_validate(
        {
            "samples": row["samples"],
            "mse_bps2": _decimal(row["mse_bps2"]),
            "mae_bps": _decimal(row["mae_bps"]),
        }
    )


def _metrics(raw: Mapping[str, object]) -> list[StrategyMetric]:
    return [
        StrategyMetric.model_validate({"name": name, "value": value})
        for name, value in require_object(raw["metrics"]).items()
    ]


def project_evaluation(
    evidence: ModelEvidenceDocument, archive: StrategyDataset, request: ModelEvaluationRequest
) -> ModelEvaluationSummary:
    raw = parse_json_object(evidence.report_text.encode("utf-8"))
    if (
        raw["version_sha256"] != request.version_sha256
        or raw["training_evidence_sha256"] != request.training_evidence_sha256
        or raw["dataset_bytes_sha256"] != archive.archive_bytes_sha256
        or raw["artifact_sha256"] != evidence.artifact_sha256
    ):
        raise ValueError("research_model_evaluation_scope_changed")
    native = require_object(raw["native"])
    baseline = require_object(raw["native_factor_baseline"])
    predictions = raw["predictions"]
    if not isinstance(predictions, list) or not predictions:
        raise ValueError("research_model_predictions_unavailable")
    checks = []
    for name, data in require_object(raw["checks"]).items():
        row = require_object(data)
        checks.append(
            ModelCheck.model_validate(
                {
                    "name": name,
                    "prior_gap_bps": _decimal(row["prior_gap_bps"]),
                    "current_gap_bps": _decimal(row["current_gap_bps"]),
                    "gap_increase_bps": _decimal(row["gap_increase_bps"]),
                    "triggered": row["triggered"],
                }
            )
        )
    return ModelEvaluationSummary.model_validate(
        {
            "kind": "model_evaluation",
            "dataset": archive,
            "version_sha256": request.version_sha256,
            "training_evidence_sha256": request.training_evidence_sha256,
            "native_artifact_sha256": evidence.artifact_sha256,
            "review_code_sha256": raw["review_code_sha256"],
            "review": raw["spec"],
            "state": raw["state"],
            "last_original_label_ms": raw["last_original_label_ms"],
            "first_signal_cutoff_ms": require_object(predictions[0])["cutoff_ms"],
            "evaluation_start_ms": native["start_ms"],
            "evaluation_end_ms": native["end_ms"],
            "last_label_end_ms": require_object(predictions[-1])["label_end_ms"],
            "forecast": _forecast(raw["metrics"]),
            "training_mean_baseline": _forecast(raw["training_mean_baseline"]),
            "native_trace_sha256": native["trace_sha256"],
            "native_baseline_trace_sha256": baseline["trace_sha256"],
            "native": _metrics(native),
            "native_baseline": _metrics(baseline),
            "checks": checks,
        }
    )
