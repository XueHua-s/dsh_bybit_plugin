"""Append-only prospective paper journal with atomic evaluation publication."""

import json
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from .admission_contracts import AccountingModel, PaperFundingSettlement, timestamp
from .admission_models import PaperSession, RiskDecision
from .admission_store import owned, snapshot_row
from .commands import LedgerConflict, decimal_text, fingerprint, identifier
from .model_evidence_store import ModelEvidenceDocument, store_model_evidence, verify_model_evidence
from .models import (
    ExecutionCommand,
    ResearchModelEvidence,
    ResearchModelVersion,
    ResearchPaperEvent,
    StrategyEvaluation,
)
from .postgres_owner import PostgresOwner
from .research_artifacts import ArtifactRecord, read_research_artifact
from .research_ledger import store_evaluation
from .write_transaction import serialized_write

PAPER_TRIAL_REVISION = "0011_paper_trial_evidence"
MODEL_PAPER_REVISION = "0014_paper_journal_guards"
_RECORDING = ("started", "sample", "funding")


def _candidate_sources(session: Session, validation: str) -> tuple[ArtifactRecord, ArtifactRecord]:
    comparison = read_research_artifact(session, "strategy_candidate_validation", validation)
    if comparison is None:
        raise ValueError("candidate_paper_validation_unavailable")
    key = json.loads(comparison.document_json)["summary"]["candidate_report_sha256"]
    if not isinstance(key, str):
        raise TypeError("candidate_paper_source_invalid")
    candidate = read_research_artifact(session, "strategy_candidate", key)
    if candidate is None or candidate.created_at_ms > comparison.created_at_ms:
        raise ValueError("candidate_paper_source_invalid")
    return candidate, comparison


class PaperTrialStore:
    def __init__(
        self, sessions: sessionmaker[Session], session_id: str, *, ownership: PostgresOwner | None = None
    ) -> None:
        self._sessions = sessions
        self._id = identifier(session_id, "research_session")
        self._ownership = ownership

    @contextmanager
    def _write(self) -> Iterator[Session]:
        scope = nullcontext(self._sessions) if self._ownership is None else self._ownership.bound_sessions()
        with scope as sessions, serialized_write(sessions) as session:
            yield session

    def begin(self, digest: str, now_ns: int, fields: dict[str, object]) -> None:
        with self._write() as session:
            self._require_fresh_session(session)
            if session.get(StrategyEvaluation, digest) is None:
                raise ValueError("strategy_evaluation_unavailable")
            session.add(self._row(0, "started", now_ns, fields | {"source_evaluation_sha256": digest}))

    def begin_model(self, version: str, training_evidence: str, now_ns: int, fields: dict[str, object]) -> None:
        with self._write() as session:
            self._require_fresh_session(session)
            row = session.get(ResearchModelVersion, version)
            source = session.get(ResearchModelEvidence, training_evidence)
            if (
                row is None
                or row.symbol != fields.get("symbol")
                or source is None
                or source.version_digest != version
                or source.kind != "purged_model"
            ):
                raise ValueError("model_paper_training_evidence_mismatch")
            verify_model_evidence(source)
            session.add(
                self._row(
                    0,
                    "started",
                    now_ns,
                    fields | {"source_model_version_sha256": version, "training_evidence_sha256": training_evidence},
                )
            )

    def candidate_sources(self, validation: str) -> tuple[ArtifactRecord, ArtifactRecord]:
        """Read the verified candidate and its comparison by the comparison digest."""
        with self._sessions() as session:
            return _candidate_sources(session, validation)

    def candidate_fills(self, reported: dict[str, Decimal]) -> bool:
        """Check the journal's positive fills against approved native commands in this session."""
        if not reported:
            return False
        with self._sessions() as session:
            rows = session.execute(
                select(ExecutionCommand.id, ExecutionCommand.cumulative_filled)
                .join(RiskDecision, RiskDecision.command_id == ExecutionCommand.id)
                .where(
                    ExecutionCommand.id.in_(reported),
                    ExecutionCommand.environment == "internal_paper",
                    ExecutionCommand.account_ref == self._id,
                    ExecutionCommand.state.in_(("filled", "cancelled")),
                    RiskDecision.session_id == self._id,
                    RiskDecision.allowed == 1,
                )
            )
            return {key: Decimal(amount) for key, amount in rows} == reported

    def begin_candidate(self, candidate: str, validation: str, now_ns: int, fields: dict[str, object]) -> None:
        with self._write() as session:
            self._require_fresh_session(session)
            source, _ = _candidate_sources(session, validation)
            if source.digest != candidate:
                raise ValueError("candidate_paper_source_invalid")
            session.add(
                self._row(
                    0,
                    "started",
                    now_ns,
                    fields | {"source_candidate_sha256": candidate, "candidate_validation_sha256": validation},
                )
            )

    def _require_fresh_session(self, session: Session) -> None:
        if self._last(session) is not None or session.get(PaperSession, self._id) is not None:
            raise LedgerConflict("research_session_requires_new_identity")

    def sample(self, now_ns: int, fields: dict[str, object]) -> None:
        with self._write() as session:
            last = self._running(session)
            session.add(self._row(last.sequence + 1, "sample", now_ns, fields))

    def settle_funding(
        self, owner_id: str, generation: int, now_ns: int, settlement: PaperFundingSettlement, native_cash: Decimal
    ) -> None:
        timestamp(now_ns)
        with self._write() as session:
            last = self._running(session)
            paper = owned(session, self._id, owner_id, generation)
            durable = snapshot_row(session, paper)
            start = session.get(ResearchPaperEvent, (self._id, 0))
            prior = session.scalar(
                select(ResearchPaperEvent)
                .where(ResearchPaperEvent.session_id == self._id, ResearchPaperEvent.event == "funding")
                .order_by(ResearchPaperEvent.sequence.desc())
                .limit(1)
            )
            if (
                start is None
                or json.loads(start.payload_json)["symbol"] != settlement.symbol
                or settlement.settled_at_ms * 1_000_000 > now_ns
                or (prior is not None and settlement.settled_at_ms <= json.loads(prior.payload_json)["settled_at_ms"])
                or paper.protected
                or durable.reservations
                or durable.accounting_model != AccountingModel.LINEAR_PERPETUAL
            ):
                raise ValueError("research_funding_scope_unsettled")
            quantity = next((p.quantity for p in durable.positions if p.symbol == settlement.symbol), Decimal(0))
            adjustment = settlement.cash_delta(quantity)
            if durable.balance + adjustment != native_cash:
                raise ValueError("research_funding_cash_mismatch")
            paper.balance = decimal_text(native_cash)
            paper.generation += 1
            session.add(
                self._row(
                    last.sequence + 1,
                    "funding",
                    now_ns,
                    {
                        "symbol": settlement.symbol,
                        "settled_at_ms": settlement.settled_at_ms,
                        "mark_source": "bybit_testnet_mark_1m_close",
                        "mark": str(settlement.mark_price),
                        "rate": str(settlement.rate),
                        "position_quantity": str(quantity),
                        "cash_delta": str(adjustment),
                        "balance_before": str(durable.balance),
                        "balance_after": paper.balance,
                    },
                )
            )

    def protect(self, now_ns: int, reason: str, *, market_issue: str | None = None) -> None:
        # A trial identity cannot be rearmed, so a retired owner may append only a terminal protection.
        with serialized_write(self._sessions) as session:
            last = self._running(session)
            payload: dict[str, object] = {"reason": reason}
            if market_issue is not None:
                payload["market_issue"] = market_issue
            session.add(self._row(last.sequence + 1, "protected", now_ns, payload))

    def evidence_digest(self) -> str:
        with self._sessions() as session:
            self._running(session)
            return self._evidence_digest(session)

    def complete(self, now_ns: int, evidence: str, report_json: str) -> None:
        with self._write() as session:
            last, source, count = self._ready_to_complete(session, evidence)
            report = json.loads(report_json)
            paper = report.pop("paper")
            if (
                paper.get("artifact_sha256") != evidence
                or paper.get("samples") != count
                or fingerprint(_canonical(report | {"paper": None})) != source.get("source_evaluation_sha256")
            ):
                raise ValueError("research_paper_evaluation_mismatch")
            digest = store_evaluation(session, report_json, now_ns // 1_000_000)
            session.add(
                self._row(
                    last.sequence + 1,
                    "complete",
                    now_ns,
                    {
                        "evaluation_sha256": digest,
                        "paper_evidence_sha256": evidence,
                    },
                )
            )

    def complete_model(self, now_ns: int, evidence: str, measured: dict[str, object]) -> None:
        with self._write() as session:
            last, source, count = self._ready_to_complete(session, evidence)
            version = source.get("source_model_version_sha256")
            training = source.get("training_evidence_sha256")
            if not isinstance(version, str) or not isinstance(training, str) or source.get("observations") != count:
                raise ValueError("model_paper_evidence_mismatch")
            report = measured | {
                "format_version": 1,
                "purpose": "research_model_prospective_paper",
                "environment": "internal_paper",
                "session_id": self._id,
                "version_sha256": version,
                "training_evidence_sha256": training,
                "symbol": source["symbol"],
                "observations": count,
                "paper_evidence_sha256": evidence,
            }
            artifact = fingerprint(_canonical(report))
            text = _canonical(report | {"artifact_sha256": artifact})
            checksum = store_model_evidence(
                session, version, ModelEvidenceDocument("model_paper", artifact, text, {}), now_ns // 1_000_000
            )
            session.add(
                self._row(
                    last.sequence + 1,
                    "complete",
                    now_ns,
                    {"model_evidence_sha256": checksum, "paper_evidence_sha256": evidence},
                )
            )

    def complete_candidate(self, now_ns: int, evidence: str, measured: dict[str, object]) -> None:
        with self._write() as session:
            last, source, count = self._ready_to_complete(session, evidence)
            candidate, validation = source.get("source_candidate_sha256"), source.get("candidate_validation_sha256")
            if not isinstance(candidate, str) or not isinstance(validation, str) or source.get("observations") != count:
                raise ValueError("candidate_paper_evidence_mismatch")
            report = measured | {
                "format_version": 1,
                "purpose": "research_strategy_candidate_prospective_paper",
                "environment": "internal_paper",
                "session_id": self._id,
                "source_candidate_sha256": candidate,
                "candidate_validation_sha256": validation,
                "symbol": source["symbol"],
                "observations": count,
                "paper_evidence_sha256": evidence,
                "research_only": True,
                "deployment_eligible": False,
            }
            session.add(
                self._row(
                    last.sequence + 1,
                    "complete",
                    now_ns,
                    report | {"candidate_paper_sha256": fingerprint(_canonical(report))},
                )
            )

    def _ready_to_complete(self, session: Session, evidence: str) -> tuple[ResearchPaperEvent, dict[str, object], int]:
        last = self._running(session)
        owner = session.get(PaperSession, self._id)
        count = self._sample_count(session)
        start = session.get(ResearchPaperEvent, (self._id, 0))
        if (
            count < 2
            or start is None
            or owner is None
            or not owner.protected
            or owner.protection_reason != "session_stopped_requires_new_session"
            or self._evidence_digest(session) != evidence
        ):
            raise ValueError("research_paper_evidence_unsettled")
        source: dict[str, object] = json.loads(start.payload_json)
        return last, source, count

    def status(self) -> dict[str, object]:
        with self._sessions() as session:
            start = session.get(ResearchPaperEvent, (self._id, 0))
            last = self._last(session)
            if start is None or last is None:
                raise ValueError("research_paper_trial_unavailable")
            state = "recording" if last.event in _RECORDING else last.event
            summary = json.loads(last.payload_json) if state != "recording" else {}
            source = json.loads(start.payload_json)
            return {
                "session_id": self._id,
                "state": state,
                "started_at_ns": start.occurred_at_ns,
                **{
                    key: source[key]
                    for key in (
                        "source_evaluation_sha256",
                        "source_model_version_sha256",
                        "training_evidence_sha256",
                        "source_candidate_sha256",
                        "candidate_validation_sha256",
                    )
                    if key in source
                },
                "observations": self._sample_count(session),
                **summary,
            }

    def evidence(self) -> dict[str, object]:
        with self._sessions() as session:
            last = self._last(session)
            rows = self._observations(session)
            if not rows:
                raise ValueError("research_paper_trial_unavailable")
            checksum = fingerprint(_canonical([self._id, rows]))
            if last is not None and last.event == "complete":
                terminal = json.loads(last.payload_json)
                sealed = terminal.pop("candidate_paper_sha256", None)
                if terminal.get("paper_evidence_sha256") != checksum or (
                    "candidate_validation_sha256" in terminal and sealed != fingerprint(_canonical(terminal))
                ):
                    raise LedgerConflict("research_paper_evidence_digest_conflict")
            return {
                "session_id": self._id,
                "events": rows,
                "paper_evidence_sha256": checksum,
            }

    def _last(self, session: Session) -> ResearchPaperEvent | None:
        return session.scalar(
            select(ResearchPaperEvent)
            .where(ResearchPaperEvent.session_id == self._id)
            .order_by(ResearchPaperEvent.sequence.desc())
            .limit(1)
        )

    def _running(self, session: Session) -> ResearchPaperEvent:
        last = self._last(session)
        if last is None or last.event not in _RECORDING:
            raise ValueError("research_paper_trial_not_recording")
        return last

    def _sample_count(self, session: Session) -> int:
        return (
            session.scalar(
                select(func.count())
                .select_from(ResearchPaperEvent)
                .where(ResearchPaperEvent.session_id == self._id, ResearchPaperEvent.event == "sample")
            )
            or 0
        )

    def _evidence_digest(self, session: Session) -> str:
        return fingerprint(_canonical([self._id, self._observations(session)]))

    def _observations(self, session: Session) -> list[tuple[str, int, str]]:
        rows = session.scalars(
            select(ResearchPaperEvent)
            .where(ResearchPaperEvent.session_id == self._id)
            .where(ResearchPaperEvent.event.in_(_RECORDING))
            .order_by(ResearchPaperEvent.sequence)
        ).all()
        return [(row.event, row.occurred_at_ns, row.payload_json) for row in rows]

    def _row(
        self,
        sequence: int,
        event: Literal["started", "sample", "funding", "protected", "complete"],
        now_ns: int,
        fields: dict[str, object],
    ) -> ResearchPaperEvent:
        return ResearchPaperEvent(
            session_id=self._id, sequence=sequence, event=event, occurred_at_ns=now_ns, payload_json=_canonical(fields)
        )


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
