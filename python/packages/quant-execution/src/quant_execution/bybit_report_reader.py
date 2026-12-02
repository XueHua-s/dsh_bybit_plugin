"""Bounded V5 report collection for the signed Testnet read provider."""

import json
import re
from collections.abc import Callable, Collection, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256

from quant_data.equity_history import EquitySample
from quant_data.order_report import STOP_ORDER_KINDS, TRIGGER_BASES

from .bybit_execution_fee import reported_execution_fee
from .bybit_preflight import ProviderUnavailable
from .bybit_wallet import wallet_amounts

ReadResult = Callable[[str, Mapping[str, str]], Mapping[str, object]]
_MAX_REPORT_PAGES = 10
_MAX_TRACKED_ORDERS = 32
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT\Z")


def parse_v5_result(body: bytes) -> Mapping[str, object]:
    """Validate the shared envelope before applying endpoint-specific rules."""
    try:
        document = json.loads(body.decode("utf-8"), parse_float=Decimal)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProviderUnavailable("response_invalid") from None
    if not isinstance(document, Mapping) or type(document.get("retCode")) is not int or document["retCode"] != 0:
        raise ProviderUnavailable("exchange_read_rejected")
    result = document.get("result")
    if not isinstance(result, Mapping):
        raise ProviderUnavailable("response_result_invalid")
    return result


@dataclass(frozen=True)
class AccountReports:
    wallet: dict[str, object]
    positions: tuple[dict[str, object], ...]
    orders: tuple[dict[str, object], ...]
    executions: tuple[dict[str, object], ...]
    orders_complete: bool


def report_rows(read: ReadResult, path: str, params: Mapping[str, str]) -> Iterator[Mapping[str, object]]:
    seen: set[str] = set()
    request = dict(params)
    for _ in range(_MAX_REPORT_PAGES):
        result = read(path, request)
        rows = result.get("list")
        if not isinstance(rows, list) or any(not isinstance(row, Mapping) for row in rows):
            raise ProviderUnavailable("report_result_invalid")
        yield from rows
        cursor = result.get("nextPageCursor")
        if cursor in (None, ""):
            return
        if not isinstance(cursor, str) or len(cursor) > 2048 or cursor in seen:
            raise ProviderUnavailable("pagination_invalid")
        seen.add(cursor)
        request["cursor"] = cursor
    raise ProviderUnavailable("pagination_limit")


def collect_account_reports(
    read: ReadResult, expected_client_ids: Collection[str], clock_ms: Callable[[], int]
) -> AccountReports:
    if isinstance(expected_client_ids, (str, bytes)) or len(expected_client_ids) > _MAX_TRACKED_ORDERS:
        raise ProviderUnavailable("report_order_scope_invalid")
    expected = {_id(client) for client in expected_client_ids}
    scope = {"category": "linear", "settleCoin": "USDT"}
    with ThreadPoolExecutor(max_workers=4) as pool:
        wallet = pool.submit(_wallet, read, clock_ms)
        positions = pool.submit(_positions, read, scope, clock_ms)
        orders = [_reconciled_order(row) for row in report_rows(read, "/v5/order/realtime", {**scope, "openOnly": "0"})]
        open_by_client = {row["client_order_id"]: row for row in orders if row["client_order_id"] in expected}
        if len(open_by_client) != sum(row["client_order_id"] in expected for row in orders):
            raise ProviderUnavailable("duplicate_open_order")
        tracked = pool.map(lambda client: _tracked_order(read, client, open_by_client.get(client)), sorted(expected))
        executions: list[dict[str, object]] = []
        orders_complete = True
        for report, fills in tracked:
            if report is None:
                orders_complete = False
                continue
            if report["client_order_id"] not in open_by_client:
                orders.append(report)
            executions.extend(fills)
        return AccountReports(wallet.result(), positions.result(), tuple(orders), tuple(executions), orders_complete)


def _wallet(read: ReadResult, clock_ms: Callable[[], int]) -> dict[str, object]:
    wallet_rows = tuple(report_rows(read, "/v5/account/wallet-balance", {"accountType": "UNIFIED"}))
    if len(wallet_rows) != 1:
        raise ProviderUnavailable("wallet_result_invalid")
    amounts = wallet_amounts(wallet_rows[0])
    observed_at_ms = clock_ms()
    wallet: dict[str, object] = {
        "account_type": "UNIFIED",
        "total_equity_usd": format(amounts.equity_usd, "f"),
        "available_margin_usd": format(amounts.available_usd, "f"),
        "observed_at_ns": observed_at_ms * 1_000_000,
    }
    if amounts.capital_usdt is not None:
        wallet["risk_equity_usdt"], wallet["risk_available_margin_usdt"] = amounts.capital_usdt
    if amounts.performance_usdt is not None:
        cash, equity = amounts.performance_usdt
        wallet["performance_sample"] = EquitySample(observed_at_ms, cash, equity).fields()
    if amounts.display_usdt:
        wallet["display_usdt"] = amounts.display_usdt
    return wallet


def _positions(
    read: ReadResult, scope: Mapping[str, str], clock_ms: Callable[[], int]
) -> tuple[dict[str, object], ...]:
    return tuple(
        position
        for row in report_rows(read, "/v5/position/list", scope)
        if (position := _position(row, clock_ms() * 1_000_000)) is not None
    )


def _tracked_order(
    read: ReadResult, client: str, open_report: dict[str, object] | None
) -> tuple[dict[str, object] | None, list[dict[str, object]]]:
    report = open_report if open_report is not None else _lookup_order(read, client)
    if report is None:
        return None, []
    venue = _id(report["venue_order_id"])
    executions: list[dict[str, object]] = []
    for row in report_rows(read, "/v5/execution/list", {"category": "linear", "orderId": venue, "execType": "Trade"}):
        if row.get("execType") != "Trade" or _id(row.get("orderId")) != venue or row.get("orderLinkId") != client:
            raise ProviderUnavailable("execution_order_scope_mismatch")
        facts = execution_report(row)
        fee = reported_execution_fee(row.get("execFee"), row.get("feeCurrency"))
        if fee is not None:
            facts["fee_amount"], facts["fee_currency"] = fee
        executions.append(facts)
    return report, executions


def _lookup_order(read: ReadResult, client: str) -> dict[str, object] | None:
    params = {"category": "linear", "orderLinkId": client}
    recent = tuple(report_rows(read, "/v5/order/realtime", params))
    reports = recent or tuple(report_rows(read, "/v5/order/history", params))
    if not reports:
        return None
    if len(reports) != 1 or reports[0].get("orderLinkId") != client:
        raise ProviderUnavailable("order_lookup_scope_mismatch")
    return _reconciled_order(reports[0])


def _reconciled_order(row: Mapping[str, object]) -> dict[str, object]:
    order = order_report(row)
    if row.get("orderType") == "Limit" and (price := _display_price(row.get("price"))) is not None:
        order["limit_price"] = price
    trigger_price = _display_price(row.get("triggerPrice"))
    kind, basis, direction = (row.get(field) for field in ("stopOrderType", "triggerBy", "triggerDirection"))
    is_known_kind = isinstance(kind, str) and kind in STOP_ORDER_KINDS
    has_direction = type(direction) is int and direction in (1, 2)
    if (
        trigger_price is not None
        or is_known_kind
        or has_direction
        or row.get("orderStatus") in ("Untriggered", "Triggered", "Deactivated")
    ):
        if trigger_price is not None:
            order["trigger_price"] = trigger_price
        if is_known_kind:
            order["stop_order_type"] = kind
        if isinstance(basis, str) and basis in TRIGGER_BASES:
            order["trigger_basis"] = basis
        if has_direction:
            order["trigger_direction"] = "rise" if direction == 1 else "fall"
    return order


def order_report(row: Mapping[str, object]) -> dict[str, object]:
    venue = _id(row.get("orderId"))
    status = _id(row.get("orderStatus"))
    timestamp = _unix_ms(row.get("updatedTime"))
    client = row.get("orderLinkId")
    filled = _number(row.get("cumExecQty"))
    facts: dict[str, object] = {
        "event_id": _event_id("order", venue, status, str(timestamp), filled),
        "client_order_id": None if client == "" else _id(client),
        "venue_order_id": venue,
        "symbol": _symbol(row.get("symbol")),
        "side": _side(row.get("side")),
        "status": status,
        "quantity": _number(row.get("qty")),
        "filled_quantity": filled,
        "timestamp_ns": timestamp,
    }
    if type(reduce_only := row.get("reduceOnly")) is bool:
        facts["reduce_only"] = reduce_only
    return facts


def execution_report(row: Mapping[str, object]) -> dict[str, object]:
    if row.get("execType") != "Trade":
        raise ProviderUnavailable("unsupported_execution_type")
    venue = _id(row.get("orderId"))
    trade = _id(row.get("execId"))
    client = row.get("orderLinkId")
    return {
        "event_id": _event_id("execution", venue, trade),
        "trade_id": trade,
        "client_order_id": None if client == "" else _id(client),
        "venue_order_id": venue,
        "symbol": _symbol(row.get("symbol")),
        "side": _side(row.get("side")),
        "quantity": _number(row.get("execQty")),
        "price": _number(row.get("execPrice")),
        "timestamp_ns": _unix_ms(row.get("execTime")),
    }


def _position(row: Mapping[str, object], observed_at_ns: int) -> dict[str, object] | None:
    quantity = _number(row.get("size"))
    if not quantity.strip("0."):
        return None
    symbol, side = _symbol(row.get("symbol")), _side(row.get("side"))
    position: dict[str, object] = {
        "event_id": _event_id("position", symbol, side),
        "symbol": symbol,
        "side": side,
        "quantity": quantity,
        "average_entry_price": _number(row.get("avgPrice")),
        "timestamp_ns": _unix_ms(row.get("updatedTime")),
    }
    if type(index := row.get("positionIdx")) is int and index in (0, 1, 2):
        position["position_index"] = index
        position["position_observed_at_ns"] = observed_at_ns
    for field, venue_field in (("take_profit", "takeProfit"), ("stop_loss", "stopLoss")):
        if (value := _display_price(row.get(venue_field))) is not None:
            position[field] = value
    if row.get("positionStatus") == "Normal" and row.get("isReduceOnly") is False:
        try:
            prices = {
                "mark_price": _number(row.get("markPrice")),
                "liquidation_price": _number(row.get("liqPrice")),
                "leverage": _number(row.get("leverage")),
            }
        except ProviderUnavailable:
            return position
        if all(price.strip("0.") for price in prices.values()):
            position.update(prices, risk_observed_at_ns=observed_at_ns)
    return position


def _event_id(kind: str, *parts: str) -> str:
    return kind + ":" + sha256("|".join(parts).encode()).hexdigest()


def _id(value: object) -> str:
    if not isinstance(value, str) or _ID.fullmatch(value) is None:
        raise ProviderUnavailable("report_identity_invalid")
    return value


def _symbol(value: object) -> str:
    if not isinstance(value, str) or _SYMBOL.fullmatch(value) is None:
        raise ProviderUnavailable("report_symbol_outside_usdt_scope")
    return value


def _side(value: object) -> str:
    if value not in ("Buy", "Sell"):
        raise ProviderUnavailable("report_side_invalid")
    return str(value)


def _number(value: object) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{1,31}(?:\.[0-9]{1,18})?", value) is None:
        raise ProviderUnavailable("report_quantity_invalid")
    return value


def _display_price(value: object) -> str | None:
    try:
        price = _number(value)
    except ProviderUnavailable:
        return None
    return price if price.strip("0.") else None


def _unix_ms(value: object) -> int:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{1,13}", value) is None:
        raise ProviderUnavailable("report_timestamp_invalid")
    millis = int(value)
    if millis == 0:
        raise ProviderUnavailable("report_timestamp_invalid")
    return millis * 1_000_000
