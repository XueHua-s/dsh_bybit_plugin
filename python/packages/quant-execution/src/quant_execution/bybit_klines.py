"""Validate one fixed UTC window of completed Bybit Testnet linear candles."""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from .bybit_preflight import ProviderUnavailable

KLINE_PATH = "/v5/market/kline"
HOUR_MS = 3_600_000
WINDOW = 128
LINEAR_USDT = r"^[A-Z0-9]{1,24}USDT$"
_NUMBER = re.compile(r"[0-9]{1,24}(?:\.[0-9]{1,18})?\Z")


@dataclass(frozen=True, slots=True)
class ClosedCandle:
    start_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


@dataclass(frozen=True, slots=True)
class ClosedKlines:
    symbol: str
    end_ms: int
    candles: tuple[ClosedCandle, ...]
    digest: str


def closed_window_query(symbol: str, end_ms: int, *, count: int = WINDOW) -> dict[str, str]:
    if (
        not 1 <= count <= 1000
        or re.fullmatch(LINEAR_USDT, symbol) is None
        or end_ms <= count * HOUR_MS
        or end_ms % HOUR_MS
    ):
        raise ProviderUnavailable("strategy_kline_scope_invalid")
    return {
        "symbol": symbol,
        "category": "linear",
        "interval": "60",
        "start": str(end_ms - count * HOUR_MS),
        "end": str(end_ms - 1),
        "limit": str(count),
    }


def parse_closed_klines(result: Mapping[str, object], symbol: str, end_ms: int, *, count: int = WINDOW) -> ClosedKlines:
    rows = result.get("list")
    if (
        result.get("symbol") != symbol
        or result.get("category") != "linear"
        or not isinstance(rows, list)
        or len(rows) != count
    ):
        raise ProviderUnavailable("strategy_kline_window_incomplete")
    candles: list[ClosedCandle] = []
    canonical: list[list[str | int]] = []
    for timestamp, row in zip(range(end_ms - count * HOUR_MS, end_ms, HOUR_MS), reversed(rows), strict=True):
        if not isinstance(row, list) or len(row) != 7 or row[0] != str(timestamp):
            raise ProviderUnavailable("strategy_kline_window_unaligned")
        opened, high, low, closed, volume, _turnover = map(_amount, row[1:])
        if not 0 < low <= min(opened, closed) <= max(opened, closed) <= high:
            raise ProviderUnavailable("strategy_kline_ohlc_invalid")
        candles.append(ClosedCandle(timestamp, opened, high, low, closed, volume))
        canonical.append([timestamp, *(_decimal_text(value) for value in (opened, high, low, closed, volume))])
    wire = json.dumps(["bybit-testnet-linear-1h-v1", symbol, canonical], separators=(",", ":"))
    return ClosedKlines(symbol, end_ms, tuple(candles), hashlib.sha256(wire.encode("ascii")).hexdigest())


def _amount(value: object) -> Decimal:
    if not isinstance(value, str) or _NUMBER.fullmatch(value) is None:
        raise ProviderUnavailable("strategy_kline_numeric_invalid")
    return Decimal(value)


def _decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text
