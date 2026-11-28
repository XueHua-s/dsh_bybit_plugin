"""Maintain an atomic top-50 book for a single Bybit connection and symbol."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

from .market_wire import market_number, plausible_event_time, sequence, timestamp_ms

ORDER_BOOK_DEPTH = 50
Level = tuple[Decimal, Decimal]


class OrderBookDesynchronized(ConnectionError):
    """The public connection must obtain a new snapshot before serving depth."""


@dataclass(frozen=True, slots=True)
class OrderBookSnapshot:
    symbol: str
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]
    update_id: int
    sequence: int
    event_time_ms: int
    received_at: str


def _levels(value: object, *, delta: bool) -> dict[Decimal, Decimal]:
    if not isinstance(value, list) or len(value) > 2 * ORDER_BOOK_DEPTH:
        raise OrderBookDesynchronized("invalid order book side")
    levels: dict[Decimal, Decimal] = {}
    for row in value:
        if not isinstance(row, list) or len(row) != 2 or not all(isinstance(cell, str) for cell in row):
            raise OrderBookDesynchronized("invalid order book level")
        price = market_number(row[0])
        size = market_number(row[1], allow_zero=delta)
        if price is None or size is None or price in levels:
            raise OrderBookDesynchronized("invalid order book price or size")
        levels[price] = size
    return levels


def _side(previous: tuple[Level, ...], updates: dict[Decimal, Decimal], *, bids: bool) -> tuple[Level, ...]:
    levels = dict(previous)
    for price, size in updates.items():
        if size == 0:
            levels.pop(price, None)
        else:
            levels[price] = size
    return tuple(sorted(levels.items(), reverse=bids)[:ORDER_BOOK_DEPTH])


class BybitOrderBook:
    def __init__(self, symbol: str) -> None:
        self._symbol = symbol
        self.snapshot: OrderBookSnapshot | None = None

    def apply(self, frame: Mapping[str, object], *, received_at: datetime | None = None) -> None:
        kind = frame.get("type")
        raw_data = frame.get("data")
        event_time = timestamp_ms(frame.get("ts"))
        now = datetime.now(UTC) if received_at is None else received_at
        if (
            kind not in ("snapshot", "delta")
            or not isinstance(raw_data, dict)
            or event_time is None
            or not plausible_event_time(event_time, now)
        ):
            raise OrderBookDesynchronized("invalid order book frame")
        data = cast(Mapping[str, object], raw_data)
        update_id = sequence(data.get("u"))
        cross_sequence = sequence(data.get("seq"))
        if data.get("s") != self._symbol or update_id is None or cross_sequence is None:
            raise OrderBookDesynchronized("invalid order book identity or sequence")

        base = self.snapshot
        if kind == "delta":
            if update_id == 1:
                raise OrderBookDesynchronized("order book reset requires a snapshot")
            if base is None:
                return
            if update_id <= base.update_id and cross_sequence <= base.sequence:
                return
            if update_id != base.update_id + 1 or cross_sequence < base.sequence or event_time < base.event_time_ms:
                raise OrderBookDesynchronized("order book update gap or regression")
        else:
            # Bybit can publish a fresh snapshot with u=1 after its service restarts.
            if (
                base is not None
                and update_id != 1
                and (update_id < base.update_id or cross_sequence < base.sequence or event_time < base.event_time_ms)
            ):
                raise OrderBookDesynchronized("order book snapshot regression")
            base = None

        bids = _side(base.bids if base else (), _levels(data.get("b"), delta=kind == "delta"), bids=True)
        asks = _side(base.asks if base else (), _levels(data.get("a"), delta=kind == "delta"), bids=False)
        if bids and asks and bids[0][0] >= asks[0][0]:
            raise OrderBookDesynchronized("crossed order book")
        self.snapshot = OrderBookSnapshot(
            self._symbol, bids, asks, update_id, cross_sequence, event_time, now.isoformat()
        )
