"""Credential-free cash movements for a verified, signed wallet interval."""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from typing import Literal, cast

MovementKind = Literal["TRADE", "SETTLEMENT", "LIQUIDATION", "ADL", "TRANSFER_IN", "TRANSFER_OUT"]
TRANSFER_KINDS = frozenset(("TRANSFER_IN", "TRANSFER_OUT"))
POSITION_KINDS = frozenset(("TRADE", "SETTLEMENT", "LIQUIDATION", "ADL"))
_IDENTIFIER = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_FIELDS = frozenset(
    (
        "reference",
        "time_ms",
        "kind",
        "cash_flow",
        "funding",
        "fee",
        "symbol",
        "side",
        "quantity",
        "size_after",
        "price",
        "trade_id",
        "venue_order_id",
        "client_order_id",
    )
)


@dataclass(frozen=True, slots=True)
class CashMovement:
    reference: str
    time_ms: int
    kind: MovementKind
    cash_flow: Decimal
    funding: Decimal
    fee: Decimal
    symbol: str | None = None
    side: Literal["buy", "sell"] | None = None
    quantity: Decimal | None = None
    size_after: Decimal | None = None
    price: Decimal | None = None
    trade_id: str | None = None
    venue_order_id: str | None = None
    client_order_id: str | None = None

    @property
    def change(self) -> Decimal:
        return self.cash_flow + self.funding - self.fee

    def fields(self) -> dict[str, str | int | None]:
        return {
            "reference": self.reference,
            "time_ms": self.time_ms,
            "kind": self.kind,
            "cash_flow": format(self.cash_flow, "f"),
            "funding": format(self.funding, "f"),
            "fee": format(self.fee, "f"),
            "symbol": self.symbol,
            "side": self.side,
            "quantity": None if self.quantity is None else format(self.quantity, "f"),
            "size_after": None if self.size_after is None else format(self.size_after, "f"),
            "price": None if self.price is None else format(self.price, "f"),
            "trade_id": self.trade_id,
            "venue_order_id": self.venue_order_id,
            "client_order_id": self.client_order_id,
        }

    @classmethod
    def parse(cls, raw: object, amount: Callable[[object], Decimal]) -> "CashMovement":
        if not isinstance(raw, Mapping) or set(raw) != _FIELDS:
            raise ValueError("cash_movement_shape_invalid")
        key, time_ms, kind = raw["reference"], raw["time_ms"], raw["kind"]
        if (
            not isinstance(key, str)
            or _DIGEST.fullmatch(key) is None
            or type(time_ms) is not int
            or not isinstance(kind, str)
            or kind not in (TRANSFER_KINDS | POSITION_KINDS)
        ):
            raise ValueError("cash_movement_identity_invalid")
        cash, funding, fee = (amount(raw[field]) for field in ("cash_flow", "funding", "fee"))
        symbol, side = raw["symbol"], raw["side"]
        identity = tuple(_id(raw[field]) for field in ("trade_id", "venue_order_id", "client_order_id"))
        quantity, size, price = (
            None if raw[field] is None else amount(raw[field]) for field in ("quantity", "size_after", "price")
        )
        if kind in TRANSFER_KINDS:
            if any(value is not None for value in (symbol, side, quantity, size, price, *identity)) or funding or fee:
                raise ValueError("cash_movement_transfer_invalid")
            return cls(key, time_ms, cast(MovementKind, kind), cash, funding, fee)
        if (
            not isinstance(symbol, str)
            or _SYMBOL.fullmatch(symbol) is None
            or side not in ("buy", "sell")
            or quantity is None
            or quantity <= 0
            or size is None
            or price is None
            or price <= 0
        ):
            raise ValueError("cash_movement_position_invalid")
        if kind == "SETTLEMENT" and (
            cash or fee or size == 0 or quantity != size.copy_abs() or (size > 0) != (side == "buy")
        ):
            raise ValueError("cash_movement_funding_invalid")
        if kind == "TRADE" and (identity[0] is None or identity[1] is None or funding):
            raise ValueError("cash_movement_trade_invalid")
        return cls(
            key,
            time_ms,
            cast(MovementKind, kind),
            cash,
            funding,
            fee,
            symbol,
            cast(Literal["buy", "sell"], side),
            quantity,
            size,
            price,
            *identity,
        )


def _id(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise ValueError("cash_movement_reference_invalid")
    return value


def parse_cash_movements(
    raw: object,
    amount: Callable[[object], Decimal],
    from_ms: int,
    through_ms: int,
    transfers: Decimal,
    trading: Decimal,
) -> tuple[CashMovement, ...]:
    if not isinstance(raw, list) or len(raw) > 500:
        raise ValueError("cash_movement_list_invalid")
    rows = tuple(CashMovement.parse(item, amount) for item in raw)
    if len({row.reference for row in rows}) != len(rows) or any(
        not from_ms < row.time_ms <= through_ms for row in rows
    ):
        raise ValueError("cash_movement_window_invalid")
    with localcontext(Context(prec=100)):
        moved = sum((row.change for row in rows if row.kind in TRANSFER_KINDS), Decimal(0))
        adjusted = sum((row.change for row in rows if row.kind not in TRANSFER_KINDS), Decimal(0))
    if (moved, adjusted) != (transfers, trading):
        raise ValueError("cash_movement_balance_invalid")
    return tuple(sorted(rows, key=lambda row: (row.time_ms, row.reference)))
