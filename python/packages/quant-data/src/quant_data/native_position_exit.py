"""Verify a protected exit against the signed position and pending obligations."""

from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .commands import InvalidTransition, OrderCommand, Side, decimal_text
from .models import AccountSession, EmergencyEvent, EmergencyState
from .native_risk_book import NativeRiskBook
from .order_report import WORKING_ORDER_STATES

_MAX_POSITION_AGE_NS = 15_000_000_000


def require_position_exit(
    book: NativeRiskBook, command: OrderCommand, now_ns: int, *, own_command_id: str | None = None
) -> None:
    expected = command.expected_position_quantity
    snapshot = book.reconciliation
    if (
        expected is None
        or not isinstance(snapshot.positions, list)
        or not isinstance(snapshot.orders, list)
        or any(not isinstance(row, dict) for row in (*snapshot.positions, *snapshot.orders))
    ):
        raise InvalidTransition("native exit position evidence unavailable")
    matching = [row for row in snapshot.positions if row.get("symbol") == command.symbol]
    if len(matching) != 1:
        raise InvalidTransition("native exit requires one signed position")
    position = matching[0]
    size = position.get("quantity")
    try:
        amount = Decimal(size) if isinstance(size, str) else Decimal(0)
        decimal_text(amount)
    except (InvalidOperation, ValueError):
        raise InvalidTransition("native exit position quantity invalid") from None
    side = "SELL" if command.side is Side.BUY else "BUY"
    index, observed = position.get("position_index"), position.get("position_observed_at_ns")
    if (
        type(index) is not int
        or index != 0
        or type(observed) is not int
        or not 0 <= now_ns - observed <= _MAX_POSITION_AGE_NS
        or amount != expected
        or position.get("side") != side
    ):
        raise InvalidTransition("native exit position changed or is not one-way")
    if any(
        row.get("symbol") == command.symbol and row.get("status") in WORKING_ORDER_STATES for row in snapshot.orders
    ) or any(
        reservation.symbol == command.symbol and reservation.command_id != own_command_id
        for reservation in book.reservations
    ):
        raise InvalidTransition("native exit has a competing order")


def journal_position_exit(
    session: Session, account: AccountSession, command: OrderCommand, command_id: str, now_ns: int
) -> None:
    mode = command.exit_mode
    if mode is None or not account.protected:
        raise InvalidTransition("native exit requires the protected fence")
    reason = "operator_position_exit"
    sequence = (
        session.scalar(select(func.max(EmergencyEvent.sequence)).where(EmergencyEvent.session_id == account.id)) or 0
    )
    session.add(
        EmergencyEvent(
            session_id=account.id,
            event_id=f"operator:exit:{command_id}",
            sequence=sequence + 1,
            state=mode.value,
            reason=reason,
            command_id=command_id,
            occurred_at_ns=now_ns,
        )
    )
    account.status = mode.value
    account.protection_reason = reason
    session.merge(
        EmergencyState(
            session_id=account.id,
            state=mode.value,
            generation=account.generation,
            reason=reason,
            command_id=command_id,
            updated_at_ns=now_ns,
        )
    )
