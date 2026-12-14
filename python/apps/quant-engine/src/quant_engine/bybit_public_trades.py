"""Validate and retain a bounded window of one Bybit public trade connection."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, cast

from .market_wire import market_number, plausible_event_time, sequence, timestamp_ms

TRADE_WINDOW_LIMIT = 60
TRADE_WINDOW_SECONDS = 60
TRADE_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,64}$"
_MAX_BATCH = 1024


@dataclass(frozen=True, slots=True)
class PublicTrade:
    trade_id: str
    event_time_ms: int
    received_at_ms: int
    sequence: int
    taker_side: Literal["Buy", "Sell"]
    price: Decimal
    size: Decimal
    block_trade: bool
    rpi_trade: bool | None


@dataclass(frozen=True, slots=True)
class PublicTradeWindow:
    observing_since_ms: int
    truncated: bool
    trades: tuple[PublicTrade, ...]


def _trade(row: object, symbol: str, frame_time: int, received: int) -> PublicTrade:
    if not isinstance(row, dict):
        raise ConnectionError("invalid public trade row")
    row = cast(Mapping[str, object], row)
    trade_id, side = row.get("i"), row.get("S")
    matched, cross_sequence = timestamp_ms(row.get("T")), sequence(row.get("seq"))
    raw_price, raw_size = row.get("p"), row.get("v")
    price = market_number(raw_price) if isinstance(raw_price, str) else None
    size = market_number(raw_size) if isinstance(raw_size, str) else None
    block, rpi = row.get("BT"), row.get("RPI")
    if (
        row.get("s") != symbol
        or not isinstance(trade_id, str)
        or re.fullmatch(TRADE_ID_PATTERN, trade_id) is None
        or side not in ("Buy", "Sell")
        or matched is None
        or matched > frame_time
        or cross_sequence is None
        or price is None
        or size is None
        or type(block) is not bool
        or ("RPI" in row and type(rpi) is not bool)
    ):
        raise ConnectionError("invalid public trade fields")
    return PublicTrade(
        trade_id,
        matched,
        received,
        cross_sequence,
        "Buy" if side == "Buy" else "Sell",
        price,
        size,
        block,
        rpi if isinstance(rpi, bool) else None,
    )


def parse_public_trade_batch(
    frame: Mapping[str, object], symbol: str, received_at: datetime
) -> tuple[PublicTrade, ...]:
    matched = timestamp_ms(frame.get("ts"))
    data = frame.get("data")
    if (
        frame.get("type") != "snapshot"
        or matched is None
        or not plausible_event_time(matched, received_at)
        or not isinstance(data, list)
        or not 1 <= len(data) <= _MAX_BATCH
    ):
        raise ConnectionError("invalid public trade batch")
    received = int(received_at.timestamp() * 1000)
    return tuple(_trade(row, symbol, matched, received) for row in data)


class BybitPublicTrades:
    """Observe only trades from an acknowledged current subscription."""

    def __init__(self, symbols: Sequence[str]) -> None:
        self._symbols = {f"publicTrade.{symbol}": symbol for symbol in symbols}
        self._windows: dict[str, dict[str, PublicTrade]] = {symbol: {} for symbol in symbols}
        self._overflow_at_ms: dict[str, int] = {}
        self._started_ms: int | None = None

    @property
    def topics(self) -> tuple[str, ...]:
        return tuple(self._symbols)

    @property
    def ready(self) -> bool:
        return self._started_ms is not None

    def acknowledge(self) -> None:
        if self._started_ms is None:
            self._started_ms = int(datetime.now(UTC).timestamp() * 1000)

    def consume(self, topic: object, frame: Mapping[str, object]) -> bool:
        if not isinstance(topic, str) or (symbol := self._symbols.get(topic)) is None:
            return False
        if not self.ready:
            return True
        now = datetime.now(UTC)
        received = int(now.timestamp() * 1000)
        merged = dict(self._windows[symbol])
        earliest = received - TRADE_WINDOW_SECONDS * 1000
        for trade in parse_public_trade_batch(frame, symbol, now):
            if trade.event_time_ms < earliest:
                continue
            known = merged.get(trade.trade_id)
            if known is None:
                merged[trade.trade_id] = trade
            elif replace(trade, received_at_ms=known.received_at_ms) != known:
                raise ConnectionError("conflicting public trade identity")

        # Publish only after checking every row in this batch. Distinct trade IDs can share a cross sequence.
        current = sorted(
            (trade for trade in merged.values() if trade.event_time_ms >= earliest),
            key=lambda trade: (trade.event_time_ms, trade.sequence, trade.trade_id),
            reverse=True,
        )
        if len(current) > TRADE_WINDOW_LIMIT:
            self._overflow_at_ms[symbol] = max(
                self._overflow_at_ms.get(symbol, 0), current[TRADE_WINDOW_LIMIT].event_time_ms
            )
        self._windows[symbol] = {trade.trade_id: trade for trade in current[:TRADE_WINDOW_LIMIT]}
        return True

    def window(self, symbol: str) -> PublicTradeWindow | None:
        window = self._windows.get(symbol)
        if window is None or self._started_ms is None:
            return None
        earliest = int(datetime.now(UTC).timestamp() * 1000) - TRADE_WINDOW_SECONDS * 1000
        return PublicTradeWindow(
            self._started_ms,
            self._overflow_at_ms.get(symbol, 0) >= earliest,
            tuple(trade for trade in window.values() if trade.event_time_ms >= earliest),
        )
