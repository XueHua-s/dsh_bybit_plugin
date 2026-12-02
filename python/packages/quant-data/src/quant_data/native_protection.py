"""Internal protection observations, separate from operator emergency commands."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from .commands import EmergencyState, LedgerConflict, fingerprint, identifier
from .models import AccountSession, Base, ExecutionCommand, NativeAdmissionDecision
from .models import EmergencyState as EmergencyStateRow

NATIVE_PROTECTION_REVISION = "0031_native_protection_history"
type ProtectionSource = Literal["runtime", "reconciliation", "generation"]
_SOURCES = ("runtime", "reconciliation", "generation")


class NativeProtectionEvent(Base):
    """Immutable observations; these rows confer no operator or trading authority."""

    __tablename__ = "native_protection_events"
    __table_args__ = (
        UniqueConstraint("session_id", "event_id", name="uq_native_protection_event"),
        CheckConstraint("source in ('runtime','reconciliation','generation')", name="ck_native_protection_source"),
        CheckConstraint("generation >= 0 AND reconciliation_revision >= 0", name="ck_native_protection_context"),
        CheckConstraint("observed_at_ns >= 0 AND occurred_at_ns > 0", name="ck_native_protection_time"),
        CheckConstraint("previous_protected in (0,1)", name="ck_native_protection_previous"),
        Index("ix_native_protection_session", "session_id", "id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), ForeignKey("account_sessions.id"), nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    reconciliation_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[ProtectionSource] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(String(128), nullable=False)
    command_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("execution_commands.id"))
    observed_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    occurred_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    previous_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_state: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_protected: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_reason: Mapped[str | None] = mapped_column(String(128))
    previous_emergency_state: Mapped[str | None] = mapped_column(String(32))
    previous_emergency_generation: Mapped[int | None] = mapped_column(Integer)
    previous_emergency_reason: Mapped[str | None] = mapped_column(String(128))
    previous_command_id: Mapped[str | None] = mapped_column(String(36))
    previous_updated_at_ns: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


@dataclass(frozen=True, slots=True)
class ProtectionState:
    generation: int
    revision: int
    state: str
    protected: bool
    reason: str | None
    emergency_state: str | None
    updated_at_ns: int | None
    emergency_generation: int | None
    emergency_reason: str | None
    command_id: str | None


@dataclass(frozen=True, slots=True)
class ProtectionRecord:
    sequence: int
    event_id: str
    session_id: str
    generation: int
    reconciliation_revision: int
    source: ProtectionSource
    reason: str
    command_id: str | None
    observed_at_ns: int
    occurred_at_ns: int
    previous: ProtectionState


def protection_state(session: Session, account: AccountSession) -> ProtectionState:
    current = session.get(EmergencyStateRow, account.id)
    return ProtectionState(
        account.generation,
        account.reconciliation_revision,
        account.status,
        bool(account.protected),
        account.protection_reason,
        None if current is None else current.state,
        None if current is None else current.updated_at_ns,
        None if current is None else current.generation,
        None if current is None else current.reason,
        None if current is None else current.command_id,
    )


def record_protection(
    session: Session,
    account: AccountSession,
    reason: str,
    observed_at_ns: int,
    *,
    source: ProtectionSource = "runtime",
    previous: ProtectionState | None = None,
    event_id: str | None = None,
    command_id: str | None = None,
) -> ProtectionRecord:
    """Caller holds the account write fence; observation and state commit together.

    A fresh call records a fresh observation. Explicit event IDs identify retries
    in the same context, never a request to overwrite a later current cause.
    """
    identifier(reason, "protection reason")
    if source not in _SOURCES or type(observed_at_ns) is not int or not 0 <= observed_at_ns < 2**63:
        raise ValueError("invalid native protection observation")
    identity = "native:protection:" + (
        uuid4().hex if event_id is None else fingerprint(identifier(event_id, "event_id"))
    )
    prior = session.scalar(
        select(NativeProtectionEvent).where(
            NativeProtectionEvent.session_id == account.id,
            NativeProtectionEvent.event_id == identity,
        )
    )
    if prior is not None:
        if (prior.generation, prior.reconciliation_revision, prior.source, prior.reason, prior.command_id) != (
            account.generation,
            account.reconciliation_revision,
            source,
            reason,
            command_id,
        ):
            raise LedgerConflict("native protection event identity reused with different context")
        return protection_record(prior)
    if (
        command_id is not None
        and session.scalar(
            select(ExecutionCommand.id)
            .join(
                NativeAdmissionDecision,
                NativeAdmissionDecision.command_id == ExecutionCommand.id,
            )
            .where(
                ExecutionCommand.id == identifier(command_id, "command_id"),
                ExecutionCommand.account_ref == account.account_ref,
                ExecutionCommand.environment == account.environment,
                NativeAdmissionDecision.session_id == account.id,
                NativeAdmissionDecision.account_generation == account.generation,
            )
        )
        is None
    ):
        raise LedgerConflict("native protection command outside account session")
    before = protection_state(session, account) if previous is None else previous
    # Preserve the actual observed clock, while keeping the state-change clock
    # strictly ordered even when prior admitted evidence was slightly future-dated.
    last = session.scalar(
        select(NativeProtectionEvent.occurred_at_ns)
        .where(
            NativeProtectionEvent.session_id == account.id,
        )
        .order_by(NativeProtectionEvent.id.desc())
        .limit(1)
    )
    occurred_at_ns = max(observed_at_ns, (before.updated_at_ns or 0) + 1, (last or 0) + 1)
    if occurred_at_ns >= 2**63:
        raise LedgerConflict("native protection clock exhausted")
    event = NativeProtectionEvent(
        session_id=account.id,
        event_id=identity,
        generation=account.generation,
        reconciliation_revision=account.reconciliation_revision,
        source=source,
        reason=reason,
        command_id=command_id,
        observed_at_ns=observed_at_ns,
        occurred_at_ns=occurred_at_ns,
        previous_generation=before.generation,
        previous_revision=before.revision,
        previous_state=before.state,
        previous_protected=int(before.protected),
        previous_reason=before.reason,
        previous_emergency_state=before.emergency_state,
        previous_emergency_generation=before.emergency_generation,
        previous_emergency_reason=before.emergency_reason,
        previous_command_id=before.command_id,
        previous_updated_at_ns=before.updated_at_ns,
    )
    session.add(event)
    account.protected, account.status, account.protection_reason = 1, EmergencyState.PROTECTED.value, reason
    session.merge(
        EmergencyStateRow(
            session_id=account.id,
            state=account.status,
            generation=account.generation,
            reason=reason,
            command_id=command_id,
            updated_at_ns=occurred_at_ns,
        )
    )
    session.flush()
    return protection_record(event)


def protection_record(row: NativeProtectionEvent) -> ProtectionRecord:
    return ProtectionRecord(
        row.id,
        row.event_id,
        row.session_id,
        row.generation,
        row.reconciliation_revision,
        row.source,
        row.reason,
        row.command_id,
        row.observed_at_ns,
        row.occurred_at_ns,
        ProtectionState(
            row.previous_generation,
            row.previous_revision,
            row.previous_state,
            bool(row.previous_protected),
            row.previous_reason,
            row.previous_emergency_state,
            row.previous_updated_at_ns,
            row.previous_emergency_generation,
            row.previous_emergency_reason,
            row.previous_command_id,
        ),
    )


def read_protection_history(
    session: Session,
    account: AccountSession,
    *,
    after: int = 0,
    limit: int = 100,
) -> tuple[ProtectionRecord, ...]:
    """Read an account-scoped page in commit sequence, including older generations."""
    if type(after) is not int or after < 0 or type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("invalid native protection history cursor")
    return tuple(
        protection_record(row)
        for row in session.scalars(
            select(NativeProtectionEvent)
            .where(
                NativeProtectionEvent.session_id == account.id,
                NativeProtectionEvent.id > after,
            )
            .order_by(NativeProtectionEvent.id)
            .limit(limit)
        )
    )
