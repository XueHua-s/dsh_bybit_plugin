"""Conservative USDT capital derived from the V5 unified wallet response."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Context, Decimal, localcontext

from quant_data.equity_history import EquityFlow, EquitySample

from .bybit_preflight import ProviderUnavailable

_AMOUNT = re.compile(r"-?[0-9]{1,24}(?:\.[0-9]{1,18})?\Z")
_USDT_PRECISION = Decimal("0.00000001")
_RAW_USD = frozenset({"total_equity_usd", "available_margin_usd"})
_LEGACY = frozenset({"total_equity_usdt", "available_margin_usdt"})
_RISK_USDT = frozenset({"risk_equity_usdt", "risk_available_margin_usdt"})
_DISPLAY_FIELDS = {
    "wallet_balance_usdt": "walletBalance",
    "unrealized_pnl_usdt": "unrealisedPnl",
    "cumulative_realized_pnl_usdt": "cumRealisedPnl",
}


@dataclass(frozen=True)
class WalletAmounts:
    equity_usd: Decimal
    available_usd: Decimal
    capital_usdt: tuple[str, str] | None
    performance_usdt: tuple[Decimal, Decimal] | None
    display_usdt: dict[str, str]


def wallet_amounts(account: Mapping[str, object]) -> WalletAmounts:
    if account.get("accountType") != "UNIFIED":
        raise ProviderUnavailable("wallet_account_type_invalid")
    equity = _amount(account.get("totalEquity"))
    available = _amount(account.get("totalAvailableBalance"))
    if equity is None or available is None:
        raise ProviderUnavailable("wallet_amount_invalid")
    coins = account.get("coin")
    usdt = _usdt_row(coins)
    capital = ("0", "0") if equity <= 0 else _capital(usdt, equity, max(Decimal(0), available))
    performance = _performance(usdt) if capital is not None and isinstance(coins, list) and len(coins) == 1 else None
    display = {
        field: format(amount, "f")
        for field, venue_field in _DISPLAY_FIELDS.items()
        if usdt is not None and (amount := _amount(usdt.get(venue_field))) is not None
    }
    return WalletAmounts(equity, available, capital, performance, display)


def normalize_wallet(raw: Mapping[str, object], latest_ns: int) -> dict[str, object]:
    """Validate currency-labelled wallet evidence while preserving historical report shape."""
    if raw.get("account_type") != "UNIFIED":
        raise ValueError("account_type_unsupported")
    observed = raw.get("observed_at_ns")
    if type(observed) is not int or not 0 <= observed <= latest_ns:
        raise ValueError("timestamp_invalid")
    amounts = frozenset(raw) - {
        "account_type",
        "observed_at_ns",
        "performance_sample",
        "performance_flow",
        "display_usdt",
    }
    if amounts not in (_LEGACY, _RAW_USD, _RAW_USD | _RISK_USDT):
        raise ValueError("wallet_report_shape_invalid")
    report: dict[str, object] = {"account_type": "UNIFIED", "observed_at_ns": observed}
    if _RISK_USDT <= amounts:
        risk_equity, risk_available = (
            _amount(raw.get(key)) for key in ("risk_equity_usdt", "risk_available_margin_usdt")
        )
        if risk_equity is None or risk_available is None or not 0 <= risk_available <= risk_equity:
            raise ValueError("wallet_risk_capital_invalid")
    for key in amounts:
        value = raw[key]
        amount = _amount(str(value)) if isinstance(value, (str, Decimal, int)) and not isinstance(value, bool) else None
        if amount is None or (key not in _RAW_USD and amount < 0):
            raise ValueError("numeric_field_invalid")
        number = format(amount, "f")
        report[key] = number.rstrip("0").rstrip(".") if "." in number else number
    if "display_usdt" in raw:
        display = raw["display_usdt"]
        if not isinstance(display, Mapping) or not set(display) <= _DISPLAY_FIELDS.keys() or not _RAW_USD <= amounts:
            raise ValueError("wallet_display_shape_invalid")
        normalized = {}
        for field, value in display.items():
            amount = _amount(value)
            if amount is None:
                raise ValueError("wallet_display_amount_invalid")
            normalized[field] = format(amount, "f")
        report["display_usdt"] = normalized
    if "performance_sample" in raw or "performance_flow" in raw:
        sample = EquitySample.parse(raw.get("performance_sample"))
        if sample.observed_at_ms * 1_000_000 != observed or not _RAW_USD <= amounts:
            raise ValueError("equity_sample_scope_invalid")
        report["performance_sample"] = sample.fields()
        if "performance_flow" in raw:
            flow = EquityFlow.parse(raw["performance_flow"])
            if flow.through_ms != sample.observed_at_ms:
                raise ValueError("equity_flow_scope_invalid")
            report["performance_flow"] = flow.fields()
    return report


def _usdt_row(coins: object) -> Mapping[str, object] | None:
    if not isinstance(coins, list) or len(coins) > 512 or any(not isinstance(coin, Mapping) for coin in coins):
        return None
    candidates = [coin for coin in coins if coin.get("coin") == "USDT"]
    return candidates[0] if len(candidates) == 1 else None


def _capital(coin: Mapping[str, object] | None, equity_usd: Decimal, available_usd: Decimal) -> tuple[str, str] | None:
    if coin is None:
        return None
    equity = _amount(coin.get("equity"))
    usd_value = _amount(coin.get("usdValue"))
    bonus = _amount(coin.get("bonus"))
    locked = _amount(coin.get("locked"))
    if (
        coin.get("marginCollateral") is not True
        or coin.get("collateralSwitch") is not True
        or _amount(coin.get("borrowAmount")) != 0
        or _amount(coin.get("spotBorrow")) != 0
        or equity is None
        or equity <= 0
        or usd_value is None
        or usd_value <= 0
        or bonus is None
        or bonus < 0
        or locked is None
        or locked < 0
    ):
        return None
    with localcontext(Context(prec=100, rounding=ROUND_FLOOR)):
        eligible_equity = max(Decimal(0), min(equity, equity_usd * equity / usd_value) - bonus)
        margin = max(Decimal(0), min(eligible_equity, available_usd * equity / usd_value - bonus) - locked)
        return _floor_usdt(eligible_equity), _floor_usdt(margin)


def _floor_usdt(value: Decimal) -> str:
    return format(value.quantize(_USDT_PRECISION, rounding=ROUND_FLOOR), "f").rstrip("0").rstrip(".")


def _performance(coin: Mapping[str, object] | None) -> tuple[Decimal, Decimal] | None:
    if coin is None or any(_amount(coin.get(key)) != 0 for key in ("borrowAmount", "spotBorrow", "bonus")):
        return None
    cash, equity, unrealized = (_amount(coin.get(key)) for key in ("walletBalance", "equity", "unrealisedPnl"))
    with localcontext(Context(prec=100)):
        if cash is None or cash < 0 or equity is None or unrealized is None or cash + unrealized != equity:
            return None
    return cash, equity


def _amount(value: object) -> Decimal | None:
    return Decimal(value) if isinstance(value, str) and _AMOUNT.fullmatch(value) else None
