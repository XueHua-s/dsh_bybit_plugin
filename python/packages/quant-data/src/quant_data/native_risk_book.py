"""Read a native risk book inside the account transaction that fences its writers."""

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .commands import CommandState, InvalidTransition, decimal_text, fingerprint
from .ledger import _record as _command_record
from .models import (
    ExecutionCommand,
    ExecutionReservation,
    NativeAdmissionDecision,
    NativeExecutionEvent,
    ReconciliationSnapshot,
)
from .reconciliation_contracts import ReconciliationEnvironment
from .reconciliation_projection import snapshot_record
from .reconciliation_store import ReconciliationRecord

_PENDING = (
    CommandState.READY.value,
    CommandState.DISPATCHING.value,
    CommandState.ACCEPTED.value,
    CommandState.PARTIALLY_FILLED.value,
    CommandState.RECONCILIATION_REQUIRED.value,
)
_MAX_RESERVATIONS = 10_000


@dataclass(frozen=True)
class NativeReservation:
    command_id: str
    native_client_order_id: str
    symbol: str
    side: str
    remaining_quantity: Decimal
    notional: Decimal
    reserved_at_ns: int
    limit_price: Decimal | None = None


@dataclass(frozen=True)
class NativeRiskBook:
    reconciliation: ReconciliationRecord
    reservations: tuple[NativeReservation, ...]
    last_approved_at_ns: int
    version: str
    last_private_activity_ns: int = 0


def read_risk_book(
    session: Session,
    account_ref: str,
    snapshot: ReconciliationSnapshot,
    *,
    environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET,
) -> NativeRiskBook:
    missing = session.scalar(
        select(ExecutionCommand.id)
        .join(NativeAdmissionDecision, NativeAdmissionDecision.command_id == ExecutionCommand.id)
        .outerjoin(ExecutionReservation, ExecutionReservation.command_id == ExecutionCommand.id)
        .where(
            NativeAdmissionDecision.session_id == snapshot.session_id,
            NativeAdmissionDecision.allowed == 1,
            ExecutionCommand.state.in_(_PENDING),
            (ExecutionReservation.command_id.is_(None)) | (ExecutionReservation.session_id != snapshot.session_id),
        )
        .limit(1)
    )
    if missing is not None:
        raise InvalidTransition("active native command is missing its reservation")
    rows = session.execute(
        select(ExecutionReservation, ExecutionCommand)
        .outerjoin(ExecutionCommand, ExecutionReservation.command_id == ExecutionCommand.id)
        .where(ExecutionReservation.session_id == snapshot.session_id)
        .order_by(ExecutionReservation.command_id)
        .limit(_MAX_RESERVATIONS + 1)
    )
    reservations: list[NativeReservation] = []
    for row, command in rows:
        if len(reservations) == _MAX_RESERVATIONS:
            raise InvalidTransition("native reservation book exceeds limit")
        if command is None or command.environment != environment.value or command.account_ref != account_ref:
            raise InvalidTransition("native reservation has no scoped command")
        try:
            quantity, notional = Decimal(row.remaining_quantity), Decimal(row.reserved_notional)
            decimal_text(quantity)
            decimal_text(notional)
        except (InvalidOperation, ValueError):
            raise InvalidTransition("native reservation amounts invalid") from None
        if quantity <= 0 or notional <= 0:
            raise InvalidTransition("native reservation amounts invalid")
        reservations.append(
            NativeReservation(
                row.command_id,
                command.native_client_order_id,
                row.symbol,
                row.side,
                quantity,
                notional,
                row.reserved_at_ns,
                _command_record(command).command.limit_price,
            )
        )
    last_approval = (
        session.scalar(
            select(func.max(NativeAdmissionDecision.evaluated_at_ns)).where(
                NativeAdmissionDecision.session_id == snapshot.session_id, NativeAdmissionDecision.allowed == 1
            )
        )
        or 0
    )
    last_private = (
        session.scalar(
            select(func.max(NativeExecutionEvent.occurred_at_ns)).where(
                NativeExecutionEvent.session_id == snapshot.session_id
            )
        )
        or 0
    )
    version = fingerprint(
        json.dumps(
            [
                snapshot.session_id,
                snapshot.generation,
                snapshot.revision,
                snapshot.evidence_digest,
                last_approval,
                last_private,
                [
                    [
                        row.command_id,
                        row.native_client_order_id,
                        row.symbol,
                        row.side,
                        decimal_text(row.remaining_quantity),
                        decimal_text(row.notional),
                        row.reserved_at_ns,
                        None if row.limit_price is None else decimal_text(row.limit_price),
                    ]
                    for row in reservations
                ],
            ],
            separators=(",", ":"),
            ensure_ascii=True,
        )
    )
    return NativeRiskBook(
        snapshot_record(snapshot, environment), tuple(reservations), last_approval, version, last_private
    )
