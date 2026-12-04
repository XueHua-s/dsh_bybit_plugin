"""Signed Testnet wallet windows on a fixture transport with no venue access."""

import hashlib
import hmac
from collections.abc import Mapping
from decimal import Decimal
from urllib.parse import parse_qs

import pytest
from bybit_http_fixtures import API_KEY, API_SECRET, NOW, PROFILE, make_provider
from quant_data.equity_history import EquityAnchor, EquityFlow, EquitySample
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.bybit_reconciliation import BybitReconciliationBatch, BybitReconciliationProjector
from quant_execution.bybit_transaction_log import TRANSACTION_LOG_PATH, collect_equity_flow

_START = NOW - 1000
_ANCHOR = EquityAnchor(EquitySample(_START, Decimal(100), Decimal(100)))
_CURRENT = EquitySample(NOW, Decimal(178), Decimal(173))


def _transfer() -> dict[str, object]:
    return {
        "id": "in-1",
        "transactionTime": str(NOW),
        "type": "TRANSFER_IN",
        "currency": "USDT",
        "cashFlow": "80",
        "funding": "",
        "fee": "",
        "change": "80",
        "cashBalance": "180",
    }


def _trade() -> dict[str, object]:
    return {
        "id": "trade-1",
        "tradeId": "fill-1",
        "transactionTime": str(NOW),
        "type": "TRADE",
        "currency": "USDT",
        "category": "linear",
        "symbol": "BTCUSDT",
        "cashFlow": "0",
        "funding": "",
        "fee": "2",
        "change": "-2",
        "cashBalance": "178",
    }


def _signed_window(*, damaged: bool) -> BybitReconciliationBatch:
    def respond(path: str, query: str) -> Mapping[str, object]:
        if path == "/v5/user/query-api":
            return {"userID": PROFILE.expected_uid, "parentUID": PROFILE.expected_parent_uid}
        if path == "/v5/account/wallet-balance":
            coin = {
                "coin": "USDT",
                "walletBalance": "178",
                "unrealisedPnl": "-5",
                "equity": "173",
                "usdValue": "173",
                "marginCollateral": True,
                "collateralSwitch": True,
                "borrowAmount": "0",
                "spotBorrow": "0",
                "locked": "0",
                "bonus": "0",
            }
            return {
                "list": [
                    {"accountType": "UNIFIED", "totalEquity": "173", "totalAvailableBalance": "150", "coin": [coin]}
                ]
            }
        if path == TRANSACTION_LOG_PATH:
            args = parse_qs(query)
            cursor = args.pop("cursor", None)
            assert args == {
                "accountType": ["UNIFIED"],
                "startTime": [str(_START + 1)],
                "endTime": [str(NOW)],
                "limit": ["50"],
            }
            if cursor is None:
                return {"list": [_trade()], "nextPageCursor": "second/page"}
            assert cursor == ["second/page"]
            return {"list": [] if damaged else [_transfer()]}
        return {"category": "linear", "list": []}

    provider, _, transport = make_provider(respond)
    batch = provider.reconciliation_batch(
        PROFILE,
        session_id="signed-wallet",
        generation=0,
        revision=1,
        expected_client_order_ids=(),
        private_stream_healthy=True,
        performance_anchor=_ANCHOR,
    )
    calls = [call for call in transport.calls if call.url.endswith(TRANSACTION_LOG_PATH)]
    assert len(calls) == 2
    for call in calls:
        signed = hmac.new(API_SECRET, f"{NOW}{API_KEY}5000{call.query}".encode(), hashlib.sha256).hexdigest()
        assert call.headers["X-BAPI-SIGN"] == signed
    return batch


def test_signed_log_validates_same_millisecond_cash_chain_and_deposit() -> None:
    result = BybitReconciliationProjector.normalize(_signed_window(damaged=False), now_ns=NOW * 1_000_000)
    assert result.complete and isinstance(result.wallet, dict)
    assert EquitySample.parse(result.wallet["performance_sample"]) == _CURRENT
    flow = EquityFlow.parse(result.wallet["performance_flow"])
    assert (flow.from_ms, flow.through_ms, flow.transfers, flow.trading_change) == (
        _START,
        NOW,
        Decimal(80),
        Decimal(-2),
    )


def test_incomplete_cash_chain_withholds_loss_window_without_losing_order_reports() -> None:
    result = BybitReconciliationProjector.normalize(_signed_window(damaged=True), now_ns=NOW * 1_000_000)
    assert result.complete and isinstance(result.wallet, dict)
    assert "performance_flow" not in result.wallet and result.wallet["total_equity_usd"] == "173"


def test_rereading_previous_window_catches_delayed_offsetting_rows() -> None:
    funded = EquitySample(NOW, Decimal(100), Decimal(100))
    stored = collect_equity_flow(lambda _path, _params: {"list": []}, _ANCHOR, funded)
    fees = {**_trade(), "fee": "80", "change": "-80", "cashBalance": "100"}
    latest = EquitySample(NOW + 1000, Decimal(100), Decimal(100))
    with pytest.raises(ProviderUnavailable, match="equity_log_prior_window_changed"):
        collect_equity_flow(lambda _path, _params: {"list": [fees, _transfer()]}, EquityAnchor(funded, stored), latest)


def test_unchanged_previous_window_is_linked_to_next_receipt() -> None:
    first_rows = [_trade(), _transfer()]
    prior = collect_equity_flow(lambda _path, _params: {"list": first_rows}, _ANCHOR, _CURRENT)
    latest = EquitySample(NOW + 1000, _CURRENT.cash, _CURRENT.equity)
    restated = [{**_transfer(), "change": "80.000", "cashBalance": "180.00"}, _trade()]
    new = collect_equity_flow(lambda _path, _params: {"list": restated}, EquityAnchor(_CURRENT, prior), latest)
    assert new.reverified_digest == prior.digest
    assert new.transfers == 0 and new.trading_change == 0
    assert new.transactions == () and not new.transactions_reverified


def test_detailed_prior_window_is_reverified_without_changing_aggregate_digest() -> None:
    trade = {
        **_trade(),
        "side": "Buy",
        "qty": "2",
        "size": "2",
        "tradePrice": "10000",
        "orderId": "venue-order",
        "orderLinkId": "owned-order",
    }
    prior = collect_equity_flow(lambda _path, _params: {"list": [trade, _transfer()]}, _ANCHOR, _CURRENT)
    original = collect_equity_flow(lambda _path, _params: {"list": [_trade(), _transfer()]}, _ANCHOR, _CURRENT)
    assert prior.digest == original.digest
    assert prior.transactions is not None
    assert [(row.kind, row.change) for row in sorted(prior.transactions, key=lambda row: row.kind)] == [
        ("TRADE", Decimal(-2)),
        ("TRANSFER_IN", Decimal(80)),
    ]
    fill = next(row for row in prior.transactions if row.kind == "TRADE")
    assert (fill.client_order_id, fill.venue_order_id, fill.trade_id) == ("owned-order", "venue-order", "fill-1")
    assert EquityFlow.parse(prior.fields()) == prior

    settlement = {
        "id": "settlement-private-id",
        "tradeId": "settlement-trade-id",
        "orderId": "settlement-order-id",
        "transactionTime": str(NOW + 500),
        "type": "SETTLEMENT",
        "side": "Buy",
        "currency": "USDT",
        "category": "linear",
        "symbol": "BTCUSDT",
        "qty": "2",
        "size": "2",
        "tradePrice": "10000",
        "cashFlow": "0",
        "funding": "-1.25",
        "fee": "0",
        "change": "-1.25",
        "cashBalance": "176.75",
    }
    end = EquitySample(NOW + 1000, Decimal("176.75"), Decimal(176))
    changed = {**trade, "tradePrice": "10001"}
    for rows, reverified in (
        ([trade, _transfer(), settlement], True),
        ([changed, _transfer(), settlement], False),
        ([trade, changed, _transfer(), settlement], False),
    ):
        successor = collect_equity_flow(
            lambda _path, _params, rows=rows: {"list": rows}, EquityAnchor(_CURRENT, prior), end
        )
        assert successor.transactions_reverified is reverified and successor.reverified_digest == prior.digest
        assert successor.transactions is not None and len(successor.transactions) == 1
        (funding,) = successor.transactions
        assert funding.funding == Decimal("-1.25") and funding.trade_id is None and funding.venue_order_id is None
        assert "settlement-private-id" not in str(successor.fields())


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"type": "BORROW"}, "equity_log_type_unsupported"),
        ({"currency": "BTC"}, "equity_log_scope_unsupported"),
        ({"transactionTime": str(_START)}, "equity_log_time_scope"),
        ({"funding": "1"}, "equity_log_arithmetic_mismatch"),
    ],
)
def test_unsupported_or_inconsistent_transaction_rejects_window(change: dict[str, object], reason: str) -> None:
    with pytest.raises(ProviderUnavailable, match=reason):
        collect_equity_flow(lambda _path, _params: {"list": [{**_transfer(), **change}]}, _ANCHOR, _CURRENT)
