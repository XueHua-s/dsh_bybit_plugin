"""One durable queue and idempotency namespace per native Testnet session."""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from sqlalchemy import BigInteger, case, cast, func, insert, select, text, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .commands import LedgerConflict, fingerprint, identifier
from .models import AccountSession, ExecutionCommand, NativeStrategyRequest, NativeStrategyReversal
from .native_entry_control import read_entry_control
from .native_execution_evidence import SignedOrderExecution, terminal_signed_execution
from .native_recovery import session_commands
from .native_strategy_selection import StoredStrategySelection, from_retained_plan, read_selections, write_selections
from .position_outcome_source import PositionEvidence, read_position_evidence

ACTIVE_STRATEGY_PHASES = ("queued", "evaluating", "awaiting_close", "evaluating_reverse")
_RECENT_PLAN_COUNT = 12
_READ_PHASE = """
    SELECT coalesce(request.outcome, 'idle')
    FROM account_sessions AS account
    LEFT JOIN native_strategy_requests AS request ON request.session_id = account.id
        AND request.generation = account.generation AND request.outcome IN ('queued', 'evaluating', 'awaiting_close', 'evaluating_reverse')
    WHERE account.id = :session_id AND account.environment = 'testnet' AND account.generation = :generation
    LIMIT 2
"""


def read_native_strategy_phase(database: Path, session_id: str, generation: int) -> str | None:
    """Look up the current generation's active queue with a bounded, read-only connection."""
    try:
        uri = database.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.05)) as db:
            rows = db.execute(_READ_PHASE, {"session_id": session_id, "generation": generation}).fetchall()
            if len(rows) == 1:
                phase: object = rows[0][0]
                return phase if isinstance(phase, str) else None
    except (OSError, sqlite3.Error):
        return None


def read_postgres_strategy_phase(engine: Engine, session_id: str, generation: int) -> str | None:
    try:
        with engine.begin() as db:
            db.exec_driver_sql("SET LOCAL statement_timeout = '250ms'")
            rows = db.execute(text(_READ_PHASE), {"session_id": session_id, "generation": generation}).fetchall()
            if len(rows) == 1 and isinstance(rows[0][0], str):
                return rows[0][0]
    except SQLAlchemyError:
        pass
    return None


class StrategyQueueUnavailable(ValueError):
    pass


def lock_testnet_generation(session: Session, session_id: str, generation: int) -> bool:
    """Serialize durable strategy writes with native ownership and entry control."""
    return (
        session.scalar(
            update(AccountSession)
            .where(
                AccountSession.id == session_id,
                AccountSession.environment == "testnet",
                AccountSession.generation == generation,
            )
            .values(generation=AccountSession.generation)
            .returning(AccountSession.id)
        )
        is not None
    )


@dataclass(frozen=True, slots=True)
class StrategyRequest:
    request_id: str
    native_request_id: str
    grant_digest: str
    generation: int
    entry_revision: int
    expires_at_ns: int
    symbols: tuple[str, ...]
    outcome: str
    reason: str | None


@dataclass(frozen=True, slots=True)
class StrategyReversal:
    symbol: str
    target_exposure: Decimal
    entry_request_id: str


@dataclass(frozen=True, slots=True)
class RecordedStrategyPlan:
    request: StrategyRequest
    initial_json: str
    reverse_json: str | None


@dataclass(frozen=True, slots=True)
class RecordedStrategyExecutions:
    plan: RecordedStrategyPlan | None
    initial: SignedOrderExecution | None
    reversal: SignedOrderExecution | None


class NativeStrategyStore:
    """Called by the exclusive native owner. Admission is inside its entry lock."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        session_id: str,
        *,
        reversals: bool = False,
        selection_history: bool = False,
    ) -> None:
        self._sessions = sessions
        self._session_id = identifier(session_id, "session_id")
        self._reversals = reversals
        self._selection_history = selection_history

    def selections(self, symbols: tuple[str, ...]) -> dict[str, StoredStrategySelection]:
        if not self._selection_history:
            return {}
        try:
            with self._sessions() as session:
                return read_selections(session, self._session_id, symbols)
        except SQLAlchemyError:
            raise StrategyQueueUnavailable("strategy_selection_unavailable") from None

    def get(self, request_id: str) -> StrategyRequest | None:
        with self._sessions() as session:
            row = session.get(NativeStrategyRequest, (self._session_id, request_id))
            return None if row is None else _record(row)

    def executed_plan(self, request_id: str) -> RecordedStrategyExecutions | None:
        """Read only the signed executions attributable to this strategy request."""
        with self._sessions() as session:
            account = session.get(AccountSession, self._session_id)
            row = session.get(NativeStrategyRequest, (self._session_id, request_id))
            if account is None or account.environment != "testnet" or row is None:
                return None
            return self._read_executed_plan(session, account, row)

    def executed_plan_for_order(self, client_order_id: str) -> RecordedStrategyExecutions | None:
        """Resolve one signed client ID in this account's native admission namespace."""
        with self._sessions() as session:
            account = session.get(AccountSession, self._session_id)
            if account is None or account.environment != "testnet":
                return None
            command = session.scalar(
                session_commands(account).where(ExecutionCommand.native_client_order_id == client_order_id)
            )
            if command is None:
                return None
            request = NativeStrategyRequest
            row = session.scalar(
                select(request).where(request.session_id == account.id, request.native_request_id == command.request_id)
            )
            if row is None and self._reversals:
                reverse = NativeStrategyReversal
                row = session.scalar(
                    select(request)
                    .join(
                        reverse, (request.session_id == reverse.session_id) & (request.request_id == reverse.request_id)
                    )
                    .where(reverse.session_id == account.id, reverse.entry_request_id == command.request_id)
                )
            return None if row is None else self._read_executed_plan(session, account, row)

    def position_evidence(self, symbol: str, start_ms: int, end_ms: int) -> PositionEvidence:
        with self._sessions() as session:
            return read_position_evidence(session, self._session_id, symbol, start_ms, end_ms)

    def _read_executed_plan(
        self, session: Session, account: AccountSession, row: NativeStrategyRequest
    ) -> RecordedStrategyExecutions:
        if row.plan_json is None:
            return RecordedStrategyExecutions(None, None, None)
        reverse = session.get(NativeStrategyReversal, (account.id, row.request_id)) if self._reversals else None
        return RecordedStrategyExecutions(
            RecordedStrategyPlan(_record(row), row.plan_json, None if reverse is None else reverse.entry_plan_json),
            terminal_signed_execution(session, account, row.native_request_id),
            None
            if reverse is None or reverse.entry_plan_json is None
            else terminal_signed_execution(session, account, reverse.entry_request_id),
        )

    def recent_plans(self) -> tuple[RecordedStrategyPlan, ...]:
        request, reversal = NativeStrategyRequest, NativeStrategyReversal
        with self._sessions() as session:
            if session.get_bind().dialect.name == "postgresql":
                document = case((func.pg_input_is_valid(request.plan_json, "jsonb"), cast(request.plan_json, JSONB)))
                raw_ms = document.op("->>")("as_of_ms")
                recorded_ms = case((func.pg_input_is_valid(raw_ms, "bigint"), cast(raw_ms, BigInteger)))
            else:
                recorded_ms = case(
                    (func.json_valid(request.plan_json), func.json_extract(request.plan_json, "$.as_of_ms"))
                )
            rows = session.execute(
                select(request, reversal.entry_plan_json)
                .outerjoin(
                    reversal, (reversal.session_id == request.session_id) & (reversal.request_id == request.request_id)
                )
                .where(request.session_id == self._session_id, request.plan_json.is_not(None))
                .order_by(request.generation.desc(), recorded_ms.desc().nulls_last(), request.request_id)
                .limit(_RECENT_PLAN_COUNT)
            )
            return tuple(
                RecordedStrategyPlan(_record(row), row.plan_json, reverse_json)
                for row, reverse_json in rows
                if row.plan_json is not None
            )

    def enqueue(
        self,
        request_id: str,
        symbols: tuple[str, ...],
        *,
        grant_id: str,
        grant_digest: str,
        generation: int,
        entry_revision: int,
        expires_at_ns: int,
        max_attempts: int,
    ) -> StrategyRequest:
        identifier(request_id, "strategy_request_id")
        with self._sessions.begin() as session:
            row = session.get(NativeStrategyRequest, (self._session_id, request_id))
            if row is not None:
                existing = _record(row)
                if (existing.symbols, existing.entry_revision) != (symbols, entry_revision):
                    raise LedgerConflict("strategy_request_conflict")
                return existing
            scope = NativeStrategyRequest.session_id == self._session_id
            previous = session.scalars(
                select(NativeStrategyRequest.grant_digest)
                .where(
                    scope,
                    NativeStrategyRequest.grant_id == grant_id,
                )
                .limit(max_attempts)
            ).all()
            if previous and any(digest != grant_digest for digest in previous):
                raise LedgerConflict("strategy_grant_conflict")
            if len(previous) >= max_attempts:
                raise StrategyQueueUnavailable("strategy_grant_limit")
            if (
                session.scalar(
                    select(NativeStrategyRequest.request_id)
                    .where(
                        scope,
                        NativeStrategyRequest.generation == generation,
                        NativeStrategyRequest.outcome.in_(ACTIVE_STRATEGY_PHASES),
                    )
                    .limit(1)
                )
                is not None
            ):
                raise StrategyQueueUnavailable("strategy_queue_busy")
            key = fingerprint(json.dumps([self._session_id, request_id], separators=(",", ":")))
            # Use the stable Testnet column set for this insert. A database
            # paused before migration 0032 can still serve the Testnet owner
            # while the additive Mainnet columns are being applied.
            session.execute(
                insert(NativeStrategyRequest).values(
                    session_id=self._session_id,
                    request_id=request_id,
                    native_request_id="strategy-" + key,
                    symbols_json=json.dumps(symbols, separators=(",", ":")),
                    grant_id=grant_id,
                    grant_digest=grant_digest,
                    generation=generation,
                    entry_revision=entry_revision,
                    expires_at_ns=expires_at_ns,
                    outcome="queued",
                    reason=None,
                    plan_json=None,
                )
            )
            row = session.get(NativeStrategyRequest, (self._session_id, request_id))
            if row is None:
                raise StrategyQueueUnavailable("strategy_request_insert_missing")
            return _record(row)

    def claim(self, generation: int) -> StrategyRequest | None:
        with self._sessions.begin() as session:
            row = session.scalar(
                select(NativeStrategyRequest)
                .where(
                    NativeStrategyRequest.session_id == self._session_id,
                    NativeStrategyRequest.generation == generation,
                    NativeStrategyRequest.outcome == "queued",
                )
                .limit(1)
            )
            if row is None:
                return None
            row.outcome = "evaluating"
            return _record(row)

    def record_plan(self, request_id: str, plan: str) -> None:
        if len(plan.encode("utf-8")) > 65_536:
            raise ValueError("strategy_plan_size")
        with self._sessions.begin() as session:
            row = self._owned(session, request_id, "evaluating")
            if row.plan_json is not None:
                raise LedgerConflict("strategy_plan_already_recorded")
            self._remember_selection(session, row, _record(row).symbols, plan)
            row.plan_json = plan

    def stage_reversal(self, request_id: str, symbol: str, target: Decimal) -> None:
        if not self._reversals or not target.is_finite() or not 0 < abs(target) <= 1:
            raise ValueError("strategy_reversal_scope")
        with self._sessions.begin() as session:
            row = self._owned(session, request_id, "evaluating")
            if row.plan_json is None or session.get(NativeStrategyReversal, (self._session_id, request_id)) is not None:
                raise LedgerConflict("strategy_reversal_already_staged_or_plan_missing")
            session.add(
                NativeStrategyReversal(
                    session_id=self._session_id,
                    request_id=request_id,
                    symbol=symbol,
                    target_exposure=str(target),
                    entry_request_id=row.native_request_id.replace("strategy-", "strategy-reverse-", 1),
                )
            )

    def reversal(self, request_id: str) -> StrategyReversal | None:
        if not self._reversals:
            return None
        with self._sessions() as session:
            row = session.get(NativeStrategyReversal, (self._session_id, request_id))
            return None if row is None else _reversal(row)

    def awaiting_reversal(self, generation: int) -> tuple[StrategyRequest, StrategyReversal] | None:
        if not self._reversals:
            return None
        with self._sessions() as session:
            match = session.execute(
                select(NativeStrategyRequest, NativeStrategyReversal)
                .join(NativeStrategyReversal)
                .where(
                    NativeStrategyRequest.session_id == self._session_id,
                    NativeStrategyRequest.generation == generation,
                    NativeStrategyRequest.outcome == "awaiting_close",
                )
            ).one_or_none()
            return None if match is None else (_record(match[0]), _reversal(match[1]))

    def record_reverse_plan(self, request_id: str, plan: str) -> None:
        if len(plan.encode("utf-8")) > 65_536:
            raise ValueError("strategy_plan_size")
        with self._sessions.begin() as session:
            request = self._owned(session, request_id, "awaiting_close")
            row = session.get(NativeStrategyReversal, (self._session_id, request_id))
            if row is None or row.entry_plan_json is not None:
                raise LedgerConflict("strategy_reversal_not_owned")
            self._remember_selection(session, request, (row.symbol,), plan)
            row.entry_plan_json = plan
            request.outcome = "evaluating_reverse"

    def finish(self, request_id: str, outcome: str, reason: str | None, *, expected: str = "evaluating") -> None:
        with self._sessions.begin() as session:
            row = self._owned(session, request_id, expected)
            row.outcome, row.reason = outcome, reason

    def _owned(self, session: Session, request_id: str, expected: str) -> NativeStrategyRequest:
        row = session.get(NativeStrategyRequest, (self._session_id, request_id))
        if row is None or row.outcome != expected:
            raise LedgerConflict("strategy_request_not_owned")
        return row

    def _remember_selection(
        self, session: Session, request: NativeStrategyRequest, symbols: tuple[str, ...], plan: str
    ) -> None:
        if not self._selection_history:
            return
        if not lock_testnet_generation(session, self._session_id, request.generation):
            raise StrategyQueueUnavailable("strategy_selection_scope_changed")
        state = read_entry_control(session, self._session_id)
        if state.frozen or state.revision != request.entry_revision:
            raise StrategyQueueUnavailable("strategy_selection_scope_changed")
        selections = from_retained_plan(plan, self._session_id, request.generation, symbols)
        if selections:
            write_selections(session, self._session_id, selections)


def _record(row: NativeStrategyRequest) -> StrategyRequest:
    return StrategyRequest(
        row.request_id,
        row.native_request_id,
        row.grant_digest,
        row.generation,
        row.entry_revision,
        row.expires_at_ns,
        tuple(json.loads(row.symbols_json)),
        row.outcome,
        row.reason,
    )


def _reversal(row: NativeStrategyReversal) -> StrategyReversal:
    return StrategyReversal(row.symbol, Decimal(row.target_exposure), row.entry_request_id)
