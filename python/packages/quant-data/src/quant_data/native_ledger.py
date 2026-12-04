"""Generation-bound simulated-venue admission and dispatch claims, with no venue IO."""

from __future__ import annotations

import re
from collections.abc import Callable
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from quant_data.commands import (
    CommandRecord,
    CommandState,
    EmergencyState,
    Environment,
    InvalidTransition,
    LedgerConflict,
    OrderCommand,
    RiskCode,
    decimal_text,
    fingerprint,
    identifier,
)
from quant_data.ledger import _record, _same_command, _transition_in_session
from quant_data.models import (
    AccountSession,
    CommandEvent,
    ExecutionCommand,
    ExecutionReservation,
    NativeAdmissionDecision,
    ReconciliationSnapshot,
)
from quant_data.models import (
    EmergencyState as EmergencyStateRow,
)
from quant_data.native_admission_record import NativeRiskRecord, persist_native_decision
from quant_data.native_entry_control import require_entry_open
from quant_data.native_position_exit import journal_position_exit, require_position_exit
from quant_data.native_risk_book import NativeRiskBook, read_risk_book
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_store import ReconciliationStore

_ENTRY_ENVIRONMENTS = (Environment.DEMO, Environment.TESTNET)


def admit_native(
    sessions: sessionmaker[Session],
    command: OrderCommand,
    session_id: str,
    expected_generation: int,
    reconciliation_revision: int,
    allowed: bool,
    decision_code: RiskCode,
    *,
    risk_book_version: str,
    policy_fingerprint: str,
    context_fingerprint: str,
    evaluated_at_ns: int,
    expires_at_ns: int,
    reservation_price: Decimal,
) -> CommandRecord:
    if command.environment not in _ENTRY_ENVIRONMENTS:
        raise ValueError("native admission requires Demo or Testnet")
    exit_mode = command.exit_mode
    if command.environment is Environment.DEMO and exit_mode is None and not command.immediate_or_cancel:
        raise ValueError("Demo entry requires an IOC order")
    if command.reduce_only and exit_mode is None:
        raise ValueError("native reduction requires a position-bound authorization")
    identifier(session_id, "session_id")
    _nonnegative(expected_generation, "expected_generation")
    _nonnegative(reconciliation_revision, "reconciliation_revision")
    _fingerprint(policy_fingerprint, "policy_fingerprint")
    _fingerprint(context_fingerprint, "context_fingerprint")
    _fingerprint(risk_book_version, "risk_book_version")
    if type(allowed) is not bool or not isinstance(decision_code, RiskCode):
        raise TypeError("typed native risk decision required")
    if allowed != (decision_code is RiskCode.APPROVED):
        raise ValueError("risk code contradicts allowed flag")
    if type(evaluated_at_ns) is not int or type(expires_at_ns) is not int or expires_at_ns <= evaluated_at_ns:
        raise ValueError("risk decision expiry must follow evaluation")
    decimal_text(reservation_price)
    if reservation_price <= 0:
        raise ValueError("native reservation price must be positive")

    payload = command.canonical()
    digest = fingerprint(payload)
    try:
        with sessions.begin() as session:
            existing = _existing_native(
                session, command, digest, session_id, expected_generation, reconciliation_revision
            )
            if existing is not None:
                return existing
            account = _native_account(
                session,
                session_id,
                command.account_ref,
                expected_generation,
                command.environment,
                position_exit=exit_mode is not None,
            )
            snapshot = _native_reconciliation(
                session, session_id, expected_generation, reconciliation_revision, evaluated_at_ns
            )
            if exit_mode is None:
                _native_emergency(session, session_id, expected_generation)
            if allowed:
                book = read_risk_book(
                    session,
                    command.account_ref,
                    snapshot,
                    environment=ReconciliationEnvironment(command.environment.value),
                )
                if book.version != risk_book_version:
                    raise InvalidTransition("native risk book changed before reservation")
                if exit_mode is not None:
                    require_position_exit(book, command, evaluated_at_ns)
            record = persist_native_decision(
                session,
                account,
                command,
                NativeRiskRecord(
                    allowed,
                    decision_code,
                    risk_book_version,
                    policy_fingerprint,
                    context_fingerprint,
                    evaluated_at_ns,
                    expires_at_ns,
                    reservation_price,
                ),
            )
            if allowed and exit_mode is not None:
                journal_position_exit(session, account, command, record.id, evaluated_at_ns)
            return record
    except IntegrityError:
        with sessions() as session:
            existing = _existing_native(
                session, command, digest, session_id, expected_generation, reconciliation_revision
            )
            if existing is None:
                raise
            return existing


def capture_risk_book(
    sessions: sessionmaker[Session],
    session_id: str,
    account_ref: str,
    generation: int,
    revision: int,
    now_ns: int,
    *,
    position_exit: bool = False,
    environment: Environment = Environment.TESTNET,
) -> NativeRiskBook:
    if environment not in _ENTRY_ENVIRONMENTS:
        raise InvalidTransition("native risk environment unavailable")
    with sessions.begin() as session:
        _native_account(session, session_id, account_ref, generation, environment, position_exit=position_exit)
        snapshot = _native_reconciliation(session, session_id, generation, revision, now_ns)
        if not position_exit:
            _native_emergency(session, session_id, generation)
        return read_risk_book(session, account_ref, snapshot, environment=ReconciliationEnvironment(environment.value))


def claim_native_dispatch(
    sessions: sessionmaker[Session],
    get_command: Callable[[str], CommandRecord],
    command_id: str,
    session_id: str,
    expected_generation: int,
    reconciliation_revision: int,
    now_ns: int,
    *,
    handoff: bool = False,
) -> tuple[bool, CommandRecord]:
    identifier(session_id, "session_id")
    _nonnegative(expected_generation, "expected_generation")
    _nonnegative(reconciliation_revision, "reconciliation_revision")
    _nonnegative(now_ns, "now_ns")
    try:
        with sessions.begin() as session:
            row = session.get(ExecutionCommand, command_id)
            if row is None:
                raise KeyError("unknown command")
            if row.environment not in _ENTRY_ENVIRONMENTS:
                raise InvalidTransition("native dispatch requires Demo or Testnet")
            command = _record(row).command
            exit_mode = command.exit_mode
            if command.environment is Environment.DEMO and exit_mode is None and not command.immediate_or_cancel:
                raise InvalidTransition("invalid Demo entry dispatch")
            if command.reduce_only and exit_mode is None:
                raise InvalidTransition("legacy native reduction cannot be dispatched")
            _native_account(
                session,
                session_id,
                row.account_ref,
                expected_generation,
                command.environment,
                position_exit=exit_mode is not None,
            )
            snapshot = _native_reconciliation(session, session_id, expected_generation, reconciliation_revision, now_ns)
            _native_emergency(
                session,
                session_id,
                expected_generation,
                mode=exit_mode or EmergencyState.RUNNING,
                command_id=row.id if exit_mode is not None else None,
            )
            decision = session.get(NativeAdmissionDecision, command_id)
            if decision is None or not decision.allowed or decision.session_id != session_id:
                raise InvalidTransition("native risk admission is absent or rejected")
            if (
                decision.account_generation != expected_generation
                or decision.reconciliation_revision != reconciliation_revision
            ):
                raise InvalidTransition("native risk context is stale")
            if now_ns >= decision.expires_at_ns:
                raise InvalidTransition("native risk decision expired")
            if exit_mode is not None:
                require_position_exit(
                    read_risk_book(
                        session, row.account_ref, snapshot, environment=ReconciliationEnvironment(row.environment)
                    ),
                    command,
                    now_ns,
                    own_command_id=row.id,
                )
            reservation = session.get(ExecutionReservation, command_id)
            if (
                reservation is None
                or reservation.session_id != session_id
                or reservation.account_generation != expected_generation
                or reservation.reconciliation_revision != reconciliation_revision
            ):
                raise InvalidTransition("native reservation is missing or stale")
            if (
                handoff
                and session.scalar(
                    select(CommandEvent.id).where(
                        CommandEvent.command_id == command_id,
                        CommandEvent.event_id == "internal:native-dispatch",
                    )
                )
                is None
            ):
                raise InvalidTransition("native dispatch was not claimed")
            result = _transition_in_session(
                session,
                command_id,
                "internal:native-handoff" if handoff else "internal:native-dispatch",
                CommandState.DISPATCHING,
                Decimal(0),
                None,
                {CommandState.DISPATCHING if handoff else CommandState.READY},
                replay=False,
            )
            return True, result
    except InvalidTransition:
        return False, get_command(command_id)


def _existing_native(
    session: Session,
    command: OrderCommand,
    digest: str,
    session_id: str,
    expected_generation: int,
    reconciliation_revision: int,
) -> CommandRecord | None:
    row = session.scalar(
        select(ExecutionCommand).where(
            ExecutionCommand.environment == command.environment.value,
            ExecutionCommand.account_ref == command.account_ref,
            ExecutionCommand.request_id == command.request_id,
        )
    )
    if row is None:
        return None
    _same_command(row, digest)
    decision = session.get(NativeAdmissionDecision, row.id)
    if decision is None or (
        decision.session_id != session_id
        or decision.account_generation != expected_generation
        or decision.reconciliation_revision != reconciliation_revision
    ):
        raise LedgerConflict("native admission binding conflict")
    return _record(row)


def _native_account(
    session: Session,
    session_id: str,
    account_ref: str,
    generation: int,
    environment: Environment,
    *,
    position_exit: bool = False,
) -> AccountSession:
    # Hold the same write fence used by generation changes until the command
    # transaction commits. A validated read alone cannot fence another writer.
    protection = AccountSession.protected == int(position_exit)
    if not position_exit:
        protection &= AccountSession.status == EmergencyState.RUNNING.value
    matched = session.scalar(
        update(AccountSession)
        .where(
            AccountSession.id == session_id,
            AccountSession.generation == generation,
            AccountSession.environment == environment.value,
            AccountSession.account_ref == account_ref,
            protection,
        )
        .values(generation=AccountSession.generation)
        .returning(AccountSession.id)
    )
    account = session.get(AccountSession, session_id)
    if account is None or account.environment != environment.value or account.account_ref != account_ref:
        raise InvalidTransition("native account binding is unknown")
    if account.generation != generation:
        raise InvalidTransition("native account generation is stale")
    if matched is None:
        raise InvalidTransition("native account is protected")
    return account


def _native_reconciliation(
    session: Session,
    session_id: str,
    generation: int,
    revision: int,
    now_ns: int,
) -> ReconciliationSnapshot:
    account = session.get(AccountSession, session_id)
    if account is None or account.generation != generation or account.reconciliation_revision != revision:
        raise InvalidTransition("native reconciliation revision is stale")
    try:
        return ReconciliationStore.require_current_snapshot(
            session,
            session_id,
            generation,
            revision,
            now_ns,
            environment=ReconciliationEnvironment(account.environment),
        )
    except ValueError:
        raise InvalidTransition("native reconciliation is incomplete or stale")


def _native_emergency(
    session: Session,
    session_id: str,
    generation: int,
    *,
    mode: EmergencyState = EmergencyState.RUNNING,
    command_id: str | None = None,
) -> None:
    if mode is EmergencyState.RUNNING:
        require_entry_open(session, session_id)
    emergency = session.get(EmergencyStateRow, session_id)
    if emergency is None or (
        emergency.generation != generation or emergency.state != mode.value or emergency.command_id != command_id
    ):
        raise InvalidTransition("native emergency fence does not authorize this action")


def _nonnegative(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")


def _fingerprint(value: str, name: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError(f"invalid {name}")
