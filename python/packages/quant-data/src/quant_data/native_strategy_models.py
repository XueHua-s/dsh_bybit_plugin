"""Durable native proposal and reversal tables shared by Mainnet and Testnet."""

from sqlalchemy import BigInteger, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, deferred, mapped_column

from .orm_base import Base


class NativeStrategyRequest(Base):
    """Durable native strategy request and its execution correlation.

    The original columns are retained for the Testnet protocol.  Mainnet adds
    nullable proposal metadata through an additive migration so upgrading an
    existing installation never rewrites credentials, strategy settings or
    trading history.
    """

    __tablename__ = "native_strategy_requests"
    __table_args__ = (
        Index("ix_strategy_requests_grant", "session_id", "grant_id"),
        Index("ix_strategy_requests_queue", "session_id", "generation", "outcome"),
        Index(
            "uq_strategy_requests_mainnet_active_generation",
            "session_id",
            "generation",
            unique=True,
            sqlite_where=text("strategy_id IS NOT NULL AND outcome IN ('queued', 'evaluating')"),
            postgresql_where=text("strategy_id IS NOT NULL AND outcome IN ('queued', 'evaluating')"),
        ),
        Index("ix_strategy_requests_mainnet_cycle", "session_id", "cycle_id"),
        Index(
            "ix_strategy_requests_mainnet_received",
            "session_id",
            "received_at_ns",
            "request_id",
            sqlite_where=text("received_at_ns IS NOT NULL"),
            postgresql_where=text("received_at_ns IS NOT NULL"),
        ),
    )

    session_id: Mapped[str] = mapped_column(String(128), ForeignKey("account_sessions.id"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    native_request_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    grant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    grant_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    symbols_json: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(128))
    plan_json: Mapped[str | None] = mapped_column(Text)
    # These columns were added in 0032. Deferred loading keeps the Testnet
    # owner compatible with a database paused at 0029 while an upgrade is
    # being rehearsed. Mainnet requests run only after 0032 and load them on
    # demand through the same mapped attributes.
    strategy_id: Mapped[str | None] = deferred(mapped_column(String(96)))
    strategy_version: Mapped[str | None] = deferred(mapped_column(String(64)))
    evidence_digest: Mapped[str | None] = deferred(mapped_column(String(64)))
    target_exposure: Mapped[str | None] = deferred(mapped_column(String(64)))
    cycle_id: Mapped[str | None] = deferred(mapped_column(String(128)))
    # Mainnet audit revisions added in 0033 remain nullable for legacy/Testnet rows.
    proposal_revision: Mapped[int | None] = deferred(mapped_column(Integer))
    dispatch_revision: Mapped[int | None] = deferred(mapped_column(Integer))
    received_at_ns: Mapped[int | None] = deferred(mapped_column(BigInteger))


class NativeStrategyReversal(Base):
    """Append-once identity and refreshed evidence of a reversal's second leg."""

    __tablename__ = "native_strategy_reversals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "request_id"], ["native_strategy_requests.session_id", "native_strategy_requests.request_id"]
        ),
    )

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    target_exposure: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_request_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    entry_plan_json: Mapped[str | None] = mapped_column(Text)


class MainnetStrategyAbandonment(Base):
    """An unused Mainnet request ID closed permanently during Host recovery."""

    __tablename__ = "mainnet_strategy_abandonments"

    session_id: Mapped[str] = mapped_column(String(128), ForeignKey("account_sessions.id"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    abandoned_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
