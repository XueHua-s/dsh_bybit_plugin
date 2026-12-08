"""Resolve a terminal native command to the signed snapshot that settled its fills."""

import json
from contextlib import closing
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation, localcontext

from sqlalchemy import column, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session, load_only

from .commands import CommandRecord, CommandState, decimal_text, identifier
from .ledger import _record
from .models import AccountSession, CommandEvent, ExecutionCommand, NativeAdmissionDecision, ReconciliationSnapshot
from .native_recovery import session_commands
from .native_settlement import SIGNED_SETTLEMENT_PREFIX, signed_settlement_id

_TERMINAL_REPORTS = {CommandState.FILLED: ("FILLED",), CommandState.CANCELLED: ("CANCELLED", "CANCELED", "EXPIRED")}
_MILLISECOND_NS = 1_000_000


@dataclass(frozen=True, slots=True)
class SignedFill:
    quantity: Decimal
    price: Decimal
    fee_usdt: Decimal | None
    trade_id: str


@dataclass(frozen=True, slots=True)
class SignedOrderExecution:
    command: CommandRecord
    revision: int
    observed_at_ns: int
    evidence_digest: str
    venue_order_id: str
    fills: tuple[SignedFill, ...]


def terminal_signed_execution(
    session: Session, account: AccountSession, request_id: str
) -> SignedOrderExecution | None:
    """Use the immutable terminal audit and reconcile quantity before attributing any fill."""
    row = session.scalar(session_commands(account).where(ExecutionCommand.request_id == request_id))
    if row is None:
        return None
    command = _record(row)
    if command.state not in _TERMINAL_REPORTS or command.cumulative_filled <= 0:
        return None
    decision = session.get(NativeAdmissionDecision, row.id)
    if decision is None or not decision.allowed:
        return None
    event_ids = set(
        session.scalars(
            select(CommandEvent.event_id).where(
                CommandEvent.command_id == row.id,
                CommandEvent.state == command.state.value,
                CommandEvent.cumulative_filled == decimal_text(command.cumulative_filled),
                CommandEvent.event_id.startswith(SIGNED_SETTLEMENT_PREFIX),
            )
        )
    )
    if not event_ids:
        return None
    return _read_settlement(session, decision, command, event_ids)


def _read_settlement(
    session: Session, decision: NativeAdmissionDecision, command: CommandRecord, event_ids: set[str]
) -> SignedOrderExecution | None:
    snapshot = ReconciliationSnapshot
    if session.get_bind().dialect.name == "postgresql":
        orders = (
            func.jsonb_array_elements(snapshot.orders_json.cast(JSONB)).table_valued(column("value", JSONB)).alias()
        )
        client = orders.c.value["client_order_id"].astext
        state = orders.c.value["status"].astext
        filled = orders.c.value["filled_quantity"].astext
    else:
        orders = func.json_each(snapshot.orders_json).table_valued("value").alias()
        client = func.json_extract(orders.c.value, "$.client_order_id")
        state = func.json_extract(orders.c.value, "$.status")
        filled = func.json_extract(orders.c.value, "$.filled_quantity")
    matching_order = (
        select(1)
        .select_from(orders)
        .where(
            client == command.native_client_order_id,
            state.in_(_TERMINAL_REPORTS[command.state]),
            filled == decimal_text(command.cumulative_filled),
        )
        .correlate(snapshot)
        .exists()
    )
    earliest = decision.evaluated_at_ns // _MILLISECOND_NS * _MILLISECOND_NS
    query = (
        select(snapshot)
        .options(
            load_only(
                snapshot.revision,
                snapshot.observed_at_ns,
                snapshot.evidence_digest,
                snapshot.orders_json,
                snapshot.executions_json,
            )
        )
        .where(
            snapshot.session_id == decision.session_id,
            snapshot.generation >= decision.account_generation,
            snapshot.revision > decision.reconciliation_revision,
            snapshot.observed_at_ns >= earliest,
            snapshot.complete == 1,
            snapshot.executions_json != "[]",
            matching_order,
        )
        .order_by(snapshot.revision)
    )
    with closing(session.scalars(query.execution_options(yield_per=8))) as candidates:
        for candidate in candidates:
            execution = _project(candidate, command, event_ids, earliest)
            if execution is not None:
                return execution
    return None


def _project(
    snapshot: ReconciliationSnapshot, command: CommandRecord, event_ids: set[str], earliest: int
) -> SignedOrderExecution | None:
    reports = _rows(snapshot.orders_json, command.native_client_order_id)
    expected = (command.command.symbol, command.command.side.value.upper())
    venues = {
        venue
        for report in reports
        if isinstance(venue := report.get("venue_order_id"), str)
        and (report.get("symbol"), report.get("side")) == expected
        and report.get("status") in _TERMINAL_REPORTS[command.state]
        and report.get("filled_quantity") == decimal_text(command.cumulative_filled)
        and signed_settlement_id(venue, command.state, command.cumulative_filled) in event_ids
    }
    if len(venues) != 1:
        return None
    (venue,) = venues
    fills: list[SignedFill] = []
    seen: set[str] = set()
    with localcontext(Context(prec=100)):
        for report in _rows(snapshot.executions_json, command.native_client_order_id):
            trade, timestamp = report.get("trade_id"), report.get("timestamp_ns")
            if (
                (report.get("symbol"), report.get("side")) != expected
                or report.get("venue_order_id") != venue
                or not isinstance(trade, str)
                or trade in seen
                or type(timestamp) is not int
                or timestamp < earliest
            ):
                return None
            try:
                identifier(trade, "trade ID")
                quantity = _amount(report.get("quantity"))
                price = _amount(report.get("price"))
            except ValueError:
                return None
            if quantity <= 0 or price <= 0:
                return None
            seen.add(trade)
            fee = None
            if report.get("fee_currency") == "USDT":
                try:
                    fee = _amount(report.get("fee_amount"))
                except ValueError:
                    pass
            fills.append(SignedFill(quantity, price, fee, trade))
        if sum((item.quantity for item in fills), Decimal(0)) != command.cumulative_filled:
            return None
    return SignedOrderExecution(
        command, snapshot.revision, snapshot.observed_at_ns, snapshot.evidence_digest, venue, tuple(fills)
    )


def _rows(document: str, client: str) -> list[dict[str, object]]:
    rows: object = json.loads(document)
    if not isinstance(rows, list):
        return []
    return [item for item in rows if isinstance(item, dict) and item.get("client_order_id") == client]


def _amount(value: object) -> Decimal:
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("invalid signed fill amount")
    try:
        amount = Decimal(value)
        decimal_text(amount.copy_abs())
    except (ValueError, InvalidOperation):
        raise ValueError("invalid signed fill amount") from None
    return amount
