"""Secret-free account snapshots from the existing owner projections."""

from decimal import Decimal
from time import time_ns
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from quant_data.admission_contracts import SessionSnapshot
from quant_data.commands import CommandRecord, decimal_text
from quant_data.order_report import TERMINAL_ORDER_STATES, TRIGGER_FIELDS, StopOrderKind, TriggerBasis, TriggerDirection
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_history import FILL_HISTORY_LIMIT
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.paper_models import PaperSnapshot

from .bybit_operator_frame import require_object
from .paper_api_models import Opaque, SymbolText

_Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Value = Annotated[str, Field(pattern=r"^-?[0-9]{1,31}(?:\.[0-9]{1,18})?$")]
_Quantity = Annotated[str, Field(pattern=r"^[0-9]{1,31}(?:\.[0-9]{1,18})?$")]
type VenueSide = Literal["buy", "sell"]
type BookState = Literal["pending", "open", "partial", "conditional"]
_MILLISECOND = 1_000_000
_MAX_ROWS = 128


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TradingPosition(_Contract):
    symbol: SymbolText
    side: VenueSide
    quantity: _Quantity
    average_entry_price: _Quantity | None
    mark_price: _Quantity | None
    position_index: Literal[0, 1, 2] | None
    take_profit: _Quantity | None = None
    stop_loss: _Quantity | None = None


class TradingOrder(_Contract):
    order_id: Opaque
    symbol: SymbolText
    side: VenueSide
    state: BookState
    quantity: _Quantity
    filled_quantity: _Quantity
    limit_price: _Quantity | None
    reduce_only: bool | None
    stop_order_type: StopOrderKind | None = Field(default=None, exclude_if=lambda value: value is None)
    trigger_price: _Quantity | None = Field(default=None, exclude_if=lambda value: value is None)
    trigger_basis: TriggerBasis | None = Field(default=None, exclude_if=lambda value: value is None)
    trigger_direction: TriggerDirection | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def open_quantity(self) -> Self:
        if Decimal(self.quantity) <= Decimal(self.filled_quantity):
            raise ValueError("trading_order_has_no_remaining_quantity")
        return self


class TradingFill(_Contract):
    trade_id: Opaque
    order_id: Opaque
    symbol: SymbolText
    side: VenueSide
    quantity: _Quantity
    price: _Quantity
    filled_at_ms: _Counter


class TradingBalances(_Contract):
    equity_usdt: _Value | None
    available_usdt: _Value | None
    ledger_balance_usdt: _Value | None
    realized_pnl_usdt: _Value | None
    unrealized_pnl_usdt: _Value | None
    account_equity_usd: _Value | None = None


class _BookFacts(TradingBalances):
    session_id: Opaque
    generation: _Counter
    capture_time_ms: _Counter
    positions: Annotated[list[TradingPosition], Field(max_length=_MAX_ROWS)]
    orders: Annotated[list[TradingOrder], Field(max_length=_MAX_ROWS)]
    recent_fills: Annotated[list[TradingFill], Field(max_length=FILL_HISTORY_LIMIT)] | None = None

    @model_validator(mode="after")
    def unique_observations(self) -> Self:
        identities = {(row.symbol, row.position_index, row.side) for row in self.positions}
        if len(identities) != len(self.positions) or len({row.order_id for row in self.orders}) != len(self.orders):
            raise ValueError("trading_book_duplicate_identity")
        fills = self.recent_fills
        if fills is not None and (
            len({(row.order_id, row.trade_id) for row in fills}) != len(fills)
            or any(row.filled_at_ms > self.capture_time_ms for row in fills)
        ):
            raise ValueError("trading_book_invalid_fills")
        return self

    def _check_valuation_clock(self, valuation_time_ms: int | None) -> None:
        if valuation_time_ms is not None and valuation_time_ms > self.capture_time_ms:
            raise ValueError("trading_book_clock_invalid")


class TradingBook(_BookFacts):
    environment: Literal["internal_paper", "testnet"]
    source: Literal["paper_native", "paper_durable", "testnet_reconciliation"]
    protected: bool
    valuation_time_ms: _Counter | None
    reconciliation_revision: _Counter | None

    @model_validator(mode="after")
    def same_scope(self) -> Self:
        self._check_valuation_clock(self.valuation_time_ms)
        if self.environment == "testnet":
            if (
                self.source != "testnet_reconciliation"
                or not self.reconciliation_revision
                or self.valuation_time_ms is None
            ):
                raise ValueError("trading_book_scope_invalid")
        elif self.source == "testnet_reconciliation" or self.reconciliation_revision is not None:
            raise ValueError("trading_book_scope_invalid")
        if self.source == "paper_durable" and any(
            value is not None
            for value in (self.valuation_time_ms, self.equity_usdt, self.available_usdt, self.unrealized_pnl_usdt)
        ):
            raise ValueError("trading_book_durable_valuation_invalid")
        return self


class DemoTradingBook(_BookFacts):
    environment: Literal["demo"] = "demo"
    source: Literal["demo_reconciliation"] = "demo_reconciliation"
    protected: Literal[True] = True
    valuation_time_ms: _Counter
    reconciliation_revision: Annotated[int, Field(gt=0, le=2**53 - 1)]

    @model_validator(mode="after")
    def valid_clock(self) -> Self:
        self._check_valuation_clock(self.valuation_time_ms)
        return self


class MainnetTradingBook(_BookFacts):
    environment: Literal["mainnet"]
    source: Literal["mainnet_reconciliation"]
    protected: bool
    reconciliation_complete: bool
    valuation_time_ms: _Counter
    reconciliation_revision: Annotated[int, Field(gt=0, le=2**53 - 1)]

    @model_validator(mode="after")
    def valid_clock(self) -> Self:
        self._check_valuation_clock(self.valuation_time_ms)
        if not self.protected and not self.reconciliation_complete:
            raise ValueError("unprotected book requires complete reconciliation")
        return self


def _signed(value: Decimal) -> str:
    return ("-" if value < 0 else "") + decimal_text(value.copy_abs())


def _rows(value: object) -> list[object]:
    if not isinstance(value, (list, tuple)) or len(value) > 512:
        raise ValueError("trading_book_rows_invalid")
    return list(value)


_ACTIVE_ORDERS: dict[str, BookState] = {
    "NEW": "open",
    "ACCEPTED": "open",
    "PARTIALLYFILLED": "partial",
    "PARTIALLY_FILLED": "partial",
    "UNTRIGGERED": "conditional",
    "TRIGGERED": "open",
    "CREATED": "pending",
    "ACTIVE": "open",
}
_TERMINAL_ORDERS = TERMINAL_ORDER_STATES | {"PARTIALLYFILLEDCANCELED", "PARTIALLYFILLEDCANCELLED"}


def _side(value: object) -> VenueSide:
    if value in ("BUY", "Buy", "buy"):
        return "buy"
    if value in ("SELL", "Sell", "sell"):
        return "sell"
    raise ValueError("trading_book_side_invalid")


def _reconciled_book_fields(snapshot: ReconciliationRecord, fills: tuple[object, ...] | None) -> dict[str, object]:
    positions: list[TradingPosition] = []
    for value in _rows(snapshot.positions):
        row = require_object(value)
        positions.append(
            TradingPosition.model_validate(
                {
                    "symbol": row["symbol"],
                    "side": _side(row["side"]),
                    "quantity": row["quantity"],
                    "average_entry_price": row["average_entry_price"],
                    "mark_price": row.get("mark_price"),
                    "position_index": row.get("position_index"),
                    "take_profit": row.get("take_profit"),
                    "stop_loss": row.get("stop_loss"),
                }
            )
        )
    orders: list[TradingOrder] = []
    for value in _rows(snapshot.orders):
        row = require_object(value)
        status = str(row["status"]).upper()
        if status in _TERMINAL_ORDERS:
            continue
        orders.append(
            TradingOrder.model_validate(
                {
                    "order_id": row["venue_order_id"],
                    "symbol": row["symbol"],
                    "side": _side(row["side"]),
                    "state": _ACTIVE_ORDERS[status],
                    "quantity": row["quantity"],
                    "filled_quantity": row["filled_quantity"],
                    "limit_price": row.get("limit_price"),
                    "reduce_only": row.get("reduce_only"),
                    **{field: row[field] for field in TRIGGER_FIELDS if field in row},
                }
            )
        )
    wallet = require_object(snapshot.wallet)
    display = require_object(wallet.get("display_usdt", {}))
    return {
        "session_id": snapshot.session_id,
        "generation": snapshot.generation,
        "capture_time_ms": time_ns() // _MILLISECOND,
        "valuation_time_ms": snapshot.observed_at_ns // _MILLISECOND,
        "reconciliation_revision": snapshot.revision,
        "equity_usdt": wallet.get("risk_equity_usdt"),
        "available_usdt": wallet.get("risk_available_margin_usdt"),
        "account_equity_usd": wallet.get("total_equity_usd"),
        "ledger_balance_usdt": display.get("wallet_balance_usdt"),
        "realized_pnl_usdt": display.get("cumulative_realized_pnl_usdt"),
        "unrealized_pnl_usdt": display.get("unrealized_pnl_usdt"),
        "positions": positions,
        "orders": orders,
        "recent_fills": None if fills is None else [_trading_fill(require_object(item)) for item in fills],
    }


def _trading_fill(row: dict[str, object]) -> TradingFill:
    timestamp = row.get("timestamp_ns")
    if type(timestamp) is not int:
        raise ValueError("trading_fill_timestamp_invalid")
    return TradingFill.model_validate(
        {
            "trade_id": row.get("trade_id"),
            "order_id": row.get("venue_order_id"),
            "symbol": row.get("symbol"),
            "side": _side(row.get("side")),
            "quantity": row.get("quantity"),
            "price": row.get("price"),
            "filled_at_ms": timestamp // _MILLISECOND,
        }
    )


def testnet_book(snapshot: ReconciliationRecord, protected: bool, fills: tuple[object, ...]) -> TradingBook:
    if snapshot.environment is not ReconciliationEnvironment.TESTNET:
        raise ValueError("trading_book_scope_invalid")
    return TradingBook.model_validate(
        {
            "environment": "testnet",
            "source": "testnet_reconciliation",
            "protected": protected,
            **_reconciled_book_fields(snapshot, fills),
        }
    )


def demo_book(snapshot: ReconciliationRecord, fills: tuple[object, ...] | None = None) -> DemoTradingBook:
    if snapshot.environment is not ReconciliationEnvironment.DEMO or not snapshot.complete:
        raise ValueError("trading_book_scope_invalid")
    return DemoTradingBook.model_validate(_reconciled_book_fields(snapshot, fills))


def mainnet_book(
    snapshot: ReconciliationRecord, fills: tuple[object, ...] | None, *, protected: bool
) -> MainnetTradingBook:
    if snapshot.environment is not ReconciliationEnvironment.MAINNET:
        raise ValueError("trading_book_scope_invalid")
    return MainnetTradingBook.model_validate(
        {
            "environment": "mainnet",
            "source": "mainnet_reconciliation",
            "protected": protected,
            "reconciliation_complete": snapshot.complete,
            **_reconciled_book_fields(snapshot, fills),
        }
    )


def paper_book(
    durable: SessionSnapshot, native: PaperSnapshot | None, commands: tuple[CommandRecord, ...], capture_ms: int
) -> TradingBook:
    positions: list[TradingPosition] = []
    for row in durable.positions:
        if row.quantity:
            positions.append(
                TradingPosition(
                    symbol=row.symbol,
                    side="sell" if row.quantity < 0 else "buy",
                    quantity=decimal_text(row.quantity.copy_abs()),
                    average_entry_price=decimal_text(row.average_entry_price) if row.average_entry_price else None,
                    mark_price=None,
                    position_index=None,
                )
            )
    orders = [
        TradingOrder(
            order_id=row.native_client_order_id,
            symbol=row.command.symbol,
            side=_side(row.command.side.value),
            state=_ACTIVE_ORDERS.get(row.state.value.upper(), "pending"),
            quantity=decimal_text(row.command.quantity),
            filled_quantity=decimal_text(row.cumulative_filled),
            limit_price=None if row.command.limit_price is None else decimal_text(row.command.limit_price),
            reduce_only=row.command.reduce_only,
        )
        for row in commands
    ]
    return TradingBook(
        environment="internal_paper",
        session_id=durable.session_id,
        generation=durable.generation,
        capture_time_ms=capture_ms,
        valuation_time_ms=None if native is None else native.market_timestamp_ns // _MILLISECOND,
        reconciliation_revision=None,
        source="paper_durable" if native is None else "paper_native",
        protected=durable.protected,
        equity_usdt=None if native is None else _signed(native.equity),
        available_usdt=None if native is None else _signed(native.available_equity),
        ledger_balance_usdt=_signed(durable.balance),
        realized_pnl_usdt=_signed(durable.realized_pnl),
        unrealized_pnl_usdt=None if native is None else _signed(native.unrealized_pnl),
        positions=positions,
        orders=orders,
    )
