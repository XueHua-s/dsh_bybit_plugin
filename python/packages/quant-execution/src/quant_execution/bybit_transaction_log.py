"""Bounded signed Unified transaction coverage for a USDT wallet interval."""

import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext

from quant_data.cash_movements import CashMovement
from quant_data.commands import fingerprint
from quant_data.equity_history import EquityAnchor, EquityFlow, EquitySample, equity_amount

from .bybit_preflight import ProviderUnavailable
from .bybit_report_reader import ReadResult, report_rows

TRANSACTION_LOG_PATH = "/v5/account/transaction-log"
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT\Z")
_TRADES = frozenset({"TRADE", "SETTLEMENT", "LIQUIDATION", "ADL"})
_TRANSFERS = frozenset({"TRANSFER_IN", "TRANSFER_OUT"})
_MAX_WINDOW_MS = 7 * 86_400_000
_MAX_ROWS = 500


@dataclass(frozen=True)
class _Entry:
    time_ms: int
    kind: str
    change: Decimal
    balance: Decimal
    detail: CashMovement | None


def collect_equity_flow(read: ReadResult, anchor: EquityAnchor, current: EquitySample) -> EquityFlow:
    previous, prior_flow = anchor.sample, anchor.prior_flow
    start, end = previous.observed_at_ms, current.observed_at_ms
    first = start if prior_flow is None else prior_flow.from_ms
    if (
        not 0 < end - first <= _MAX_WINDOW_MS
        or end <= start
        or (prior_flow is not None and prior_flow.through_ms != start)
    ):
        raise ProviderUnavailable("equity_log_window_invalid")
    params = {"accountType": "UNIFIED", "startTime": str(first + 1), "endTime": str(end), "limit": "50"}
    entries: dict[tuple[str, str], _Entry] = {}
    try:
        with localcontext(Context(prec=100)):
            for index, row in enumerate(report_rows(read, TRANSACTION_LOG_PATH, params)):
                if index >= _MAX_ROWS:
                    raise ProviderUnavailable("equity_log_row_limit")
                key, entry = _entry(row, first, end)
                if (duplicate := entries.get(key)) is not None and duplicate != entry:
                    if _aggregate(duplicate) != _aggregate(entry):
                        raise ProviderUnavailable("equity_log_identity_conflict")
                    entry = _aggregate(entry)
                entries[key] = entry
            transactions_reverified = False
            if prior_flow is not None:
                previous_entries = {key: row for key, row in entries.items() if row.time_ms <= start}
                earlier_cash = previous.cash - prior_flow.transfers - prior_flow.trading_change
                verified = _flow(first, start, earlier_cash, previous.cash, previous_entries)
                if replace(verified, transactions=None) != replace(
                    prior_flow, reverified_digest=None, transactions=None, transactions_reverified=False
                ):
                    raise ProviderUnavailable("equity_log_prior_window_changed")
                transactions_reverified = (
                    verified.transactions is not None and verified.transactions == prior_flow.transactions
                )
            current_entries = {key: row for key, row in entries.items() if row.time_ms > start}
            flow = _flow(start, end, previous.cash, current.cash, current_entries)
            return (
                replace(flow, reverified_digest=prior_flow.digest, transactions_reverified=transactions_reverified)
                if prior_flow is not None
                else flow
            )
    except ValueError:
        raise ProviderUnavailable("equity_log_amount_invalid") from None


def _flow(
    start: int,
    end: int,
    before: Decimal,
    after: Decimal,
    entries: dict[tuple[str, str], _Entry],
) -> EquityFlow:
    _verify_chain(entries.values(), before, after)
    transfers = sum((entry.change for entry in entries.values() if entry.kind in _TRANSFERS), Decimal(0))
    digest = fingerprint(
        json.dumps(
            [
                start,
                end,
                [
                    [key, row.time_ms, row.kind, _canonical_amount(row.change), _canonical_amount(row.balance)]
                    for key, row in sorted(entries.items())
                ],
            ],
            ensure_ascii=True,
            separators=(",", ":"),
        )
    )
    details = tuple(
        sorted(
            (entry.detail for entry in entries.values() if entry.detail is not None),
            key=lambda row: (row.time_ms, row.reference),
        )
    )
    return EquityFlow(
        start,
        end,
        transfers,
        after - before - transfers,
        digest,
        transactions=details if len(details) == len(entries) else None,
    )


def _entry(row: Mapping[str, object], start: int, end: int) -> tuple[tuple[str, str], _Entry]:
    raw_time = row.get("transactionTime")
    if (
        not isinstance(raw_time, str)
        or re.fullmatch(r"[0-9]{1,16}", raw_time) is None
        or not start < int(raw_time) <= end
    ):
        raise ProviderUnavailable("equity_log_time_scope")
    row_id, trade_id = row.get("id"), row.get("tradeId", "")
    if (
        not isinstance(row_id, str)
        or _ID.fullmatch(row_id) is None
        or not isinstance(trade_id, str)
        or (trade_id and _ID.fullmatch(trade_id) is None)
    ):
        raise ProviderUnavailable("equity_log_identity_invalid")
    kind = row.get("type")
    if not isinstance(kind, str) or row.get("currency") != "USDT" or row.get("transSubType", "") != "":
        raise ProviderUnavailable("equity_log_scope_unsupported")
    cash, funding, fee = (_component(row.get(name)) for name in ("cashFlow", "funding", "fee"))
    change = equity_amount(row.get("change"))
    balance = equity_amount(row.get("cashBalance"))
    if _component(row.get("bonusChange", "")) != 0 or change != cash + funding - fee:
        raise ProviderUnavailable("equity_log_arithmetic_mismatch")
    if kind in _TRANSFERS:
        if (
            funding != 0
            or fee != 0
            or (kind == "TRANSFER_IN" and change <= 0)
            or (kind == "TRANSFER_OUT" and change >= 0)
        ):
            raise ProviderUnavailable("equity_log_transfer_invalid")
    elif kind in _TRADES:
        symbol = row.get("symbol")
        if row.get("category") != "linear" or not isinstance(symbol, str) or _SYMBOL.fullmatch(symbol) is None:
            raise ProviderUnavailable("equity_log_scope_unsupported")
    else:
        raise ProviderUnavailable("equity_log_type_unsupported")
    key = (row_id, trade_id)
    time_ms = int(raw_time)
    detail = _detail(row, key, time_ms, kind, cash, funding, fee)
    return key, _Entry(time_ms, kind, change, balance, detail)


def _aggregate(entry: _Entry) -> _Entry:
    return replace(entry, detail=None)


def _detail(
    row: Mapping[str, object],
    key: tuple[str, str],
    time_ms: int,
    kind: str,
    cash: Decimal,
    funding: Decimal,
    fee: Decimal,
) -> CashMovement | None:
    position = kind in _TRADES
    side = row.get("side")
    try:
        return CashMovement.parse(
            {
                "reference": fingerprint(json.dumps(key, ensure_ascii=True, separators=(",", ":"))),
                "time_ms": time_ms,
                "kind": kind,
                "cash_flow": format(cash, "f"),
                "funding": format(funding, "f"),
                "fee": format(fee, "f"),
                "symbol": row.get("symbol") if position else None,
                "side": side.lower() if position and side in ("Buy", "Sell") and isinstance(side, str) else None,
                "quantity": row.get("qty") if position else None,
                "size_after": row.get("size") if position else None,
                "price": row.get("tradePrice") if position else None,
                "trade_id": key[1] if kind == "TRADE" else None,
                "venue_order_id": (row.get("orderId") or None) if kind == "TRADE" else None,
                "client_order_id": (row.get("orderLinkId") or None) if kind == "TRADE" else None,
            },
            equity_amount,
        )
    except ValueError:
        return None


def _component(value: object) -> Decimal:
    return Decimal(0) if value == "" else equity_amount(value)


def _canonical_amount(value: Decimal) -> str:
    if value == 0:
        return "0"
    encoded = format(value, "f")
    return encoded.rstrip("0").rstrip(".") if "." in encoded else encoded


def _verify_chain(entries: Iterable[_Entry], start: Decimal, end: Decimal) -> None:
    by_time: dict[int, list[_Entry]] = defaultdict(list)
    for row in entries:
        by_time[row.time_ms].append(row)
    balance = start
    for timestamp in sorted(by_time):
        group = by_time[timestamp]
        remaining = [entry for entry in group if entry.change != 0]
        visited = {balance}
        while remaining:
            candidates = [entry for entry in remaining if entry.balance - entry.change == balance]
            if len(candidates) != 1:
                raise ProviderUnavailable("equity_log_balance_chain")
            accepted = candidates[0]
            remaining.remove(accepted)
            balance = accepted.balance
            visited.add(balance)
        if any(entry.change == 0 and entry.balance not in visited for entry in group):
            raise ProviderUnavailable("equity_log_balance_chain")
    if balance != end:
        raise ProviderUnavailable("equity_log_balance_chain")
