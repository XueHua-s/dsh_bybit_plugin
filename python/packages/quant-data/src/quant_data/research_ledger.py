"""Immutable report and Testnet deployment history. Decisions run under the owner lock."""

import json
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, sessionmaker

from .commands import LedgerConflict, fingerprint, identifier
from .models import StrategyEvaluation, TestnetStrategyApproval

RESEARCH_REVISION = "0010_strategy_approvals"


@dataclass(frozen=True, slots=True)
class ResearchScope:
    session_id: str
    account_ref: str
    profile_ref: str

    def digest(self) -> str:
        return fingerprint(
            json.dumps(
                [
                    "testnet",
                    identifier(self.session_id, "session_id"),
                    identifier(self.account_ref, "account_ref"),
                    identifier(self.profile_ref, "profile_ref"),
                ],
                separators=(",", ":"),
            )
        )


@dataclass(frozen=True, slots=True)
class StrategyApproval:
    symbol: str
    strategy_id: str
    revision: int
    evaluation_digest: str
    review_ref: str
    decided_at_ms: int
    restored_revision: int | None


class ResearchLedger:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def record_evaluation(self, report_json: str, now_ms: int) -> str:
        with self._sessions.begin() as session:
            return store_evaluation(session, report_json, now_ms)

    def evaluation(self, digest: str) -> str:
        with self._sessions() as session:
            row = session.get(StrategyEvaluation, digest)
            if row is None or fingerprint(row.report_json) != digest:
                raise ValueError("strategy_evaluation_unavailable")
            return row.report_json

    def approval(
        self, scope: ResearchScope, symbol: str, strategy_id: str, *, revision: int | None = None
    ) -> StrategyApproval | None:
        with self._sessions() as session:
            key = (scope.digest(), symbol, strategy_id)
            row = _latest(session, key) if revision is None else session.get(TestnetStrategyApproval, (*key, revision))
            return None if row is None else _record(row)

    def append_approval(
        self,
        scope: ResearchScope,
        symbol: str,
        strategy_id: str,
        evaluation_digest: str,
        review_ref: str,
        now_ms: int,
        *,
        expected_revision: int,
        restored_revision: int | None = None,
        reviewed_report_json: str | None = None,
    ) -> StrategyApproval:
        key = (scope.digest(), symbol, strategy_id)
        with self._sessions.begin() as session:
            latest = _latest(session, key)
            current = 0 if latest is None else latest.revision
            if current != expected_revision:
                raise LedgerConflict("strategy_approval_revision_changed")
            if reviewed_report_json is not None and (
                restored_revision is not None
                or fingerprint(reviewed_report_json) != evaluation_digest
                or store_evaluation(session, reviewed_report_json, now_ms) != evaluation_digest
            ):
                raise ValueError("strategy_approval_report_mismatch")
            if session.get(StrategyEvaluation, evaluation_digest) is None:
                raise ValueError("strategy_evaluation_unavailable")
            if restored_revision is not None:
                prior = session.get(TestnetStrategyApproval, (*key, restored_revision))
                if prior is None or restored_revision >= current or prior.evaluation_digest != evaluation_digest:
                    raise ValueError("strategy_rollback_target_invalid")
            row = TestnetStrategyApproval(
                scope_digest=key[0],
                symbol=symbol,
                strategy_id=strategy_id,
                revision=current + 1,
                evaluation_digest=evaluation_digest,
                review_ref=review_ref,
                decided_at_ms=now_ms,
                restored_revision=restored_revision,
            )
            session.add(row)
            return _record(row)


def store_evaluation(session: Session, report_json: str, now_ms: int) -> str:
    """Allow a producer to record evidence in the same transaction as its receipt."""
    digest = fingerprint(report_json)
    insert = postgres_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
    session.execute(
        insert(StrategyEvaluation)
        .values(digest=digest, report_json=report_json, recorded_at_ms=now_ms)
        .on_conflict_do_nothing(index_elements=[StrategyEvaluation.digest])
    )
    existing = session.get(StrategyEvaluation, digest)
    if existing is None or existing.report_json != report_json:
        raise LedgerConflict("strategy_evaluation_digest_conflict")
    return digest


def _latest(session: Session, key: tuple[str, str, str]) -> TestnetStrategyApproval | None:
    return session.scalar(
        select(TestnetStrategyApproval)
        .where(
            TestnetStrategyApproval.scope_digest == key[0],
            TestnetStrategyApproval.symbol == key[1],
            TestnetStrategyApproval.strategy_id == key[2],
        )
        .order_by(TestnetStrategyApproval.revision.desc())
        .limit(1)
    )


def _record(row: TestnetStrategyApproval) -> StrategyApproval:
    return StrategyApproval(
        row.symbol,
        row.strategy_id,
        row.revision,
        row.evaluation_digest,
        row.review_ref,
        row.decided_at_ms,
        row.restored_revision,
    )
