"""Secret-free command contracts; canonical forms are owned by this boundary."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Literal

CONDITIONAL_EXIT_TRIGGER_BASIS = "LastPrice"


class Environment(StrEnum):
    BACKTEST = "backtest"
    INTERNAL_PAPER = "internal_paper"
    DEMO = "demo"
    TESTNET = "testnet"
    MAINNET = "mainnet"


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


class OrderType(StrEnum):
    MARKET = "market"
    LIMIT = "limit"
    STOP_LIMIT = "stop_limit"
    LIMIT_IF_TOUCHED = "limit_if_touched"


class CommandState(StrEnum):
    ADMITTED = "admitted"
    READY = "ready"
    RISK_REJECTED = "risk_rejected"
    DISPATCHING = "dispatching"
    ACCEPTED = "accepted"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    RECONCILIATION_REQUIRED = "reconciliation_required"


class EmergencyState(StrEnum):
    """Durable account fence states; freeze precedes any cancel or close action."""

    RUNNING = "running"
    FREEZE_NEW = "freeze_new"
    CANCEL_OPEN = "cancel_open"
    REDUCE_ONLY = "reduce_only"
    CLOSE_POSITIONS = "close_positions"
    PROTECTED = "protected"


class RiskCode(StrEnum):
    APPROVED = "approved"
    ACCOUNT = "account"
    BALANCE = "balance"
    INSTRUMENT = "instrument"
    LIMIT = "limit"
    STALE_DATA = "stale_data"
    EMERGENCY_STOP = "emergency_stop"


def identifier(value: str, name: str) -> str:
    """Accept bounded opaque references, never raw credentials or untrusted prose."""
    if not isinstance(value, str) or re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value) is None:
        raise ValueError(f"invalid {name}")
    return value


def decimal_text(value: Decimal) -> str:
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0 or value > Decimal("1e30"):
        raise ValueError("quantity/price must be a finite nonnegative Decimal <= 1e30")
    # Avoid context-dependent Decimal.normalize rounding and unbounded fractional payloads.
    if value == 0:
        return "0"
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -18:
        raise ValueError("quantity/price supports at most 18 fractional places")
    return format(value, "f").rstrip("0").rstrip(".") if "." in format(value, "f") else format(value, "f")


def canonical(fields: dict[str, str | bool | None]) -> str:
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class OrderCommand:
    """A single immutable submit intention; account_ref is an internal non-secret alias."""

    environment: Environment
    account_ref: str
    request_id: str
    symbol: str
    side: Side
    order_type: OrderType
    quantity: Decimal
    limit_price: Decimal | None = None
    reduce_only: bool = False
    immediate_or_cancel: bool = False
    expected_position_quantity: Decimal | None = None
    trigger_price: Decimal | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.environment, Environment) or not isinstance(self.side, Side):
            raise TypeError("typed environment and side required")
        if not isinstance(self.order_type, OrderType) or type(self.reduce_only) is not bool:
            raise TypeError("typed order type and boolean reduce_only required")
        if type(self.immediate_or_cancel) is not bool or (
            self.immediate_or_cancel
            and (
                self.environment not in (Environment.DEMO, Environment.TESTNET, Environment.MAINNET)
                or self.order_type is not OrderType.LIMIT
            )
        ):
            raise ValueError("immediate-or-cancel requires a Bybit native limit order")
        for name in ("account_ref", "request_id", "symbol"):
            identifier(getattr(self, name), name)
        decimal_text(self.quantity)
        if self.quantity <= 0:
            raise ValueError("quantity must be positive")
        conditional = self.order_type in (OrderType.STOP_LIMIT, OrderType.LIMIT_IF_TOUCHED)
        if conditional:
            if (
                self.environment not in (Environment.DEMO, Environment.TESTNET, Environment.MAINNET)
                or self.expected_position_quantity is None
                or self.trigger_price is None
            ):
                raise ValueError("conditional orders require a scoped Bybit exit")
            decimal_text(self.trigger_price)
            if self.trigger_price <= 0:
                raise ValueError("conditional order requires a positive trigger")
        elif self.trigger_price is not None:
            raise ValueError("ordinary order cannot carry a trigger")
        if self.expected_position_quantity is not None:
            decimal_text(self.expected_position_quantity)
            if (
                not self.reduce_only
                or not (self.immediate_or_cancel or conditional)
                or self.quantity > self.expected_position_quantity
            ):
                raise ValueError("position exit requires a bounded reduce-only order")
        if self.order_type is OrderType.LIMIT or conditional:
            if self.limit_price is not None:
                decimal_text(self.limit_price)
            if self.limit_price is None or self.limit_price <= 0:
                raise ValueError("limit orders require a positive price")
        elif self.limit_price is not None:
            raise ValueError("market orders cannot contain a limit price")

    def canonical(self) -> str:
        payload: dict[str, str | bool | None] = {
            "schema": "order-command-v1",
            "environment": self.environment.value,
            "account_ref": self.account_ref,
            "request_id": self.request_id,
            "symbol": self.symbol,
            "side": self.side.value,
            "order_type": self.order_type.value,
            "quantity": decimal_text(self.quantity),
            "limit_price": None if self.limit_price is None else decimal_text(self.limit_price),
            "reduce_only": self.reduce_only,
        }
        if self.immediate_or_cancel:
            payload["immediate_or_cancel"] = True
        if self.expected_position_quantity is not None:
            payload["expected_position_quantity"] = decimal_text(self.expected_position_quantity)
        if self.trigger_price is not None:
            payload["trigger_price"] = decimal_text(self.trigger_price)
            payload["trigger_basis"] = CONDITIONAL_EXIT_TRIGGER_BASIS
            payload["trigger_direction"] = self.trigger_direction
        return canonical(payload)

    @property
    def trigger_direction(self) -> Literal["rise", "fall"] | None:
        if self.trigger_price is None:
            return None
        rises = (self.order_type is OrderType.STOP_LIMIT) == (self.side is Side.BUY)
        return "rise" if rises else "fall"

    @property
    def exit_mode(self) -> EmergencyState | None:
        if self.expected_position_quantity is None:
            return None
        return (
            EmergencyState.CLOSE_POSITIONS
            if self.quantity == self.expected_position_quantity
            else EmergencyState.REDUCE_ONLY
        )


def decode_order_command(document: str) -> OrderCommand:
    """Read the canonical order document, including older persisted orders."""
    payload: object = json.loads(document)
    if not isinstance(payload, dict):
        raise TypeError("corrupt stored command")

    def field(name: str) -> str:
        value: object = payload.get(name)
        if not isinstance(value, str):
            raise TypeError("corrupt stored command field")
        return value

    reduce_only: object = payload.get("reduce_only")
    immediate_or_cancel: object = payload.get("immediate_or_cancel", False)
    if not isinstance(reduce_only, bool) or not isinstance(immediate_or_cancel, bool):
        raise TypeError("corrupt stored command boolean")
    command = OrderCommand(
        Environment(field("environment")),
        field("account_ref"),
        field("request_id"),
        field("symbol"),
        Side(field("side")),
        OrderType(field("order_type")),
        Decimal(field("quantity")),
        None if payload.get("limit_price") is None else Decimal(field("limit_price")),
        reduce_only,
        immediate_or_cancel,
        None if payload.get("expected_position_quantity") is None else Decimal(field("expected_position_quantity")),
        None if payload.get("trigger_price") is None else Decimal(field("trigger_price")),
    )
    if command.trigger_price is not None:
        if (
            field("trigger_basis") != CONDITIONAL_EXIT_TRIGGER_BASIS
            or field("trigger_direction") != command.trigger_direction
        ):
            raise ValueError("corrupt stored conditional reference")
    elif "trigger_basis" in payload or "trigger_direction" in payload:
        raise ValueError("corrupt stored conditional reference")
    return command


@dataclass(frozen=True)
class CommandRecord:
    id: str
    command: OrderCommand
    fingerprint: str
    native_client_order_id: str
    state: CommandState
    cumulative_filled: Decimal
    version: int


@dataclass(frozen=True)
class AuditRecord:
    event_id: str
    state: CommandState
    cumulative_filled: Decimal
    decision_code: RiskCode | None
    version: int


class LedgerConflict(ValueError):
    """An idempotency key was reused for a different immutable payload."""


class InvalidTransition(ValueError):
    """State changed concurrently or the requested transition is forbidden."""
