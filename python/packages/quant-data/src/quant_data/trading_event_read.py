"""Bounded private event projections from committed owner journals."""

from dataclasses import dataclass
from datetime import UTC
from typing import Literal

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, sessionmaker

from .admission_models import RiskDecision
from .models import AccountSession, CommandEvent, ExecutionCommand, NativeExecutionEvent
from .order_report import TERMINAL_ORDER_STATES, WORKING_ORDER_STATES
from .reconciliation_contracts import ReconciliationEnvironment

TRADING_EVENT_PAGE_SIZE = 64
_NATIVE_STATES = TERMINAL_ORDER_STATES | WORKING_ORDER_STATES | {"TRADE"}


class TradingCursorExpired(ValueError):
    """The sequence no longer resolves inside the owner journal."""


@dataclass(frozen=True, slots=True)
class TradingJournalEvent:
    sequence: int
    kind: Literal["command", "order", "execution"]
    state: str
    occurred_at_ms: int
    command_id: str | None
    client_order_id: str | None
    venue_order_id: str | None
    cumulative_filled: str | None


@dataclass(frozen=True, slots=True)
class TradingJournalPage:
    next_sequence: int
    events: tuple[TradingJournalEvent, ...] = ()
    has_more: bool = False


def _read_from(session: Session, scope: Select[int], after: int | None) -> int:
    if after is None:
        return session.scalar(select(func.max(scope.subquery().c.id))) or 0
    if after and session.scalar(select(scope.where(scope.selected_columns.id == after).exists())) is not True:
        raise TradingCursorExpired("trading_cursor_expired")
    return after


def _page(after: int, records: list[TradingJournalEvent]) -> TradingJournalPage:
    events = tuple(records[:TRADING_EVENT_PAGE_SIZE])
    return TradingJournalPage(events[-1].sequence if events else after, events, len(records) > len(events))


def paper_event_page(session: Session, session_id: str, after: int | None) -> TradingJournalPage:
    """The caller holds the paper session owner check in this database session."""
    scope = (
        select(CommandEvent.id)
        .join(ExecutionCommand, ExecutionCommand.id == CommandEvent.command_id)
        .join(RiskDecision, RiskDecision.command_id == ExecutionCommand.id)
        .where(RiskDecision.session_id == session_id, ExecutionCommand.environment == "internal_paper")
    )
    cursor = _read_from(session, scope, after)
    if after is None:
        return TradingJournalPage(cursor)
    rows = session.execute(
        scope.add_columns(
            CommandEvent.state,
            CommandEvent.created_at,
            CommandEvent.command_id,
            ExecutionCommand.native_client_order_id,
            CommandEvent.cumulative_filled,
        )
        .where(CommandEvent.id > cursor)
        .order_by(CommandEvent.id)
        .limit(TRADING_EVENT_PAGE_SIZE + 1)
    )
    return _page(
        cursor,
        [
            TradingJournalEvent(
                sequence,
                "command",
                state,
                int(timestamp.replace(tzinfo=timestamp.tzinfo or UTC).timestamp() * 1000),
                command,
                client,
                None,
                filled,
            )
            for sequence, state, timestamp, command, client, filled in rows
        ],
    )


def native_event_page(
    sessions: sessionmaker[Session], environment: ReconciliationEnvironment, session_id: str, after: int | None
) -> TradingJournalPage:
    scope = (
        select(NativeExecutionEvent.id)
        .join(AccountSession, AccountSession.id == NativeExecutionEvent.session_id)
        .where(NativeExecutionEvent.session_id == session_id, AccountSession.environment == environment.value)
    )
    with sessions() as session:
        cursor = _read_from(session, scope, after)
        if after is None:
            return TradingJournalPage(cursor)
        rows = session.execute(
            scope.add_columns(
                NativeExecutionEvent.event_type,
                NativeExecutionEvent.state,
                NativeExecutionEvent.occurred_at_ns,
                NativeExecutionEvent.command_id,
                NativeExecutionEvent.client_order_id,
                NativeExecutionEvent.venue_order_id,
            )
            .where(NativeExecutionEvent.id > cursor)
            .order_by(NativeExecutionEvent.id)
            .limit(TRADING_EVENT_PAGE_SIZE + 1)
        )
        records: list[TradingJournalEvent] = []
        for sequence, kind, state, timestamp, command, client, venue in rows:
            if kind not in ("order", "execution"):
                raise ValueError("unsupported_trading_event")
            records.append(
                TradingJournalEvent(
                    sequence,
                    kind,
                    state if state in _NATIVE_STATES else "UNKNOWN",
                    timestamp // 1_000_000,
                    command,
                    client,
                    venue,
                    None,
                )
            )
        return _page(cursor, records)
