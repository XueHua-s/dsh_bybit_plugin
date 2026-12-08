"""Derive durable facts that an operator can review across reconciliation heartbeats."""

import json
from collections.abc import Mapping
from decimal import Decimal
from time import time_ns

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from .commands import decimal_text, fingerprint
from .equity_history import EquitySample, equity_amount
from .mainnet_authorization_models import MainnetAuthorizationEvent, MainnetDispatchBinding, MainnetExitDispatch
from .models import AccountSession, ExecutionCommand, ReconciliationSnapshot
from .native_recovery import session_commands
from .order_report import TERMINAL_ORDER_STATES, WORKING_ORDER_STATES
from .reconciliation_contracts import encode_reconciliation_json

MAINNET_EVIDENCE_MAX_AGE_NS = 30_000_000_000
_POSITION_FIELDS = ("symbol", "side", "quantity", "average_entry_price", "leverage", "position_index")


def _object(value: object) -> Mapping[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise ValueError("Mainnet evidence object is unavailable")
    return value


def _rows(value: object) -> list[Mapping[str, object]]:
    if not isinstance(value, (tuple, list)):
        raise TypeError("Mainnet evidence rows are unavailable")
    return [_object(row) for row in value]


def _ordered(rows: object) -> list[str]:
    return sorted(encode_reconciliation_json(row, "Mainnet approval evidence") for row in _rows(rows))


def _positions(value: object) -> list[dict[str, object]]:
    return [
        {key: row.get(key) for key in _POSITION_FIELDS}
        for row in _rows(value)
        if equity_amount(row.get("quantity")) != 0
    ]


def approval_facts_digest(wallet: object, positions: object, orders: object, executions: object) -> str | None:
    """Return None when account capital or the position anchor cannot support approval."""
    try:
        cash = EquitySample.parse(_object(wallet).get("performance_sample")).cash
        fields = {
            "cash_usdt": decimal_text(cash),
            "positions": _ordered(_positions(positions)),
            # The order update identity includes Bybit's update time. A venue amendment is material.
            "orders": _ordered(orders),
            "executions": _ordered(executions),
        }
        return fingerprint(encode_reconciliation_json(fields, "Mainnet approval evidence"))
    except (TypeError, ValueError):
        return None


def check_approval_risk(
    wallet_json: str,
    positions_json: str,
    orders_json: str,
    symbols: tuple[str, ...],
    minimum_margin: Decimal,
) -> None:
    """Check the latest reconciled USDT collateral and existing exposure scope."""
    wallet = _object(json.loads(wallet_json))
    equity = equity_amount(wallet.get("risk_equity_usdt"))
    margin = equity_amount(wallet.get("risk_available_margin_usdt"))
    if not minimum_margin <= margin <= equity:
        raise ValueError("Mainnet approval collateral is insufficient")
    positions = _positions(json.loads(positions_json))
    working = [order for order in _rows(json.loads(orders_json)) if order.get("status") in WORKING_ORDER_STATES]
    if any(row.get("symbol") not in symbols for row in (*positions, *working)):
        raise ValueError("Mainnet approval exposure is outside policy")


def mainnet_managed_commands(account: AccountSession) -> Select[ExecutionCommand]:
    entry = select(MainnetDispatchBinding.command_id).where(MainnetDispatchBinding.command_id == ExecutionCommand.id)
    exit_order = select(MainnetExitDispatch.command_id).where(MainnetExitDispatch.command_id == ExecutionCommand.id)
    return session_commands(account).where(entry.exists() | exit_order.exists())


def unmanaged_order_count(session: Session, account: AccountSession, snapshot: ReconciliationSnapshot) -> int:
    working = [
        order.get("client_order_id")
        for order in _rows(json.loads(snapshot.orders_json))
        if order.get("status") not in TERMINAL_ORDER_STATES
    ]
    if not working:
        return 0
    known = set(
        session.scalars(
            mainnet_managed_commands(account)
            .where(ExecutionCommand.native_client_order_id.in_({value for value in working if isinstance(value, str)}))
            .with_only_columns(ExecutionCommand.native_client_order_id)
        )
    )
    return sum(client_id not in known for client_id in working)


def fence_unmanaged_orders(session: Session, account: AccountSession, snapshot: ReconciliationSnapshot) -> None:
    if not unmanaged_order_count(session, account, snapshot):
        return
    latest = session.scalar(
        select(MainnetAuthorizationEvent.kind)
        .where(
            MainnetAuthorizationEvent.session_id == account.id,
            MainnetAuthorizationEvent.generation == account.generation,
            MainnetAuthorizationEvent.kind.in_(("grant", "revoke", "invalidate")),
        )
        .order_by(MainnetAuthorizationEvent.sequence.desc())
        .limit(1)
    )
    if latest == "grant":
        invalidate_mainnet_authority(session, account, snapshot.revision)


def invalidate_mainnet_authority(session: Session, account: AccountSession, revision: int) -> None:
    """Fence any approval from before a gap or protection change in the account transaction."""
    latest = session.scalar(
        select(MainnetAuthorizationEvent)
        .where(MainnetAuthorizationEvent.session_id == account.id)
        .order_by(MainnetAuthorizationEvent.sequence.desc())
        .limit(1)
    )
    if (
        latest is not None
        and latest.generation == account.generation
        and latest.kind == "invalidate"
        and latest.reconciliation_revision == revision
    ):
        return
    session.add(
        MainnetAuthorizationEvent(
            session_id=account.id,
            generation=account.generation,
            kind="invalidate",
            reconciliation_revision=revision,
            occurred_at_ns=time_ns(),
        )
    )
