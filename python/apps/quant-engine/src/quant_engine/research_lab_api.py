"""Model-facing research tools. No command, credential, or source-code execution input."""

from decimal import DecimalException
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import Field, ValidationError
from quant_data.research_artifacts import ArtifactKind, ArtifactRecord, ResearchArtifactStore
from sqlalchemy.exc import SQLAlchemyError

from .bybit_operator_frame import parse_json_object, require_object
from .research_candidate import generate_candidate
from .research_candidate_validation import validate_candidate
from .research_evaluation import Digest
from .research_factor import research_factor
from .research_lab_model import ResearchModelLedger, project_evaluation
from .research_lab_models import (
    CandidateRecord,
    CandidateRequest,
    CandidateSummary,
    CandidateValidationRequest,
    FactorRequest,
    FactorSummary,
    LabReport,
    ModelEvaluationRequest,
    ReportKind,
    StrategyCandidateList,
)
from .research_model_review import review_model
from .research_scheduled_review import (
    MAX_REVIEW_SCHEDULES,
    ScheduledResearchPin,
    ScheduledResearchReviews,
    read_scheduled_research,
)
from .research_strategy_api import StrategyResearch, StrategyResearchError

FACTOR_PATH = "/api/v1/research/factors"
CANDIDATE_PATH = "/api/v1/research/candidates"
CANDIDATE_VALIDATION_PATH = "/api/v1/research/candidate-validations"
MODEL_REVIEW_PATH = "/api/v1/research/model-evaluations"
LAB_POST_PATHS = (FACTOR_PATH, CANDIDATE_PATH, CANDIDATE_VALIDATION_PATH, MODEL_REVIEW_PATH)


def _report(record: ArtifactRecord) -> LabReport:
    body = parse_json_object(record.document_json.encode("ascii"))
    summary = require_object(body["summary"])
    if summary["kind"] != record.kind:
        raise ValueError("research_artifact_kind_mismatch")
    return LabReport.model_validate(
        {
            "report_sha256": record.digest,
            "created_at_ms": record.created_at_ms,
            "research_only": True,
            "deployment_eligible": False,
            "summary": summary,
        }
    )


class ResearchLab:
    def __init__(
        self,
        archives: StrategyResearch,
        artifacts: ResearchArtifactStore | None,
        models: ResearchModelLedger | None,
        review_schedules: tuple[ScheduledResearchPin, ...] = (),
    ) -> None:
        self._archives = archives
        self._artifacts = artifacts
        self._models = models
        if (
            len(review_schedules) > MAX_REVIEW_SCHEDULES
            or len({pin.symbol for pin in review_schedules}) != len(review_schedules)
            or (review_schedules and models is None)
        ):
            raise ValueError("research_review_schedules_invalid")
        self._review_schedules = review_schedules

    def close(self) -> None:
        if self._artifacts is not None:
            self._artifacts.close()
        if self._models is not None:
            self._models.close()

    def _store(self) -> ResearchArtifactStore:
        if self._artifacts is None:
            raise HTTPException(503, "research_artifact_store_unconfigured")
        return self._artifacts

    def _get(self, kind: ArtifactKind, key: str) -> LabReport:
        try:
            row = self._store().get(kind, key)
            if row is None:
                raise HTTPException(404, "research_report_not_found")
            return _report(row)
        except (SQLAlchemyError, KeyError, ValueError, TypeError) as error:
            raise HTTPException(503, "research_artifact_unavailable") from error

    def report(self, kind: ReportKind, key: str) -> LabReport:
        if kind != "registered_model_evidence":
            return self._get(kind, key)
        if self._models is None:
            raise HTTPException(503, "research_model_ledger_unconfigured")
        try:
            return self._models.summary(key)
        except ValidationError as error:
            raise HTTPException(503, "research_model_evidence_invalid") from error
        except ValueError as error:
            raise HTTPException(404, "research_model_evidence_not_found") from error
        except (SQLAlchemyError, KeyError, TypeError, RuntimeError) as error:
            raise HTTPException(503, "research_model_ledger_unavailable") from error

    def factor(self, request: FactorRequest) -> LabReport:
        store = self._store()
        data, archive = self._archives.dataset(request.dataset_version)
        try:
            summary, evidence = research_factor(data, archive, request.factor, request.horizon_hours)
            return _report(store.retain("factor", {"summary": summary.model_dump(mode="json"), "samples": evidence}))
        except (SQLAlchemyError, KeyError, ValueError, TypeError, DecimalException) as error:
            raise HTTPException(503, "research_factor_unavailable") from error

    def scheduled_reviews(self) -> ScheduledResearchReviews:
        if self._models is None or not self._review_schedules:
            return ScheduledResearchReviews(items=[])
        try:
            return read_scheduled_research(self._models.records, self._review_schedules)
        except (SQLAlchemyError, KeyError, ValueError, TypeError, AttributeError, DecimalException):
            raise HTTPException(503, "research_scheduled_review_unavailable") from None

    def candidate(self, request: CandidateRequest) -> LabReport:
        store = self._store()
        data, archive = self._archives.dataset(request.dataset_version)
        related = self._get("factor", request.factor_report_sha256).summary
        if not isinstance(related, FactorSummary):
            raise HTTPException(503, "research_artifact_kind_mismatch")
        try:
            summary = generate_candidate(data, archive, request, related)
        except ValueError as error:
            raise HTTPException(422, "research_candidate_invalid") from error
        try:
            return _report(store.retain("strategy_candidate", {"summary": summary.model_dump(mode="json")}))
        except (SQLAlchemyError, KeyError, ValueError, TypeError) as error:
            raise HTTPException(503, "research_candidate_unavailable") from error

    def candidates(self) -> StrategyCandidateList:
        try:
            items = []
            for artifact in self._store().recent("strategy_candidate"):
                summary = _report(artifact).summary
                if not isinstance(summary, CandidateSummary):
                    raise TypeError("research_artifact_kind_mismatch")
                items.append(
                    CandidateRecord(
                        report_sha256=artifact.digest, created_at_ms=artifact.created_at_ms, summary=summary
                    )
                )
            return StrategyCandidateList(items=items)
        except (SQLAlchemyError, KeyError, ValueError, TypeError) as error:
            raise HTTPException(503, "research_candidate_unavailable") from error

    def validate_candidate(self, request: CandidateValidationRequest) -> LabReport:
        store = self._store()
        if not store.candidate_validation_enabled:
            raise HTTPException(503, "research_candidate_validation_requires_migration")
        data, archive = self._archives.dataset(request.dataset_version)
        candidate = self._get("strategy_candidate", request.candidate_report_sha256).summary
        if not isinstance(candidate, CandidateSummary):
            raise HTTPException(503, "research_artifact_kind_mismatch")
        with self._archives.native_run():
            try:
                document = validate_candidate(data, archive, request.candidate_report_sha256, candidate)
            except (ValueError, DecimalException) as error:
                raise HTTPException(422, "research_candidate_validation_scope_invalid") from error
            except (RuntimeError, TypeError, KeyError) as error:
                raise HTTPException(503, "research_candidate_validation_unavailable") from error
            try:
                return _report(store.retain("strategy_candidate_validation", document))
            except (SQLAlchemyError, KeyError, ValueError, TypeError) as error:
                raise HTTPException(503, "research_candidate_validation_unavailable") from error

    def evaluate(self, request: ModelEvaluationRequest) -> LabReport:
        store = self._store()
        data, archive = self._archives.dataset(request.dataset_version)
        if self._models is None:
            raise HTTPException(503, "research_model_ledger_unconfigured")
        try:
            version = self._models.records.version(request.version_sha256)
            training = self._models.records.evidence(request.training_evidence_sha256)
        except ValueError as error:
            raise HTTPException(404, "research_model_or_training_not_found") from error
        except (SQLAlchemyError, RuntimeError) as error:
            raise HTTPException(503, "research_model_ledger_unavailable") from error
        with self._archives.native_run():
            try:
                evidence = review_model(data, request.review, version, training, archive.archive_bytes_sha256)
            except (ValueError, KeyError, TypeError, DecimalException) as error:
                raise HTTPException(422, "research_model_review_scope_invalid") from error
            except RuntimeError as error:
                raise HTTPException(503, "research_model_review_unavailable") from error
            try:
                summary = project_evaluation(evidence, archive, request)
                return _report(
                    store.retain(
                        "model_evaluation",
                        {
                            "summary": summary.model_dump(mode="json"),
                            "native_report": parse_json_object(evidence.report_text.encode("utf-8")),
                        },
                    )
                )
            except (SQLAlchemyError, KeyError, ValueError, TypeError, DecimalException) as error:
                raise HTTPException(503, "research_model_report_unavailable") from error


def research_lab_router(lab: ResearchLab) -> APIRouter:
    router = APIRouter()
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": StrategyResearchError} for code in (404, 409, 413, 422, 503)
    }

    @router.post(FACTOR_PATH, responses=errors)
    def factor(request: FactorRequest) -> LabReport:
        return lab.factor(request)

    @router.post(CANDIDATE_PATH, responses=errors)
    def candidate(request: CandidateRequest) -> LabReport:
        return lab.candidate(request)

    @router.get(CANDIDATE_PATH, responses={503: {"model": StrategyResearchError}})
    def candidates() -> StrategyCandidateList:
        return lab.candidates()

    @router.post(CANDIDATE_VALIDATION_PATH, responses=errors)
    def candidate_validation(request: CandidateValidationRequest) -> LabReport:
        return lab.validate_candidate(request)

    @router.post(MODEL_REVIEW_PATH, responses=errors)
    def model(request: ModelEvaluationRequest) -> LabReport:
        return lab.evaluate(request)

    @router.get("/api/v1/research/reports/{kind}/{report_sha256}", responses=errors)
    def report(kind: ReportKind, report_sha256: Annotated[Digest, Field()]) -> LabReport:
        return lab.report(kind, report_sha256)

    @router.get("/api/v1/research/scheduled-reviews", responses={503: {"model": StrategyResearchError}})
    def scheduled_reviews() -> ScheduledResearchReviews:
        return lab.scheduled_reviews()

    return router
