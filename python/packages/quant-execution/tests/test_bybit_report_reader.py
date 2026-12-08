"""Offline Testnet signed wallet, position and order report joins."""

import hashlib
import hmac
from collections.abc import Mapping
from threading import Barrier
from urllib.parse import parse_qs

import pytest
from bybit_http_fixtures import API_KEY, API_SECRET, NOW, PROFILE, make_provider
from quant_execution.bybit_http_provider import TESTNET_ENDPOINT, BybitReadOnlyProvider
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.bybit_reconciliation import BybitReconciliationBatch, BybitReconciliationProjector


def _reports(provider: BybitReadOnlyProvider, client: str = "original-client-id") -> BybitReconciliationBatch:
    return provider.reconciliation_batch(
        PROFILE,
        session_id="fixture-session",
        generation=2,
        revision=3,
        expected_client_order_ids=(client,),
        private_stream_healthy=False,
    )


def _account_report_fixture(path: str) -> dict[str, object]:
    if path == "/v5/user/query-api":
        return {"userID": "81234567", "parentUID": "81230000"}
    if path == "/v5/account/wallet-balance":
        return {"list": [{"accountType": "UNIFIED", "totalEquity": "100", "totalAvailableBalance": "90"}]}
    return {"category": "linear", "list": []}


def test_reconciliation_reads_bounded_signed_scope_and_projects_only_known_fields() -> None:
    initial_reports = Barrier(3, timeout=3)

    def respond(path: str, query: str) -> Mapping[str, object]:
        result = _account_report_fixture(path)
        params = parse_qs(query)
        if (
            path == "/v5/account/wallet-balance"
            or (path == "/v5/position/list" and "cursor" not in params)
            or (path == "/v5/order/realtime" and "orderLinkId" not in params)
        ):
            initial_reports.wait()
        if path == "/v5/account/wallet-balance":
            result["list"] = [
                {
                    "accountType": "UNIFIED",
                    "totalEquity": "100",
                    "totalAvailableBalance": "90",
                    "coin": [
                        {"coin": "BTC", "walletBalance": "1", "cumRealisedPnl": "300"},
                        {
                            "coin": "USDT",
                            "walletBalance": "92.100000004",
                            "unrealisedPnl": "-0.01",
                            "cumRealisedPnl": "-7.50",
                        },
                    ],
                }
            ]
        if path == "/v5/position/list":
            assert params["settleCoin"] == ["USDT"]
            if "cursor" not in params:
                return {**result, "nextPageCursor": "page/2"}
            assert params["cursor"] == ["page/2"]
            result["list"] = [
                {
                    "symbol": "BTCUSDT",
                    "side": "Buy",
                    "size": "1",
                    "avgPrice": "100",
                    "updatedTime": str(NOW - 5000),
                    "positionStatus": "Normal",
                    "isReduceOnly": False,
                    "markPrice": "98",
                    "liqPrice": "25",
                    "leverage": "2",
                    "takeProfit": "105.50",
                    "stopLoss": "91.2",
                }
            ]
        elif path == "/v5/order/realtime" and "orderLinkId" not in params:
            assert params["settleCoin"] == ["USDT"]
            assert params["openOnly"] == ["0"]
        elif path == "/v5/order/history":
            assert params["orderLinkId"] == ["original-client-id"]
            result["list"] = [
                {
                    "orderId": "venue-order",
                    "orderLinkId": "original-client-id",
                    "symbol": "BTCUSDT",
                    "side": "Buy",
                    "qty": "1",
                    "cumExecQty": "1",
                    "orderStatus": "Filled",
                    "orderType": "Limit",
                    "price": "100.00",
                    "updatedTime": str(NOW),
                    "irrelevant": "not-projected",
                }
            ]
        elif path == "/v5/execution/list":
            assert params["orderId"] == ["venue-order"]
            assert params["execType"] == ["Trade"]
            result["list"] = [
                {
                    "execId": "trade-id",
                    "execType": "Trade",
                    "orderId": "venue-order",
                    "orderLinkId": "original-client-id",
                    "symbol": "BTCUSDT",
                    "side": "Buy",
                    "execQty": "1",
                    "execPrice": "100",
                    "execTime": str(NOW),
                }
            ]
        return result

    provider, resolver, transport = make_provider(respond)
    snapshot = _reports(provider)
    assert snapshot.orders_complete
    assert not snapshot.private_stream_healthy
    assert snapshot.orders[0]["filled_quantity"] == "1"
    assert snapshot.executions[0]["trade_id"] == "trade-id"
    assert snapshot.positions[0]["quantity"] == "1"
    projected = BybitReconciliationProjector.normalize(snapshot, now_ns=NOW * 1_000_000)
    assert isinstance(projected.positions, list)
    assert projected.positions[0]["mark_price"] == "98"
    assert projected.positions[0]["liquidation_price"] == "25"
    assert projected.positions[0]["risk_observed_at_ns"] == NOW * 1_000_000
    assert projected.positions[0]["take_profit"] == "105.5" and projected.positions[0]["stop_loss"] == "91.2"
    assert isinstance(projected.orders, list) and projected.orders[0]["limit_price"] == "100"
    assert projected.wallet == {
        "account_type": "UNIFIED",
        "observed_at_ns": NOW * 1_000_000,
        "total_equity_usd": "100",
        "available_margin_usd": "90",
        "display_usdt": {
            "wallet_balance_usdt": "92.100000004",
            "unrealized_pnl_usdt": "-0.01",
            "cumulative_realized_pnl_usdt": "-7.50",
        },
    }
    assert "not-projected" not in repr(snapshot)
    assert resolver.references == [PROFILE.profile_ref]
    assert all(call.url.startswith(TESTNET_ENDPOINT) and 0 < call.timeout <= 5 for call in transport.calls)
    history = next(call for call in transport.calls if call.url.endswith("/v5/order/history"))
    signing_input = f"{NOW}{API_KEY}5000{history.query}".encode()
    assert history.headers["X-BAPI-SIGN"] == hmac.new(API_SECRET, signing_input, hashlib.sha256).hexdigest()


def test_reconciliation_missing_history_keeps_reports_incomplete() -> None:
    provider, _, transport = make_provider(lambda path, _: _account_report_fixture(path))
    assert not _reports(provider).orders_complete
    assert not any(call.url.endswith("/v5/execution/list") for call in transport.calls)


@pytest.mark.parametrize("change", ["identity", "cursor", "lookup"])
def test_reconciliation_rejects_wrong_scope_and_cursor_cycles(change: str) -> None:
    def respond(path: str, query: str) -> Mapping[str, object]:
        result = _account_report_fixture(path)
        if path == "/v5/user/query-api" and change == "identity":
            result["parentUID"] = "wrong-parent"
        if path == "/v5/position/list" and change == "cursor":
            result["nextPageCursor"] = "page-b" if "cursor=page-a" in query else "page-a"
        if path == "/v5/order/history" and change == "lookup":
            result["list"] = [{"orderLinkId": "wrong-order"}]
        return result

    provider, _, transport = make_provider(respond)
    with pytest.raises(ProviderUnavailable):
        _reports(provider)
    if change == "identity":
        assert [call.url for call in transport.calls] == [f"{TESTNET_ENDPOINT}/v5/user/query-api"]
    assert not any(call.url.endswith("/v5/execution/list") for call in transport.calls)
