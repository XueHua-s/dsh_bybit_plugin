"""Durable, session-scoped strategy selections within an operator grant."""

from dataclasses import dataclass

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from .commands import LedgerConflict
from .models import Base, NativeStrategyRequest
from .native_entry_control import read_entry_control
from .native_strategy_store import ACTIVE_STRATEGY_PHASES, StrategyQueueUnavailable, lock_testnet_generation

STRATEGY_ACTIVATION_REVISION = "0029_strategy_activation"
ACTIVATION_TABLE = "native_strategy_activations"


@dataclass(frozen=True, slots=True)
class StrategyFocus:
    strategy_id: str
    version: str
    evaluation_digest: str


@dataclass(frozen=True, slots=True)
class StrategyActivation:
    request_id: str
    generation: int
    entry_revision: int
    grant_digest: str
    symbol: str
    focus: StrategyFocus | None
    recorded_at_ns: int
    expires_at_ns: int


class NativeStrategyActivation(Base):
    __tablename__ = ACTIVATION_TABLE
    __table_args__ = (
        UniqueConstraint("session_id", "request_id", name="uq_native_strategy_activation_request"),
        Index(
            "ix_native_strategy_activation_scope",
            "session_id",
            "generation",
            "grant_digest",
            "entry_revision",
            "symbol",
        ),
        CheckConstraint(
            "(strategy_id IS NULL AND version IS NULL AND evaluation_digest IS NULL) OR "
            "(strategy_id IS NOT NULL AND version IS NOT NULL AND evaluation_digest IS NOT NULL)",
            name="ck_strategy_activation_focus",
        ),
        CheckConstraint(
            "entry_revision >= 0 AND generation > 0 AND recorded_at_ns > 0 AND expires_at_ns > recorded_at_ns",
            name="ck_strategy_activation_scope",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("account_sessions.id"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    grant_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    strategy_id: Mapped[str | None] = mapped_column(String(64))
    version: Mapped[str | None] = mapped_column(String(64))
    evaluation_digest: Mapped[str | None] = mapped_column(String(64))
    recorded_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    expires_at_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)


def _read(row: NativeStrategyActivation) -> StrategyActivation:
    focus = None
    if row.strategy_id is not None and row.version is not None and row.evaluation_digest is not None:
        focus = StrategyFocus(row.strategy_id, row.version, row.evaluation_digest)
    return StrategyActivation(
        row.request_id,
        row.generation,
        row.entry_revision,
        row.grant_digest,
        row.symbol,
        focus,
        row.recorded_at_ns,
        row.expires_at_ns,
    )


class StrategyActivationStore:
    """Serialize activation writes with the durable account and entry fences."""

    def __init__(self, sessions: sessionmaker[Session], session_id: str) -> None:
        self._sessions = sessions
        self._session_id = session_id

    def get(self, request_id: str) -> StrategyActivation | None:
        entry = NativeStrategyActivation
        with self._sessions() as session:
            row = session.scalar(
                select(entry).where(entry.session_id == self._session_id, entry.request_id == request_id)
            )
            return None if row is None else _read(row)

    def record(self, event: StrategyActivation) -> StrategyActivation:
        entry = NativeStrategyActivation
        with self._sessions.begin() as session:
            if not lock_testnet_generation(session, self._session_id, event.generation):
                raise StrategyQueueUnavailable("strategy_activation_stale")
            row = session.scalar(
                select(entry).where(entry.session_id == self._session_id, entry.request_id == event.request_id)
            )
            if row is not None:
                previous = _read(row)
                if (
                    previous.symbol,
                    previous.focus,
                    previous.generation,
                    previous.entry_revision,
                    previous.grant_digest,
                ) != (
                    event.symbol,
                    event.focus,
                    event.generation,
                    event.entry_revision,
                    event.grant_digest,
                ):
                    raise LedgerConflict("strategy_activation_conflict")
                return previous
            state = read_entry_control(session, self._session_id)
            if state.frozen or state.revision != event.entry_revision:
                raise StrategyQueueUnavailable("strategy_activation_stale")
            request = NativeStrategyRequest
            pending = session.scalar(
                select(request.request_id)
                .where(
                    request.session_id == self._session_id,
                    request.generation == event.generation,
                    request.outcome.in_(ACTIVE_STRATEGY_PHASES),
                )
                .limit(1)
            )
            if pending is not None:
                raise StrategyQueueUnavailable("strategy_activation_queue_busy")
            focus = event.focus
            session.add(
                entry(
                    session_id=self._session_id,
                    request_id=event.request_id,
                    generation=event.generation,
                    entry_revision=event.entry_revision,
                    grant_digest=event.grant_digest,
                    symbol=event.symbol,
                    strategy_id=None if focus is None else focus.strategy_id,
                    version=None if focus is None else focus.version,
                    evaluation_digest=None if focus is None else focus.evaluation_digest,
                    recorded_at_ns=event.recorded_at_ns,
                    expires_at_ns=event.expires_at_ns,
                )
            )
        return event

    def current(
        self, generation: int, entry_revision: int, grant_digest: str, now_ns: int
    ) -> dict[str, StrategyActivation]:
        entry = NativeStrategyActivation
        latest = (
            select(func.max(entry.id))
            .where(
                entry.session_id == self._session_id,
                entry.generation == generation,
                entry.entry_revision == entry_revision,
                entry.grant_digest == grant_digest,
                entry.expires_at_ns > now_ns,
            )
            .group_by(entry.symbol)
        )
        with self._sessions() as session:
            return {row.symbol: _read(row) for row in session.scalars(select(entry).where(entry.id.in_(latest)))}
