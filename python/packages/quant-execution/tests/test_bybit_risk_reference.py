"""Authenticated read-only risk references on an offline Testnet fixture transport."""

import hashlib
import hmac
from collections.abc import Mapping
from decimal import Decimal
from threading import Barrier
from urllib.parse import parse_qs

import pytest
from bybit_http_fixtures import API_KEY, API_SECRET, NOW, PROFILE, make_provider
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.bybit_risk_reference import (
    ACCOUNT_INFO_PATH,
    FEE_RATE_PATH,
    MARK_CANDLE_COUNT,
    MARK_HISTORY_PATH,
    MARK_HOUR_MS,
    RISK_LIMIT_PATH,
)


def _response(path: str, query: str, *, defect: str = "") -> Mapping[str, object]:
    args = parse_qs(query)
    if path == "/v5/user/query-api":
        return {"userID": PROFILE.expected_uid, "parentUID": PROFILE.expected_parent_uid}
    if path == ACCOUNT_INFO_PATH:
        return {
            "marginMode": "PORTFOLIO_MARGIN" if defect == "portfolio" else "REGULAR_MARGIN",
            "unifiedMarginStatus": 6,
            "spotHedgingStatus": "OFF",
        }
    if path == "/v5/position/list" and "symbol" in args:
        assert args["category"] == ["linear"]
        return {
            "category": "linear",
            "list": [{"symbol": args["symbol"][0], "leverage": "2", "positionIdx": 1 if defect == "hedge" else 0}],
        }
    if path in ("/v5/position/list", "/v5/order/realtime"):
        assert "symbol" not in args
        category = args["category"][0]
        if category == "linear":
            assert args["settleCoin"] == ["USDC"]
        if path == "/v5/order/realtime" and category == "spot" and defect == "outside-order":
            return {"category": category, "list": [{"orderId": "spot"}]}
        return {"category": category, "list": []}
    symbol = args["symbol"][0]
    if path == FEE_RATE_PATH:
        return {"list": [{"symbol": symbol, "takerFeeRate": "0.00055"}]}
    if path == RISK_LIMIT_PATH:
        if "cursor" in args:
            assert args["cursor"] == ["second/page"]
            return {
                "category": "linear",
                "list": [
                    {
                        "symbol": symbol,
                        "riskLimitValue": "1100",
                        "maintenanceMargin": "0.02",
                        "initialMargin": "0.05",
                        "maxLeverage": "10",
                    }
                ],
            }
        return {
            "category": "linear",
            "list": [
                {
                    "symbol": symbol,
                    "riskLimitValue": "1000",
                    "maintenanceMargin": 0.0033,
                    "initialMargin": "0.01",
                    "maxLeverage": "100",
                }
            ],
            "nextPageCursor": "second/page",
        }
    assert path == MARK_HISTORY_PATH and args["interval"] == ["60"]
    end = NOW // MARK_HOUR_MS * MARK_HOUR_MS
    assert args["end"] == [str(end - 1)] and args["limit"] == [str(MARK_CANDLE_COUNT)]
    starts = list(range(end - MARK_HOUR_MS, end - (MARK_CANDLE_COUNT + 1) * MARK_HOUR_MS, -MARK_HOUR_MS))
    if defect == "gap":
        starts[3] = starts[4]
    return {"category": "linear", "symbol": symbol, "list": [[str(t), "10", "10", "10", "10"] for t in starts]}


def test_signed_reference_bounds_tiers_account_scope_and_closed_hours() -> None:
    provider, resolver, transport = make_provider(_response)
    reference = provider.cross_risk_reference(PROFILE, ("ETHUSDT", "BTCUSDT"))
    assert resolver.references == [PROFILE.profile_ref]
    refs = reference.symbols
    assert [item.symbol for item in refs] == ["BTCUSDT", "ETHUSDT"]
    assert [tier.maintenance_rate for tier in refs[0].tiers] == [Decimal("0.0033"), Decimal("0.02")]
    assert refs[0].venue_leverage == Decimal(2) and refs[0].taker_fee == Decimal("0.00055")
    assert len(refs[1].mark_closes) == MARK_CANDLE_COUNT
    margin = next(call for call in transport.calls if call.url.endswith(ACCOUNT_INFO_PATH))
    signature = hmac.new(API_SECRET, f"{NOW}{API_KEY}5000".encode(), hashlib.sha256).hexdigest()
    assert margin.headers["X-BAPI-SIGN"] == signature
    assert all(call.url.startswith(PROFILE.endpoint) for call in transport.calls)


def test_risk_reference_reads_four_independent_exposure_scopes_concurrently() -> None:
    scopes = Barrier(4, timeout=3)

    def response(path: str, query: str) -> Mapping[str, object]:
        args = parse_qs(query)
        if (path == "/v5/position/list" and "symbol" not in args) or (
            path == "/v5/order/realtime" and args["category"] == ["spot"]
        ):
            scopes.wait()
        return _response(path, query)

    provider, _, _ = make_provider(response)
    assert provider.cross_risk_reference(PROFILE, ("BTCUSDT",)).symbols[0].symbol == "BTCUSDT"


@pytest.mark.parametrize(
    ("defect", "reason"),
    [
        ("portfolio", "risk_reference_margin_mode_unsupported"),
        ("hedge", "risk_reference_position_mode_unsupported"),
        ("outside-order", "risk_reference_unsupported_open_order"),
        ("gap", "risk_reference_mark_history_unaligned"),
    ],
)
def test_reference_blocks_unverified_account_or_candle_scope(defect: str, reason: str) -> None:
    provider, _, _ = make_provider(lambda path, query: _response(path, query, defect=defect))
    with pytest.raises(ProviderUnavailable, match=reason):
        provider.cross_risk_reference(PROFILE, ("BTCUSDT", "ETHUSDT"))
