"""Reproduce research reports before permitting durable model evidence."""

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from importlib.resources import files
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from quant_data.model_evidence_store import EvidenceKind, ModelEvidenceDocument

from .bybit_operator_frame import parse_json_object, require_object
from .research_cpcv import CpcvSpec, run_cpcv
from .research_evaluation import Digest
from .research_history import HistoricalInput, artifact_digest
from .research_model_study import ModelStudySpec, run_model_study

_WheelName = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,145}.whl$")]
_COMMON = ("symbol", "dataset_version", "data_sha256", "cost_model_sha256", "feature_code_sha256", "engine_version")


class _IsolationReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    runtime_sha256: Digest
    network_disabled: Literal[True]
    credential_free: Literal[True]
    host_bytes_equal: Literal[True]
    wheels_sha256: Annotated[dict[_WheelName, Digest], Field(min_length=1, max_length=32)]
    dataset_bytes_sha256: Digest
    spec_bytes_sha256: Digest
    report_bytes_sha256: Digest

    @field_validator("network_disabled", "credential_free", "host_bytes_equal", mode="before")
    @classmethod
    def require_boolean_attestation(cls, value: object) -> Literal[True]:
        if value is not True:
            raise ValueError("model_isolation_attestation_required")
        return True


@dataclass(frozen=True, slots=True)
class ExperimentFiles:
    dataset: bytes
    spec: bytes
    report: bytes
    receipt: bytes


def prepare_model_record(
    documents: ExperimentFiles, hypothesis: str
) -> tuple[dict[str, object], ModelEvidenceDocument]:
    description = hypothesis.strip()
    if not description or len(description) > 1000 or not description.isprintable():
        raise ValueError("model_research_hypothesis_invalid")
    report, evidence = _verify(documents, "purged_model", description)
    holdout = require_object(report["holdout"])
    fit = require_object(holdout["fit"])
    manifest = _binding(report, evidence, _penalty(fit["penalty"])) | {
        "format_version": 1,
        "method": report["method"],
        "source_repository": "internal://bybit-quant",
        "license": "MIT",
        "factor_reference": report["factor_reference"],
        "fit_sha256": holdout["fit_sha256"],
        "fit": fit,
    }
    return manifest, evidence


def prepare_model_attachment(documents: ExperimentFiles, manifest: dict[str, object]) -> ModelEvidenceDocument:
    report, evidence = _verify(documents, "cpcv", None)
    parameters = require_object(report["spec"])
    observed = _binding(report, evidence, _penalty(parameters["penalty"]))
    if any(manifest.get(key) != value for key, value in observed.items()):
        raise ValueError("model_evidence_scope_mismatch")
    return evidence


def _penalty(value: object) -> str:
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise TypeError("model_evidence_penalty_invalid")
    return format(Decimal(str(value)).normalize(), "f")


def _binding(report: dict[str, object], evidence: ModelEvidenceDocument, penalty: str) -> dict[str, object]:
    return {key: report[key] for key in _COMMON} | {
        "fit_code_sha256": fit_code_digest(),
        "dataset_bytes_sha256": evidence.isolation["dataset_bytes_sha256"],
        "horizon_hours": require_object(report["spec"])["horizon_hours"],
        "penalty": penalty,
    }


def fit_code_digest() -> str:
    package = files("quant_engine")
    return artifact_digest(
        {
            name: package.joinpath(name).read_text(encoding="utf-8")
            for name in ("research_model_study.py", "research_ridge.py")
        }
    )


def _verify(
    documents: ExperimentFiles, kind: EvidenceKind, hypothesis: str | None
) -> tuple[dict[str, object], ModelEvidenceDocument]:
    receipt = _IsolationReceipt.model_validate(parse_json_object(documents.receipt))
    offered = (documents.dataset, documents.spec, documents.report)
    digests = (receipt.dataset_bytes_sha256, receipt.spec_bytes_sha256, receipt.report_bytes_sha256)
    if any(hashlib.sha256(raw).hexdigest() != expected for raw, expected in zip(offered, digests, strict=True)):
        raise ValueError("model_isolation_bytes_mismatch")
    job = HistoricalInput.model_validate(parse_json_object(documents.dataset))
    parameters = parse_json_object(documents.spec)
    observed = parse_json_object(documents.report)
    if kind == "purged_model":
        expected_report = run_model_study(job, ModelStudySpec.model_validate(parameters))
    else:
        expected_report = run_cpcv(job, CpcvSpec.model_validate(parameters))
    if artifact_digest(observed) != artifact_digest(expected_report):
        raise ValueError("model_research_report_not_reproduced")
    artifact = observed.get("artifact_sha256")
    if not isinstance(artifact, str):
        raise TypeError("model_research_artifact_unavailable")
    return observed, ModelEvidenceDocument(
        kind, artifact, documents.report.decode("utf-8"), receipt.model_dump(mode="json"), hypothesis
    )
