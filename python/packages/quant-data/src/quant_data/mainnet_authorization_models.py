"""Mainnet authorization audit rows and reconciliation provenance."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class MainnetAuthorizationEvent(Base):
    __tablename__ = "mainnet_authorization_events"
    __table_args__ = (
        UniqueConstraint("session_id", "kind", "request_digest", name="uq_mainnet_authorization_request"),
        UniqueConstraint("approval_digest", name="uq_mainnet_operator_approval"),
        CheckConstraint(
            """
            (kind = 'prepare' AND request_digest IS NOT NULL AND approval_digest IS NULL AND preview_json IS NOT NULL)
            OR (kind = 'grant' AND request_digest IS NOT NULL AND approval_digest IS NOT NULL AND preview_json IS NULL)
            OR (kind = 'revoke' AND request_digest IS NOT NULL AND approval_digest IS NULL AND preview_json IS NULL)
            OR (kind = 'invalidate' AND request_digest IS NULL AND approval_digest IS NULL AND preview_json IS NULL)
            """,
            name="ck_mainnet_authorization_event",
        ),
        Index("ix_mainnet_authorization_session_sequence", "session_id", "sequence"),
    )

    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), ForeignKey("account_sessions.id"), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    request_digest: Mapped[str | None] = mapped_column(String(64))
    approval_digest: Mapped[str | None] = mapped_column(String(64))
    preview_json: Mapped[str | None] = mapped_column(Text)
    reconciliation_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    occurred_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)


class MainnetReconciliationFacts(Base):
    """Stable approval facts for an independently committed reconciliation revision."""

    __tablename__ = "mainnet_reconciliation_facts"
    __table_args__ = (
        ForeignKeyConstraint(
            ("session_id", "revision"),
            ("reconciliation_snapshots.session_id", "reconciliation_snapshots.revision"),
        ),
    )

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    digest: Mapped[str | None] = mapped_column(String(64))


class MainnetDispatchBinding(Base):
    """The original authority for one immutable Mainnet command."""

    __tablename__ = "mainnet_dispatch_bindings"

    command_id: Mapped[str] = mapped_column(String(36), ForeignKey("execution_commands.id"), primary_key=True)
    grant_sequence: Mapped[int] = mapped_column(
        Integer, ForeignKey("mainnet_authorization_events.sequence"), nullable=False
    )


class MainnetEmergencyApproval(Base):
    """Attach limited cancellation authority to a durable entry revocation."""

    __tablename__ = "mainnet_emergency_approvals"

    revocation_sequence: Mapped[int] = mapped_column(
        Integer, ForeignKey("mainnet_authorization_events.sequence"), primary_key=True
    )
    approval_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)


class MainnetExitDraft(Base):
    __tablename__ = "mainnet_exit_drafts"
    __table_args__ = (UniqueConstraint("session_id", "request_id", name="uq_mainnet_exit_request"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), ForeignKey("account_sessions.id"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    control_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    native_cursor: Mapped[int] = mapped_column(Integer, nullable=False)
    position_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    command_json: Mapped[str] = mapped_column(Text, nullable=False)
    prepared_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)


class MainnetExitApproval(Base):
    __tablename__ = "mainnet_exit_approvals"

    revocation_sequence: Mapped[int] = mapped_column(
        Integer, ForeignKey("mainnet_authorization_events.sequence"), primary_key=True
    )
    draft_id: Mapped[int] = mapped_column(Integer, ForeignKey("mainnet_exit_drafts.id"), unique=True, nullable=False)
    approval_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)


class MainnetExitDispatch(Base):
    __tablename__ = "mainnet_exit_dispatches"

    command_id: Mapped[str] = mapped_column(String(36), ForeignKey("execution_commands.id"), primary_key=True)
    approval_sequence: Mapped[int] = mapped_column(
        Integer, ForeignKey("mainnet_exit_approvals.revocation_sequence"), unique=True, nullable=False
    )
