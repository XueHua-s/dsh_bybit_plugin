"""Bounded order and execution projections from the owner-bound V5 reader."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal
from urllib.parse import unquote

from .bybit_preflight import ProviderUnavailable
from .bybit_report_reader import ReadResult

type HistoryKind = Literal["orders", "fills"]
type HistorySide = Literal["Buy", "Sell"]
type ClosedStatus = Literal["Filled", "Cancelled", "Rejected", "Deactivated"]
_OPEN = ("Created", "New", "PartiallyFilled", "Untriggered", "Triggered", "Active")
_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT\Z")
_LINEAR_SYMBOL = re.compile(r"[A-Z0-9]{1,32}(?:-[A-Z0-9]{1,12})?\Z")
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
_AMOUNT = re.compile(r"-?[0-9]{1,32}(?:\.[0-9]{1,24})?\Z")
_ENCODED_CURSOR = re.compile(r"[A-Za-z0-9%_+=:/.,~-]{1,1024}\Z")
_CURSOR = re.compile(r"[A-Za-z0-9_+=:/.,~-]{1,1024}\Z")
_CURRENCY = re.compile(r"[A-Z0-9]{1,24}\Z")
HISTORY_PAGE_SIZE = 25
DAY_MS = 86_400_000


@dataclass(frozen=True, slots=True)
class VenueOrder:
    order_id: str
    symbol: str
    side: HistorySide
    time_ms: int
    quantity: str
    price: str | None
    filled_quantity: str
    status: ClosedStatus


@dataclass(frozen=True, slots=True)
class VenueFill:
    order_id: str
    symbol: str
    side: HistorySide
    time_ms: int
    quantity: str
    price: str
    trade_id: str
    fee: str | None
    fee_currency: str | None


@dataclass(frozen=True, slots=True)
class VenuePage:
    rows: tuple[VenueOrder | VenueFill, ...]
    next_cursor: str | None


def _text(value: object, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise ProviderUnavailable("venue_history_field_invalid")
    return value


def _amount(value: object, *, signed: bool = False) -> str:
    amount = _text(value, _AMOUNT)
    if not signed and amount.startswith("-"):
        raise ProviderUnavailable("venue_history_amount_invalid")
    return amount


def _continuation(value: object) -> str | None:
    if value in ("", None):
        return None
    # Bybit can return an already escaped cursor. Decode once before the signed
    # reader canonicalizes the query so it signs the same bytes sent on the wire.
    try:
        decoded = unquote(_text(value, _ENCODED_CURSOR), encoding="ascii", errors="strict")
    except UnicodeDecodeError:
        raise ProviderUnavailable("venue_history_cursor_invalid") from None
    return _text(decoded, _CURSOR)


def _row(row: Mapping[str, object], kind: HistoryKind, start_ms: int, end_ms: int) -> VenueOrder | VenueFill | None:
    symbol = _text(row.get("symbol"), _LINEAR_SYMBOL)
    if _SYMBOL.fullmatch(symbol) is None:
        return None
    order_id = _text(row.get("orderId"), _ID)
    side = row.get("side")
    if not isinstance(side, str) or (side != "Buy" and side != "Sell"):
        raise ProviderUnavailable("venue_history_side_invalid")
    stamp = row.get("createdTime" if kind == "orders" else "execTime")
    if not isinstance(stamp, str) or not stamp.isascii() or not stamp.isdigit() or len(stamp) > 16:
        raise ProviderUnavailable("venue_history_time_invalid")
    time_ms = int(stamp)
    if not start_ms <= time_ms <= end_ms:
        raise ProviderUnavailable("venue_history_window_mismatch")
    if kind == "orders":
        status = row.get("orderStatus")
        if status in _OPEN:
            return None
        if not isinstance(status, str) or status not in ("Filled", "Cancelled", "Rejected", "Deactivated"):
            raise ProviderUnavailable("venue_history_status_invalid")
        raw_price = row.get("avgPrice") or row.get("price")
        price = None if raw_price in ("", None) else _amount(raw_price)
        return VenueOrder(
            order_id, symbol, side, time_ms, _amount(row.get("qty")), price, _amount(row.get("cumExecQty")), status
        )
    if row.get("execType") != "Trade":
        raise ProviderUnavailable("venue_history_execution_invalid")
    fee = row.get("execFee")
    currency = row.get("feeCurrency")
    return VenueFill(
        order_id,
        symbol,
        side,
        time_ms,
        _amount(row.get("execQty")),
        _amount(row.get("execPrice")),
        _text(row.get("execId"), _ID),
        None if fee in (None, "") else _amount(fee, signed=True),
        None if currency in (None, "") else _text(currency, _CURRENCY),
    )


def read_venue_page(read: ReadResult, kind: HistoryKind, start_ms: int, end_ms: int, cursor: str | None) -> VenuePage:
    if start_ms < 1 or end_ms <= start_ms or end_ms - start_ms > 7 * DAY_MS:
        raise ProviderUnavailable("venue_history_window_invalid")
    query = {
        "category": "linear",
        "settleCoin": "USDT",
        "startTime": str(start_ms),
        "endTime": str(end_ms),
        "limit": str(HISTORY_PAGE_SIZE),
    }
    if cursor is not None:
        query["cursor"] = _text(cursor, _CURSOR)
    path = "/v5/order/history" if kind == "orders" else "/v5/execution/list"
    if kind == "fills":
        query["execType"] = "Trade"
    response = read(path, query)
    raw_rows = response.get("list")
    if response.get("category") != "linear" or not isinstance(raw_rows, list) or len(raw_rows) > HISTORY_PAGE_SIZE:
        raise ProviderUnavailable("venue_history_page_invalid")
    rows: list[VenueOrder | VenueFill] = []
    identifiers: set[tuple[str, str]] = set()
    for item in raw_rows:
        if not isinstance(item, Mapping):
            raise ProviderUnavailable("venue_history_page_invalid")
        row = _row(item, kind, start_ms, end_ms)
        if row is None:
            continue
        identity = history_identity(row)
        if identity in identifiers:
            raise ProviderUnavailable("venue_history_duplicate")
        identifiers.add(identity)
        rows.append(row)
    return VenuePage(
        tuple(sorted(rows, key=lambda row: (-row.time_ms, history_identity(row)))),
        _continuation(response.get("nextPageCursor")),
    )


def history_identity(row: VenueOrder | VenueFill) -> tuple[str, str]:
    return row.order_id, row.trade_id if isinstance(row, VenueFill) else ""
