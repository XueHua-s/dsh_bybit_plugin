"""Bounded read-only inputs for cross-margin USDT perpetual stress estimates."""

import re
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise

from .bybit_preflight import ProfileBinding, ProviderUnavailable
from .bybit_report_reader import ReadResult, report_rows

ACCOUNT_INFO_PATH = "/v5/account/info"
FEE_RATE_PATH = "/v5/account/fee-rate"
RISK_LIMIT_PATH = "/v5/market/risk-limit"
MARK_HISTORY_PATH = "/v5/market/mark-price-kline"
PUBLIC_FUNDING_HISTORY_PATH = "/v5/market/funding/history"
MARK_HOUR_MS = 3_600_000
MARK_CANDLE_COUNT = 49
_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT\Z")
_NUMBER = re.compile(r"[0-9]{1,24}(?:\.[0-9]{1,18})?\Z")
_OUTSIDE_SCOPES = (
    {"category": "linear", "settleCoin": "USDC"},
    {"category": "inverse"},
    {"category": "option"},
    {"category": "spot"},
)


@dataclass(frozen=True)
class RiskTier:
    notional_limit: Decimal
    maintenance_rate: Decimal
    max_leverage: Decimal


@dataclass(frozen=True)
class MarkClose:
    start_at_ms: int
    price: Decimal


@dataclass(frozen=True)
class SymbolRiskReference:
    symbol: str
    venue_leverage: Decimal
    taker_fee: Decimal
    tiers: tuple[RiskTier, ...]
    mark_closes: tuple[MarkClose, ...]


@dataclass(frozen=True)
class CrossRiskReference:
    profile: ProfileBinding
    observed_at_ms: int
    symbols: tuple[SymbolRiskReference, ...]


def read_settled_funding(read: ReadResult, symbol: str, settled_at_ms: int) -> Decimal:
    if not _SYMBOL.fullmatch(symbol) or settled_at_ms <= 0 or settled_at_ms % MARK_HOUR_MS:
        raise ProviderUnavailable("strategy_funding_scope_invalid")
    result = read(
        PUBLIC_FUNDING_HISTORY_PATH,
        {
            "category": "linear",
            "symbol": symbol,
            "startTime": str(settled_at_ms - 1),
            "endTime": str(settled_at_ms),
            "limit": "1",
        },
    )
    rows = result.get("list")
    if result.get("category") != "linear" or not isinstance(rows, list) or len(rows) != 1:
        raise ProviderUnavailable("strategy_funding_scope_invalid")
    row = rows[0]
    if (
        not isinstance(row, Mapping)
        or row.get("symbol") != symbol
        or str(row.get("fundingRateTimestamp")) != str(settled_at_ms)
    ):
        raise ProviderUnavailable("strategy_funding_scope_invalid")
    raw = row.get("fundingRate")
    if not isinstance(raw, str) or not _NUMBER.fullmatch(raw.removeprefix("-")):
        raise ProviderUnavailable("strategy_funding_rate_invalid")
    rate = Decimal(raw)
    if abs(rate) > Decimal("0.1"):
        raise ProviderUnavailable("strategy_funding_rate_invalid")
    return rate


def collect_risk_reference(
    profile: ProfileBinding,
    read: ReadResult,
    symbols: tuple[str, ...],
    observed_at_ms: int,
    *,
    demo_fee_ceiling: Decimal | None = None,
) -> CrossRiskReference:
    if (
        not 1 <= len(symbols) <= 32
        or len(set(symbols)) != len(symbols)
        or any(not isinstance(symbol, str) or _SYMBOL.fullmatch(symbol) is None for symbol in symbols)
    ):
        raise ProviderUnavailable("risk_reference_symbol_scope")
    if demo_fee_ceiling is not None and (
        profile.environment != "demo" or not demo_fee_ceiling.is_finite() or not 0 < demo_fee_ceiling < 1
    ):
        raise ProviderUnavailable("demo_fee_ceiling_invalid")
    require_cross_account(read)

    def reference(symbol: str) -> SymbolRiskReference:
        scope = {"category": "linear", "symbol": symbol}
        leverage = tuple(report_rows(read, "/v5/position/list", scope))
        if (
            len(leverage) != 1
            or leverage[0].get("symbol") != symbol
            or type(leverage[0].get("positionIdx")) is not int
            or leverage[0]["positionIdx"] != 0
        ):
            raise ProviderUnavailable("risk_reference_position_mode_unsupported")
        venue_leverage = _amount(leverage[0].get("leverage"))
        if venue_leverage < 1:
            raise ProviderUnavailable("risk_reference_leverage_invalid")
        taker_fee = _taker_fee(read, scope) if demo_fee_ceiling is None else demo_fee_ceiling
        tiers = _tiers(read, scope)
        closes = _mark_closes(read, scope, observed_at_ms) if len(symbols) > 1 else ()
        return SymbolRiskReference(symbol, venue_leverage, taker_fee, tiers, closes)

    # Disjoint scopes share the signed reader's deadline and rate limits.
    with ThreadPoolExecutor(max_workers=4) as pool:
        exposure_checks = [pool.submit(_verify_exposure_scope, read, scope) for scope in _OUTSIDE_SCOPES]
        references = pool.map(reference, sorted(symbols))
        for check in exposure_checks:
            check.result()
        return CrossRiskReference(profile, observed_at_ms, tuple(references))


def collect_position_exit_fee(read: ReadResult, symbol: str) -> Decimal:
    """An exit uses current mode and fees without relying on exposure-increase estimates."""
    if _SYMBOL.fullmatch(symbol) is None:
        raise ProviderUnavailable("risk_reference_symbol_scope")
    require_cross_account(read)
    return _taker_fee(read, {"category": "linear", "symbol": symbol})


def require_cross_account(read: ReadResult) -> None:
    account = read(ACCOUNT_INFO_PATH, {})
    if (
        account.get("marginMode") != "REGULAR_MARGIN"
        or account.get("unifiedMarginStatus") not in (5, 6)
        or account.get("spotHedgingStatus") != "OFF"
    ):
        raise ProviderUnavailable("risk_reference_margin_mode_unsupported")


def _taker_fee(read: ReadResult, scope: dict[str, str]) -> Decimal:
    fees = tuple(report_rows(read, FEE_RATE_PATH, scope))
    if len(fees) != 1 or fees[0].get("symbol") != scope["symbol"]:
        raise ProviderUnavailable("risk_reference_fee_scope")
    fee = _amount(fees[0].get("takerFeeRate"))
    if not 0 <= fee < 1:
        raise ProviderUnavailable("risk_reference_fee_invalid")
    return fee


def verify_other_exposure(read: ReadResult) -> None:
    for scope in _OUTSIDE_SCOPES:
        _verify_exposure_scope(read, scope)


def _verify_exposure_scope(read: ReadResult, scope: Mapping[str, str]) -> None:
    if scope["category"] != "spot" and any(
        _amount(row.get("size")) != 0 for row in report_rows(read, "/v5/position/list", scope)
    ):
        raise ProviderUnavailable("risk_reference_unsupported_position")
    if next(report_rows(read, "/v5/order/realtime", {**scope, "openOnly": "0"}), None) is not None:
        raise ProviderUnavailable("risk_reference_unsupported_open_order")


def _tiers(read: ReadResult, scope: dict[str, str]) -> tuple[RiskTier, ...]:
    tiers = []
    for row in report_rows(read, RISK_LIMIT_PATH, scope):
        if row.get("symbol") != scope["symbol"]:
            raise ProviderUnavailable("risk_reference_tier_scope")
        tier = RiskTier(
            _amount(row.get("riskLimitValue")), _amount(row.get("maintenanceMargin")), _amount(row.get("maxLeverage"))
        )
        initial = _amount(row.get("initialMargin"))
        if tier.notional_limit <= 0 or tier.max_leverage < 1 or not 0 < tier.maintenance_rate <= initial <= 1:
            raise ProviderUnavailable("risk_reference_tier_invalid")
        tiers.append(tier)
    tiers.sort(key=lambda tier: tier.notional_limit)
    if not tiers or any(
        prior.notional_limit >= current.notional_limit
        or prior.maintenance_rate > current.maintenance_rate
        or prior.max_leverage < current.max_leverage
        for prior, current in pairwise(tiers)
    ):
        raise ProviderUnavailable("risk_reference_tier_ambiguous")
    return tuple(tiers)


def _mark_closes(read: ReadResult, scope: dict[str, str], observed_at_ms: int) -> tuple[MarkClose, ...]:
    end = (observed_at_ms // MARK_HOUR_MS) * MARK_HOUR_MS
    start = end - MARK_HOUR_MS * MARK_CANDLE_COUNT
    result = read(
        MARK_HISTORY_PATH,
        {**scope, "interval": "60", "start": str(start), "end": str(end - 1), "limit": str(MARK_CANDLE_COUNT)},
    )
    rows = result.get("list")
    if result.get("symbol") != scope["symbol"] or not isinstance(rows, list) or len(rows) != MARK_CANDLE_COUNT:
        raise ProviderUnavailable("risk_reference_mark_history_incomplete")
    closes = []
    for row, expected in zip(reversed(rows), range(start, end, MARK_HOUR_MS), strict=True):
        if not isinstance(row, list) or len(row) != 5 or row[0] != str(expected):
            raise ProviderUnavailable("risk_reference_mark_history_unaligned")
        price = _amount(row[4])
        if price <= 0:
            raise ProviderUnavailable("risk_reference_mark_history_invalid")
        closes.append(MarkClose(expected, price))
    return tuple(closes)


def _amount(value: object) -> Decimal:
    if isinstance(value, (Decimal, int)) and not isinstance(value, bool):
        decimal = Decimal(value)
        exponent = decimal.as_tuple().exponent
        if decimal.is_finite() and 0 <= decimal <= Decimal("1e24") and isinstance(exponent, int) and exponent >= -18:
            return decimal
    if isinstance(value, str) and _NUMBER.fullmatch(value):
        return Decimal(value)
    raise ProviderUnavailable("risk_reference_amount_invalid")
