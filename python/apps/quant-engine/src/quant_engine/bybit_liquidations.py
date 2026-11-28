"""Bounded, connection-local observations of the public all-liquidation feed."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, cast

from .market_wire import market_number, plausible_event_time, timestamp_ms

LIQUIDATION_WINDOW_LIMIT = 60
_PREFIX = "allLiquidation."


@dataclass(frozen=True, slots=True)
class Liquidation:
    event_time_ms: int
    received_at_ms: int
    position_side: Literal["Buy", "Sell"]
    bankruptcy_price: Decimal
    executed_size: Decimal


@dataclass(frozen=True, slots=True)
class LiquidationWindow:
    observing_since_ms: int
    truncated: bool
    events: tuple[Liquidation, ...]


def _event(value: object, symbol: str, now: datetime, received_at_ms: int) -> Liquidation:
    if not isinstance(value, dict):
        raise ConnectionError("invalid public liquidation row")
    row = cast(Mapping[str, object], value)
    side = row.get("S")
    time = timestamp_ms(row.get("T"))
    price_text = row.get("p")
    size_text = row.get("v")
    price = market_number(price_text) if isinstance(price_text, str) else None
    size = market_number(size_text) if isinstance(size_text, str) else None
    if (
        row.get("s") != symbol
        or (side != "Buy" and side != "Sell")
        or time is None
        or not plausible_event_time(time, now)
        or price is None
        or size is None
    ):
        raise ConnectionError("invalid public liquidation fields")
    return Liquidation(time, received_at_ms, "Buy" if side == "Buy" else "Sell", price, size)


class BybitLiquidations:
    """Acknowledge one subscription and publish only observations from that connection."""

    def __init__(self, symbols: Sequence[str]) -> None:
        self._symbols = {f"{_PREFIX}{symbol}": symbol for symbol in symbols}
        self._events = {symbol: deque[Liquidation](maxlen=LIQUIDATION_WINDOW_LIMIT) for symbol in symbols}
        self._truncated: set[str] = set()
        self._observing_since_ms: int | None = None

    @property
    def topics(self) -> tuple[str, ...]:
        return tuple(self._symbols)

    @property
    def ready(self) -> bool:
        return self._observing_since_ms is not None

    def acknowledge(self) -> None:
        if self._observing_since_ms is None:
            self._observing_since_ms = int(datetime.now(UTC).timestamp() * 1000)

    def consume(self, topic: object, frame: Mapping[str, object]) -> bool:
        if not isinstance(topic, str) or (symbol := self._symbols.get(topic)) is None:
            return False
        if not self.ready:
            return True

        now = datetime.now(UTC)
        batch_time = timestamp_ms(frame.get("ts"))
        data = frame.get("data")
        if (
            frame.get("type") != "snapshot"
            or batch_time is None
            or not plausible_event_time(batch_time, now)
            or not isinstance(data, list)
        ):
            raise ConnectionError("invalid public liquidation batch")

        received_at_ms = int(now.timestamp() * 1000)
        # Check the entire wire batch before publishing. Only its newest rows can enter the window.
        events = deque((_event(row, symbol, now, received_at_ms) for row in data), maxlen=LIQUIDATION_WINDOW_LIMIT)
        window = self._events[symbol]
        if len(window) + len(data) > LIQUIDATION_WINDOW_LIMIT:
            self._truncated.add(symbol)
        window.extend(events)
        return True

    def window(self, symbol: str) -> LiquidationWindow | None:
        begin = self._observing_since_ms
        events = self._events.get(symbol)
        if begin is None or events is None:
            return None
        return LiquidationWindow(begin, symbol in self._truncated, tuple(reversed(events)))
