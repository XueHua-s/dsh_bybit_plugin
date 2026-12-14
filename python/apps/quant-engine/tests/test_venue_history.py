"""Drive the owner pager through the signed reader with no real venue access."""

import asyncio
import hashlib
import hmac
import json
from collections.abc import Mapping
from threading import Event
from time import time_ns
from urllib.parse import parse_qs, urlsplit

import pytest
from quant_engine.venue_history import InvalidHistoryQuery, OwnerVenueHistory, VenueHistoryQuery
from quant_execution.bybit_http_provider import BybitReadOnlyProvider
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding, ProviderUnavailable
from quant_execution.bybit_read_transport import BybitCredential

_KEY = "synthetic-history-key"
_SECRET = b"mock-history-signature-fixture"
_BINDING = ProfileBinding("history-profile", "10001", None, "testnet", "linear", BybitRestEndpoint.TESTNET.value)


def history_fixture_page(path: str, params: Mapping[str, list[str]]) -> dict[str, object]:
    assert params["category"] == ["linear"] and params["settleCoin"] == ["USDT"] and params["limit"] == ["25"]
    first = str(int(params["startTime"][0]) + 10)
    assert int(params["endTime"][0]) > int(first)
    identity = {"orderId": "history-order", "symbol": "BTCUSDT", "side": "Buy"}
    if path.endswith("/execution/list"):
        assert params["execType"] == ["Trade"] and "cursor" not in params
        return {
            "category": "linear",
            "list": [
                {
                    **identity,
                    "execType": "Trade",
                    "execId": "history-fill",
                    "execTime": first,
                    "execPrice": "60432.001",
                    "execQty": "0.0001",
                    "execFee": "-0.00002",
                    "feeCurrency": "USDT",
                }
            ],
            "nextPageCursor": "",
        }
    assert path.endswith("/order/history")
    order = {
        **identity,
        "orderStatus": "Cancelled",
        "createdTime": first,
        "qty": "0.001",
        "cumExecQty": "0.0001",
        "avgPrice": "60432.001",
    }
    if params.get("cursor") == ["venue:2"]:
        return {
            "category": "linear",
            "list": [order, {**order, "orderId": "history-order-second", "orderStatus": "Filled"}],
            "nextPageCursor": "",
        }
    assert "cursor" not in params
    return {"category": "linear", "list": [order], "nextPageCursor": "venue%3A2"}


class _Resolver:
    def resolve(self, profile_ref: str) -> BybitCredential:
        assert profile_ref == _BINDING.profile_ref
        return BybitCredential(_KEY, _SECRET)


class _Transport:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.identity = "10001"
        self.bad_timestamp = False
        self.repeat_cursor = False

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        target = urlsplit(url)
        assert target.netloc == "api-testnet.bybit.com" and 0 < timeout_seconds <= 4
        assert headers.get("X-BAPI-API-KEY") == _KEY
        signature = hmac.new(
            _SECRET,
            (headers["X-BAPI-TIMESTAMP"] + _KEY + headers["X-BAPI-RECV-WINDOW"] + query).encode(),
            hashlib.sha256,
        ).hexdigest()
        assert hmac.compare_digest(signature, headers.get("X-BAPI-SIGN", ""))
        self.calls.append(target.path)
        if target.path == "/v5/user/query-api":
            result: dict[str, object] = {"userID": self.identity}
        else:
            if "cursor=" in query:
                assert "cursor=venue%3A2" in query and "%253A" not in query
            result = history_fixture_page(target.path, parse_qs(query))
            if self.bad_timestamp:
                result["list"] = [{"orderId": "outside", "symbol": "BTCUSDT", "side": "Buy", "createdTime": "1"}]
            if self.repeat_cursor:
                result["nextPageCursor"] = "venue%3A2"
        return json.dumps({"retCode": 0, "result": result}).encode()


def test_history_windows_cursor_and_fills_are_bound_to_the_signed_owner() -> None:
    async def exercise() -> None:
        transport = _Transport()
        reader = BybitReadOnlyProvider(_Resolver(), transport)
        history = OwnerVenueHistory(reader, _BINDING, "history-session", "testnet")
        other = OwnerVenueHistory(reader, _BINDING, "different-session", "testnet")
        now = time_ns() // 1_000_000
        query = VenueHistoryQuery(kind="orders", start_ms=now - 1000, end_ms=now)
        initial = await history.read(query)
        assert initial.next_page is not None and "venue" not in initial.next_page
        assert initial.source == "bybit_history" and initial.session_id == "history-session"
        assert [row.order_id for row in initial.rows] == ["history-order"]
        following = query.model_copy(update={"page": initial.next_page})
        assert [row.order_id for row in (await history.read(following)).rows] == ["history-order-second"]
        with pytest.raises(InvalidHistoryQuery):
            await history.read(following.model_copy(update={"kind": "fills"}))
        with pytest.raises(InvalidHistoryQuery):
            await other.read(following)
        with pytest.raises(InvalidHistoryQuery):
            await history.read(query.model_copy(update={"start_ms": now - 8 * 86_400_000}))
        assert transport.calls == ["/v5/user/query-api", "/v5/order/history"] * 2
        fills = await history.read(query.model_copy(update={"kind": "fills"}))
        row = fills.rows[0].model_dump()
        assert (row["trade_id"], row["price"], row["fee"], row["fee_currency"]) == (
            "history-fill",
            "60432.001",
            "-0.00002",
            "USDT",
        )
        transport.repeat_cursor = True
        with pytest.raises(ProviderUnavailable, match="venue_history_cursor_repeated"):
            await history.read(following)
        transport.bad_timestamp = True
        with pytest.raises(ProviderUnavailable, match="venue_history_window_mismatch"):
            await history.read(query)
        transport.identity = "10002"
        with pytest.raises(ProviderUnavailable, match="report_account_identity_mismatch"):
            await history.read(query)
        assert transport.calls[-1] == "/v5/user/query-api"

    asyncio.run(exercise())


def test_cancelled_history_request_keeps_its_slot_until_signed_read_finishes() -> None:
    opened, release = Event(), Event()

    class BlockingTransport(_Transport):
        def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
            if url.endswith("/order/history"):
                opened.set()
                if not release.wait(timeout_seconds):
                    raise ProviderUnavailable("fixture_history_timeout")
            return super().get(url, query, headers, timeout_seconds)

    async def exercise() -> None:
        history = OwnerVenueHistory(
            BybitReadOnlyProvider(_Resolver(), BlockingTransport()), _BINDING, "fixture", "testnet"
        )
        now = time_ns() // 1_000_000
        query = VenueHistoryQuery(kind="orders", start_ms=now - 1000, end_ms=now)
        abandoned = asyncio.create_task(history.read(query))
        try:
            assert await asyncio.to_thread(opened.wait, 2)
            abandoned.cancel()
            with pytest.raises(asyncio.CancelledError):
                await abandoned
            with pytest.raises(ProviderUnavailable, match="venue_history_busy"):
                await history.read(query)
        finally:
            release.set()
        async with asyncio.timeout(2):
            while True:
                try:
                    result = await history.read(query)
                except ProviderUnavailable as error:
                    assert str(error) == "venue_history_busy"
                    await asyncio.sleep(0.01)
                else:
                    assert result.rows[0].order_id == "history-order"
                    return

    asyncio.run(exercise())
