"""Advance native command and reservation state from complete joined reports."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation, localcontext

from sqlalchemy import select
from sqlalchemy.orm import Session

from .commands import (
    CONDITIONAL_EXIT_TRIGGER_BASIS,
    InvalidTransition,
    OrderCommand,
    Side,
    decimal_text,
    fingerprint,
    identifier,
)
from .commands import CommandState as S
from .ledger import _record, _transition_in_session
from .models import AccountSession, CommandEvent, ExecutionCommand, ExecutionReservation, NativeAdmissionDecision
from .native_recovery import session_commands
from .native_valuation import reservation_notional
from .order_report import TRIGGER_FIELDS

_STATES = {
    "NEW": S.ACCEPTED,
    "ACCEPTED": S.ACCEPTED,
    "PARTIALLY_FILLED": S.PARTIALLY_FILLED,
    "FILLED": S.FILLED,
    "CANCELED": S.CANCELLED,
    "CANCELLED": S.CANCELLED,
    "EXPIRED": S.CANCELLED,
    "REJECTED": S.REJECTED,
}
_CONDITIONAL_STATES = {"UNTRIGGERED": S.ACCEPTED, "TRIGGERED": S.ACCEPTED, "DEACTIVATED": S.CANCELLED}
_TERMINAL = {S.FILLED, S.CANCELLED, S.REJECTED}
SIGNED_SETTLEMENT_PREFIX = "internal:venue-report:"


def signed_settlement_id(venue_order_id: str, state: S, filled: Decimal) -> str:
    binding = _venue_binding(venue_order_id)
    return binding + fingerprint(f"{state.value}:{decimal_text(filled)}")[:24]


def _venue_binding(venue_order_id: str) -> str:
    return SIGNED_SETTLEMENT_PREFIX + fingerprint(venue_order_id) + ":"


def settle_native_reports(session: Session, account: AccountSession, orders: object, executions: object) -> None:
    if not isinstance(orders, list) or not isinstance(executions, list):
        raise InvalidTransition("invalid settlement report arrays")
    reports: dict[str, list[dict[str, object]]] = defaultdict(list)
    for report in orders:
        if isinstance(report, dict) and isinstance(client := report.get("client_order_id"), str):
            reports[client].append(report)
    if not reports:
        return

    fills: dict[str, list[dict[str, object]]] = defaultdict(list)
    for fill in executions:
        if isinstance(fill, dict) and isinstance(client := fill.get("client_order_id"), str) and client in reports:
            fills[client].append(fill)

    clients = list(reports)
    counted_trades: set[tuple[str, str]] = set()
    for offset in range(0, len(clients), 200):
        commands = (
            session_commands(account)
            .where(ExecutionCommand.native_client_order_id.in_(clients[offset : offset + 200]))
            .order_by(ExecutionCommand.request_id)
        )
        for row in session.scalars(commands):
            order_reports = reports[row.native_client_order_id]
            identity = _identity(order_reports[0])
            if any(_identity(report) != identity for report in order_reports):
                raise InvalidTransition("conflicting native order identities")
            command = _record(row).command
            conditional = command if command.trigger_price is not None else None
            total = _execution_total(fills[row.native_client_order_id], identity, counted_trades, conditional)
            _settle_order(session, row, _latest_order(order_reports), total)


def _latest_order(reports: list[dict[str, object]]) -> dict[str, object]:
    latest = max(reports, key=_timestamp)
    timestamp = _timestamp(latest)
    fields = ("status", "quantity", "filled_quantity", "reduce_only", "limit_price", *TRIGGER_FIELDS)
    if any(
        _timestamp(report) == timestamp and any(report.get(field) != latest.get(field) for field in fields)
        for report in reports
    ):
        raise InvalidTransition("ambiguous simultaneous native order reports")
    return latest


def _settle_order(session: Session, row: ExecutionCommand, report: dict[str, object], total: Decimal) -> None:
    order = _record(row)
    decision = session.get(NativeAdmissionDecision, row.id)
    state = _report_state(order.command, report)
    _, venue, symbol, side = _identity(report)
    filled = _quantity(report.get("filled_quantity"))
    if (
        decision is None
        or not decision.allowed
        or state is None
        or (symbol, side) != (order.command.symbol, order.command.side.value.upper())
        or _quantity(report.get("quantity")) != order.command.quantity
        or (order.command.exit_mode is not None and report.get("reduce_only") is not True)
        # Bybit reports integer milliseconds. The local decision can be later
        # within the same millisecond even when the order followed the claim.
        or _timestamp(report) // 1_000_000 < decision.evaluated_at_ns // 1_000_000
        or total != filled
        or (state is S.CANCELLED and filled >= order.command.quantity)
    ):
        raise InvalidTransition("order report contradicts native command")
    identifier(venue, "venue order ID")
    binding = _venue_binding(venue)
    prior = session.scalar(
        select(CommandEvent.event_id)
        .where(CommandEvent.command_id == row.id, CommandEvent.event_id.startswith(SIGNED_SETTLEMENT_PREFIX))
        .limit(1)
    )
    if prior is not None and not prior.startswith(binding):
        raise InvalidTransition("native venue identity changed")

    event_id = signed_settlement_id(venue, state, filled)
    same = state is order.state and filled == order.cumulative_filled
    outcome = _transition_in_session(session, row.id, event_id, state, filled, None, {state} if same else None)
    if outcome.state is not state or outcome.cumulative_filled != filled:
        raise InvalidTransition("native report would rewind command history")

    reservation = session.get(ExecutionReservation, row.id)
    if state in _TERMINAL:
        if reservation is not None:
            session.delete(reservation)
    elif reservation is None:
        raise InvalidTransition("open native order reservation missing")
    else:
        with localcontext() as arithmetic:
            arithmetic.prec = 100
            remaining = order.command.quantity - filled
            reservation.remaining_quantity = decimal_text(remaining)
            reservation.reserved_notional = reservation_notional(remaining, Decimal(decision.reservation_price))


def _report_state(command: OrderCommand, report: dict[str, object]) -> S | None:
    status = str(report.get("status"))
    trigger = command.trigger_price
    if trigger is None:
        return _STATES.get(status) if TRIGGER_FIELDS.isdisjoint(report) else None
    if (
        _quantity(report.get("trigger_price")) != trigger
        or _quantity(report.get("limit_price")) != command.limit_price
        or report.get("trigger_basis") != CONDITIONAL_EXIT_TRIGGER_BASIS
        or report.get("trigger_direction") != command.trigger_direction
    ):
        raise InvalidTransition("order report contradicts approved conditional prices or trigger")
    # Untriggered and triggering reports establish an open obligation under the same client ID.
    return _CONDITIONAL_STATES[status] if status in _CONDITIONAL_STATES else _STATES.get(status)


def _execution_total(
    fills: list[dict[str, object]],
    identity: tuple[str, str, str, str],
    counted_trades: set[tuple[str, str]],
    conditional: OrderCommand | None,
) -> Decimal:
    with localcontext() as arithmetic:
        arithmetic.prec = 100
        total = Decimal(0)
        for fill in fills:
            trade_id = fill.get("trade_id")
            qty = _quantity(fill.get("quantity"))
            if _identity(fill) != identity or not isinstance(trade_id, str) or qty <= 0:
                raise InvalidTransition("invalid or duplicate native execution identity")
            trade = (identity[2], identifier(trade_id, "trade ID"))
            if trade in counted_trades:
                raise InvalidTransition("duplicate native execution identity")
            counted_trades.add(trade)
            if conditional is not None:
                price = _quantity(fill.get("price"))
                limit = conditional.limit_price
                assert limit is not None
                if price <= 0 or (price > limit if conditional.side is Side.BUY else price < limit):
                    raise InvalidTransition("conditional execution outside approved price limit")
            total += qty
    return total


def _timestamp(report: dict[str, object]) -> int:
    timestamp = report.get("timestamp_ns")
    if type(timestamp) is not int or timestamp < 0:
        raise InvalidTransition("invalid native order time")
    return timestamp


def _identity(report: dict[str, object]) -> tuple[str, str, str, str]:
    fields = (
        report.get("client_order_id"),
        report.get("venue_order_id"),
        report.get("symbol"),
        report.get("side"),
    )
    client, venue, symbol, side = fields
    if (
        not isinstance(client, str)
        or not isinstance(venue, str)
        or not isinstance(symbol, str)
        or not isinstance(side, str)
    ):
        raise InvalidTransition("invalid order report identity")
    return client, venue, symbol, side


def _quantity(value: object) -> Decimal:
    if not isinstance(value, str) or len(value) > 64:
        raise InvalidTransition("invalid order report quantity")
    try:
        amount = Decimal(value)
        decimal_text(amount)
    except (InvalidOperation, ValueError):
        raise InvalidTransition("invalid order report quantity") from None
    return amount
