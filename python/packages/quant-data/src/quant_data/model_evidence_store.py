"""Transactional, content-addressed research storage with no deployment authority."""

import hashlib
import json
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, defer, sessionmaker

from .admission_contracts import digest
from .commands import LedgerConflict, fingerprint
from .models import ResearchModelEvidence, ResearchModelReviewRun, ResearchModelVersion
from .write_transaction import serialized_write

MODEL_EVIDENCE_REVISION = "0012_model_evidence"
MODEL_SCHEDULE_REVISION = "0013_model_review_runs"
type EvidenceKind = Literal["purged_model", "cpcv", "frozen_review", "model_paper"]


@dataclass(frozen=True, slots=True)
class ModelEvidenceDocument:
    kind: EvidenceKind
    artifact_sha256: str
    report_text: str
    isolation: dict[str, object]
    hypothesis: str | None = None


@dataclass(frozen=True, slots=True)
class ScheduledReviewRun:
    end_ms: int
    evidence_sha256: str
    dataset_sha256: str
    recorded_at_ms: int


@dataclass(frozen=True, slots=True)
class ScheduledReviewEvidence:
    run: ScheduledReviewRun
    report_text: str
    schedule_json: str


def _scheduled_run(row: ResearchModelReviewRun) -> ScheduledReviewRun:
    return ScheduledReviewRun(row.end_ms, row.evidence_digest, row.dataset_digest, row.recorded_at_ms)


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _evidence_digest(
    version_digest: str, kind: str, artifact: str, report_text: str, isolation_json: str, hypothesis: str | None
) -> str:
    report_digest = hashlib.sha256(report_text.encode("utf-8")).hexdigest()
    return fingerprint(_canonical([version_digest, kind, artifact, report_digest, isolation_json, hypothesis]))


def verify_model_evidence(row: ResearchModelEvidence) -> None:
    actual = _evidence_digest(
        row.version_digest, row.kind, row.artifact_sha256, row.report_text, row.isolation_json, row.hypothesis
    )
    if actual != row.digest:
        raise LedgerConflict("model_evidence_digest_conflict")


def store_model_evidence(session: Session, version: str, evidence: ModelEvidenceDocument, now_ms: int) -> str:
    """Publish a verified document as part of its producer's transaction."""
    digest(evidence.artifact_sha256)
    isolation_json = _canonical(evidence.isolation)
    checksum = _evidence_digest(
        version, evidence.kind, evidence.artifact_sha256, evidence.report_text, isolation_json, evidence.hypothesis
    )
    current = session.get(ResearchModelEvidence, checksum)
    if current is None:
        session.add(
            ResearchModelEvidence(
                digest=checksum,
                version_digest=version,
                kind=evidence.kind,
                artifact_sha256=evidence.artifact_sha256,
                report_text=evidence.report_text,
                isolation_json=isolation_json,
                hypothesis=evidence.hypothesis,
                recorded_at_ms=now_ms,
            )
        )
    else:
        verify_model_evidence(current)
    return checksum


class ModelEvidenceStore:
    """Store verified records without granting model or strategy approval."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def record(self, manifest: dict[str, object], evidence: ModelEvidenceDocument, now_ms: int) -> dict[str, object]:
        symbol = manifest.get("symbol")
        if not isinstance(symbol, str) or not 1 <= len(symbol) <= 32 or evidence.kind != "purged_model":
            raise ValueError("model_version_manifest_invalid")
        text = _canonical(manifest)
        version = fingerprint(text)
        with serialized_write(self._sessions) as session:
            current = session.get(ResearchModelVersion, version)
            if current is None:
                session.add(
                    ResearchModelVersion(digest=version, symbol=symbol, manifest_json=text, recorded_at_ms=now_ms)
                )
                session.flush()
            elif current.manifest_json != text or current.symbol != symbol:
                raise LedgerConflict("model_version_digest_conflict")
            checksum = store_model_evidence(session, version, evidence, now_ms)
            return {"state": "research_only", "version_sha256": version, "evidence_sha256": checksum}

    def attach(self, version: str, evidence: ModelEvidenceDocument, now_ms: int) -> dict[str, object]:
        if evidence.kind not in {"cpcv", "frozen_review"}:
            raise ValueError("model_evidence_kind_invalid")
        with serialized_write(self._sessions) as session:
            self._version_row(session, version)
            checksum = store_model_evidence(session, version, evidence, now_ms)
            return {"state": "research_only", "version_sha256": version, "evidence_sha256": checksum}

    def record_scheduled_review(
        self,
        schedule: dict[str, object],
        end_ms: int,
        dataset: bytes,
        evidence: ModelEvidenceDocument,
        now_ms: int,
    ) -> ScheduledReviewRun:
        version = schedule.get("model_version_sha256")
        if not isinstance(version, str) or evidence.kind != "frozen_review" or not 1 <= len(dataset) <= 4_194_304:
            raise ValueError("scheduled_review_scope_invalid")
        schedule_json = _canonical(schedule)
        schedule_digest = fingerprint(schedule_json)
        data_digest = hashlib.sha256(dataset).hexdigest()
        self._require_review_scope(schedule, end_ms, data_digest, evidence.report_text)
        with serialized_write(self._sessions) as session:
            current = session.get(ResearchModelReviewRun, (schedule_digest, end_ms))
            if current is not None:
                return self._scheduled_receipt(session, current)
            self._version_row(session, version)
            checksum = store_model_evidence(session, version, evidence, now_ms)
            session.flush()
            row = ResearchModelReviewRun(
                schedule_digest=schedule_digest,
                end_ms=end_ms,
                schedule_json=schedule_json,
                evidence_digest=checksum,
                dataset_digest=data_digest,
                dataset=dataset,
                recorded_at_ms=now_ms,
            )
            session.add(row)
            return ScheduledReviewRun(end_ms, checksum, data_digest, now_ms)

    def latest_scheduled_review(self, schedule: str) -> ScheduledReviewRun | None:
        digest(schedule)
        with self._sessions() as session:
            latest = session.scalar(
                select(ResearchModelReviewRun)
                .where(ResearchModelReviewRun.schedule_digest == schedule)
                .order_by(ResearchModelReviewRun.end_ms.desc())
                .limit(1)
            )
            return None if latest is None else self._scheduled_receipt(session, latest)

    def latest_scheduled_evidence(
        self, schedule: str, *, limit: Literal[1, 2] = 2
    ) -> tuple[ScheduledReviewEvidence, ...]:
        """Read recent committed receipts and their verified immutable reports."""
        digest(schedule)
        with self._sessions() as session:
            rows = session.scalars(
                select(ResearchModelReviewRun)
                .options(defer(ResearchModelReviewRun.dataset))
                .where(ResearchModelReviewRun.schedule_digest == schedule)
                .order_by(ResearchModelReviewRun.end_ms.desc())
                .limit(limit)
            )
            return tuple(
                ScheduledReviewEvidence(
                    _scheduled_run(row), self._check_scheduled_evidence(session, row).report_text, row.schedule_json
                )
                for row in rows
            )

    def scheduled_input(self, schedule: str, end_ms: int) -> bytes:
        with self._sessions() as session:
            row = self._scheduled_row(session, schedule, end_ms)
            receipt = self._scheduled_receipt(session, row)
            if hashlib.sha256(row.dataset).hexdigest() != receipt.dataset_sha256:
                raise LedgerConflict("scheduled_review_dataset_digest_conflict")
            return row.dataset

    def scheduled_review(self, schedule: str, end_ms: int) -> ScheduledReviewRun:
        with self._sessions() as session:
            return self._scheduled_receipt(session, self._scheduled_row(session, schedule, end_ms))

    @staticmethod
    def _scheduled_row(session: Session, schedule: str, end_ms: int) -> ResearchModelReviewRun:
        digest(schedule)
        row = session.get(ResearchModelReviewRun, (schedule, end_ms))
        if row is None:
            raise ValueError("scheduled_review_input_unavailable")
        return row

    def _scheduled_receipt(self, session: Session, row: ResearchModelReviewRun) -> ScheduledReviewRun:
        self._check_scheduled_evidence(session, row)
        return _scheduled_run(row)

    def _check_scheduled_evidence(self, session: Session, row: ResearchModelReviewRun) -> ResearchModelEvidence:
        if fingerprint(row.schedule_json) != row.schedule_digest:
            raise LedgerConflict("scheduled_review_policy_digest_conflict")
        evidence = session.get(ResearchModelEvidence, row.evidence_digest)
        if evidence is None or evidence.kind != "frozen_review":
            raise LedgerConflict("scheduled_review_evidence_missing")
        verify_model_evidence(evidence)
        self._require_review_scope(json.loads(row.schedule_json), row.end_ms, row.dataset_digest, evidence.report_text)
        return evidence

    @staticmethod
    def _require_review_scope(schedule: dict[str, object], end_ms: int, dataset_digest: str, report_text: str) -> None:
        report = json.loads(report_text)
        if (
            report.get("version_sha256") != schedule.get("model_version_sha256")
            or report.get("dataset_bytes_sha256") != dataset_digest
            or report.get("training_evidence_sha256") != schedule.get("training_evidence_sha256")
            or report.get("spec", {}).get("end_ms") != end_ms
        ):
            raise ValueError("scheduled_review_report_mismatch")
        policy, feedback = schedule.get("testnet_feedback"), report.get("testnet_feedback")
        if policy is None and feedback is None:
            return
        cadence = schedule.get("cadence_hours")
        if (
            not isinstance(policy, dict)
            or not isinstance(feedback, dict)
            or type(cadence) is not int
            or feedback.get("policy") != policy
            or feedback.get("session_id") != policy.get("session_id")
            or feedback.get("symbol") != report.get("symbol")
            or feedback.get("end_ms") != end_ms
            or feedback.get("start_ms") != end_ms - cadence * 3_600_000
            or feedback.get("source") != "signed_position_ledger"
            or not isinstance(feedback.get("windows"), list)
            or feedback.get("observations_sha256") != fingerprint(_canonical(feedback["windows"]))
        ):
            raise ValueError("scheduled_testnet_feedback_mismatch")

    def version(self, version: str) -> dict[str, object]:
        with self._sessions() as session:
            row = self._version_row(session, version)
            columns = session.execute(
                select(
                    ResearchModelEvidence.digest,
                    ResearchModelEvidence.kind,
                    ResearchModelEvidence.artifact_sha256,
                    ResearchModelEvidence.recorded_at_ms,
                )
                .where(ResearchModelEvidence.version_digest == version)
                .order_by(ResearchModelEvidence.recorded_at_ms, ResearchModelEvidence.digest)
            )
            return {
                "state": "research_only",
                "version_sha256": version,
                "recorded_at_ms": row.recorded_at_ms,
                "manifest": json.loads(row.manifest_json),
                "evidence": [
                    {"evidence_sha256": key, "kind": kind, "artifact_sha256": artifact, "recorded_at_ms": recorded}
                    for key, kind, artifact, recorded in columns
                ],
            }

    def evidence(self, checksum: str) -> dict[str, object]:
        with self._sessions() as session:
            digest(checksum)
            row = session.get(ResearchModelEvidence, checksum)
            if row is None:
                raise ValueError("model_evidence_unavailable")
            verify_model_evidence(row)
            return {
                "state": "research_only",
                "version_sha256": row.version_digest,
                "evidence_sha256": row.digest,
                "artifact_sha256": row.artifact_sha256,
                "kind": row.kind,
                "recorded_at_ms": row.recorded_at_ms,
                "hypothesis": row.hypothesis,
                "isolation": json.loads(row.isolation_json),
                "report_bytes_sha256": hashlib.sha256(row.report_text.encode("utf-8")).hexdigest(),
                "report_text": row.report_text,
            }

    def versions(self, symbol: str | None, limit: int) -> list[dict[str, object]]:
        if not 1 <= limit <= 100:
            raise ValueError("model_version_limit_invalid")
        query = (
            select(ResearchModelVersion)
            .order_by(ResearchModelVersion.recorded_at_ms.desc(), ResearchModelVersion.digest)
            .limit(limit)
        )
        if symbol is not None:
            query = query.where(ResearchModelVersion.symbol == symbol)
        with self._sessions() as session:
            return [
                {
                    "version_sha256": row.digest,
                    "symbol": row.symbol,
                    "recorded_at_ms": row.recorded_at_ms,
                    "manifest": json.loads(self._check_manifest(row)),
                }
                for row in session.scalars(query)
            ]

    @staticmethod
    def _check_manifest(row: ResearchModelVersion) -> str:
        if fingerprint(row.manifest_json) != row.digest or json.loads(row.manifest_json).get("symbol") != row.symbol:
            raise LedgerConflict("model_version_digest_conflict")
        return row.manifest_json

    def _version_row(self, session: Session, version: str) -> ResearchModelVersion:
        digest(version)
        row = session.get(ResearchModelVersion, version)
        if row is None:
            raise ValueError("model_version_unavailable")
        self._check_manifest(row)
        return row
