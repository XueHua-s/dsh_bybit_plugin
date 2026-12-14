"""Verify current-generation ticker and depth through the authenticated API."""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest
from market_http_fixture import MARKET_AUTHORITY, async_market_client, create_test_app
from quant_engine.bybit_public_trades import BybitPublicTrades
from quant_engine.market_data import BybitMarketDataAdapter, WebSocketConnection
from quant_engine.service import EngineService

_MARKET = "/api/v1/market/BTCUSDT"
_DEPTH = f"{_MARKET}/orderbook"
_TRADES = f"{_MARKET}/trades"


class Socket:
    def __init__(self) -> None:
        self.frames: asyncio.Queue[str] = asyncio.Queue()
        self.sent: list[str] = []
        self.closed = False

    async def send(self, data: str) -> None:
        self.sent.append(data)

    async def recv(self) -> str:
        return await self.frames.get()

    async def close(self) -> None:
        self.closed = True

    def ticker(self, kind: str, ts: int, seq: int, **prices: str) -> None:
        self.frames.put_nowait(
            json.dumps({"topic": "tickers.BTCUSDT", "type": kind, "ts": ts, "cs": seq, "data": prices})
        )

    def depth(self, kind: str, ts: int, update: int, seq: int, **levels: list[list[str]]) -> None:
        self.frames.put_nowait(
            json.dumps(
                {
                    "topic": "orderbook.50.BTCUSDT",
                    "type": kind,
                    "ts": ts,
                    "data": {"s": "BTCUSDT", "u": update, "seq": seq, **levels},
                }
            )
        )


async def _eventually(passed: Callable[[], bool]) -> None:
    async with asyncio.timeout(3):
        while not passed():
            await asyncio.sleep(0.002)


def _engine(first: Socket, second: Socket) -> EngineService:
    sockets = iter((first, second))

    async def connect(_: str) -> WebSocketConnection:
        return next(sockets)

    return EngineService(("BTCUSDT",), connector=connect, poll_interval=0.001)


def test_reconnect_cannot_merge_ticker_fields_across_snapshots_or_connections() -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        engine = _engine(first, second)
        app = create_test_app(("BTCUSDT",), service=engine)
        async with app.router.lifespan_context(app), async_market_client(app) as client:
            ts = int(datetime.now(UTC).timestamp() * 1000)
            first.ticker("snapshot", ts, 10, lastPrice="100", bid1Price="99", ask1Price="101")
            await _eventually(lambda: engine.latest("BTCUSDT") is not None)
            assert (await client.get(_MARKET)).json()["partial"] is False

            first.ticker("delta", ts + 1, 11, bid1Price="not-a-price")
            await _eventually(lambda: bool(second.sent))
            second.ticker("delta", ts + 1, 11, bid1Price="98")
            await _eventually(lambda: second.frames.empty())
            assert first.closed
            assert (await client.get(_MARKET)).status_code == 503

            second.ticker("snapshot", ts + 2, 12, lastPrice="98")
            await _eventually(lambda: engine.latest("BTCUSDT") is not None)
            assert (await client.get(_MARKET)).json()["bid_price"] is None
            assert (await client.get(_MARKET)).json()["ask_price"] is None

            second.ticker("delta", ts + 3, 15, bid1Price="97", ask1Price="99")
            second.ticker("delta", ts + 2, 16, bid1Price="2")
            second.ticker("delta", ts + 4, 14, bid1Price="3")
            await _eventually(lambda: second.frames.empty())
            assert (await client.get(_MARKET)).json()["bid_price"] == 97

            second.ticker("snapshot", ts + 5, 17, lastPrice="96")
            await _eventually(lambda: (event := engine.latest("BTCUSDT")) is not None and event.sequence == 17)
            assert (await client.get(_MARKET)).json()["bid_price"] is None

    asyncio.run(scenario())


def test_order_book_fails_closed_until_snapshot_and_after_gap() -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        engine = _engine(first, second)
        app = create_test_app(("BTCUSDT",), service=engine)
        async with (
            app.router.lifespan_context(app),
            async_market_client(app) as client,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url=f"http://{MARKET_AUTHORITY}"
            ) as anonymous,
        ):
            assert (await anonymous.get(_DEPTH)).status_code == 401
            assert (await client.get("/api/v1/market/ETHUSDT/orderbook")).status_code == 404
            assert (await client.get(_DEPTH)).status_code == 503

            ts = int(datetime.now(UTC).timestamp() * 1000)
            first.depth("delta", ts, 9, 30, b=[["99", "1"]], a=[])
            await _eventually(lambda: first.frames.empty())
            assert (await client.get(_DEPTH)).status_code == 503

            first.depth("snapshot", ts - 60_000, 10, 31, b=[["98", "1"]], a=[["102", "1"]])
            await _eventually(lambda: engine.order_book("BTCUSDT") is not None)
            assert (await client.get(_DEPTH)).status_code == 503

            first.depth("snapshot", ts, 12, 35, b=[["97", "2"], ["99", "0.010000"]], a=[["101", "3"]])
            first.depth("delta", ts + 1, 13, 40, b=[["97", "0"], ["98", "2"]], a=[["101", "4"]])
            first.depth("delta", ts + 2, 13, 40, b=[["99", "0"]], a=[])
            await _eventually(lambda: first.frames.empty())
            book = await client.get(_DEPTH)
            assert book.status_code == 200
            assert book.json()["bids"] == [{"price": "99", "size": "0.010000"}, {"price": "98", "size": "2"}]
            assert book.json()["asks"] == [{"price": "101", "size": "4"}]
            assert book.json()["sequence"] == 40
            assert book.json()["event_time_ms"] == ts + 1

            first.depth("delta", ts + 3, 15, 41, b=[], a=[["99.5", "1"]])
            await _eventually(lambda: bool(second.sent))
            assert first.closed
            assert json.loads(second.sent[0]) == {
                "op": "subscribe",
                "args": ["tickers.BTCUSDT", "orderbook.50.BTCUSDT", "allLiquidation.BTCUSDT", "publicTrade.BTCUSDT"],
            }
            assert (await client.get(_DEPTH)).status_code == 503
            second.depth("snapshot", ts + 4, 1, 1, b=[["19", "1"]], a=[["21", "2"]])
            await _eventually(lambda: engine.order_book("BTCUSDT") is not None)
            book = await client.get(_DEPTH)
            assert book.status_code == 200
            assert book.json()["bids"] == [{"price": "19", "size": "1"}]
            assert book.json()["update_id"] == 1

    asyncio.run(scenario())


def test_health_requires_fresh_current_order_book() -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        engine = _engine(first, second)
        app = create_test_app(("BTCUSDT",), service=engine)
        health = "/api/v1/health"
        async with app.router.lifespan_context(app), async_market_client(app) as client:
            ts = int(datetime.now(UTC).timestamp() * 1000)
            first.ticker("snapshot", ts, 10, lastPrice="100", bid1Price="99", ask1Price="101")
            await _eventually(lambda: engine.latest("BTCUSDT") is not None)
            assert (await client.get(health)).status_code == 503
            assert (await client.get(_MARKET)).status_code == 200

            first.depth("snapshot", ts - 60_000, 1, 1, b=[["99", "1"]], a=[["101", "1"]])
            await _eventually(lambda: (book := engine.order_book("BTCUSDT")) is not None and book.update_id == 1)
            assert (await client.get(health)).status_code == 503
            assert (await client.get(_DEPTH)).status_code == 503

            first.depth("snapshot", ts, 2, 2, b=[["99", "1"]], a=[["101", "1"]])
            await _eventually(lambda: (book := engine.order_book("BTCUSDT")) is not None and book.update_id == 2)
            assert (await client.get(health)).status_code == 200
            assert (await client.get(_DEPTH)).status_code == 200

            first.depth("delta", ts + 1, 3, 3, b=[], a=[["101", "0"]])
            await _eventually(lambda: (book := engine.order_book("BTCUSDT")) is not None and book.update_id == 3)
            assert (await client.get(health)).status_code == 503
            assert (await client.get(_DEPTH)).status_code == 503
            assert (await client.get(_MARKET)).status_code == 200

    asyncio.run(scenario())


@pytest.mark.parametrize("outage", ["depth_silent", "depth_replayed", "ticker_replayed"])
def test_stale_topics_do_not_keep_connection_alive(outage: str) -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        sockets = iter((first, second))

        async def connect(_: str) -> WebSocketConnection:
            return next(sockets)

        async def no_backoff(_delay: float) -> None:
            return

        adapter = BybitMarketDataAdapter(
            connector=connect,
            subscribe_order_book=True,
            heartbeat_interval=0.05,
            idle_timeout=0.2,
            sleeper=no_backoff,
        )
        await adapter.start(["BTCUSDT"])
        try:
            started = int(datetime.now(UTC).timestamp() * 1000)
            first.ticker("snapshot", started, 1, bid1Price="99")
            first.depth("snapshot", started, 1, 1, b=[["99", "1"]], a=[["101", "1"]])
            await _eventually(lambda: adapter.order_book("BTCUSDT") is not None and adapter.health().parsed == 1)
            seq = 2
            async with asyncio.timeout(1.5):
                while not second.sent:
                    ts = int(datetime.now(UTC).timestamp() * 1000)
                    first.ticker("delta", started if outage == "ticker_replayed" else ts, seq, bid1Price="99")
                    if outage != "depth_silent":
                        first.depth(
                            "delta", started if outage == "depth_replayed" else ts, seq, seq, b=[["99", "2"]], a=[]
                        )
                    seq += 1
                    await asyncio.sleep(0.012)
            assert first.closed
            assert adapter.health().parsed > 1
            assert adapter.health().reconnects == 1
            assert adapter.order_book("BTCUSDT") is None
        finally:
            await adapter.close()

    asyncio.run(scenario())


def _trade_row(trade_id: str, matched_ms: int) -> dict[str, object]:
    return {
        "i": trade_id,
        "s": "BTCUSDT",
        "S": "Buy",
        "T": matched_ms,
        "p": "100.50",
        "v": "0.0010",
        "BT": False,
        "seq": 10,
    }


def _trade_frame(frame_ms: int, *rows: dict[str, object]) -> dict[str, object]:
    return {"type": "snapshot", "topic": "publicTrade.BTCUSDT", "ts": frame_ms, "data": list(rows)}


def test_public_trades_validates_entire_batch_before_retaining_rows() -> None:
    feed = BybitPublicTrades(("BTCUSDT",))
    feed.acknowledge()
    ts = int(datetime.now(UTC).timestamp() * 1000)
    topic = "publicTrade.BTCUSDT"
    original = _trade_row("original", ts)
    assert feed.consume(topic, _trade_frame(ts, original))
    initial = feed.window("BTCUSDT")
    assert initial is not None and len(initial.trades) == 1
    with pytest.raises(ConnectionError, match="invalid public trade fields"):
        feed.consume(topic, _trade_frame(ts, _trade_row("new", ts), original | {"s": "ETHUSDT"}))
    with pytest.raises(ConnectionError, match="conflicting public trade identity"):
        feed.consume(topic, _trade_frame(ts, _trade_row("new", ts), original | {"v": "0.002"}))
    assert feed.window("BTCUSDT") == initial
    with pytest.raises(ConnectionError, match="invalid public trade batch"):
        feed.consume(topic, _trade_frame(ts, *([original] * 1025)))


def test_trade_tape_caps_recent_unique_trades_and_forgets_the_old_connection() -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        engine = _engine(first, second)
        app = create_test_app(("BTCUSDT",), service=engine)
        async with (
            app.router.lifespan_context(app),
            async_market_client(app) as client,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url=f"http://{MARKET_AUTHORITY}"
            ) as anonymous,
        ):
            await _eventually(lambda: bool(first.sent))
            assert (await anonymous.get(_TRADES)).status_code == 401
            assert (await client.get("/api/v1/market/ETHUSDT/trades")).status_code == 404
            assert (await client.get(_TRADES)).status_code == 503
            ts = int(datetime.now(UTC).timestamp() * 1000)
            first.frames.put_nowait(json.dumps(_trade_frame(ts, _trade_row("before-ack", ts))))
            first.frames.put_nowait(json.dumps({"op": "subscribe", "success": True}))
            await _eventually(lambda: engine.trades("BTCUSDT") is not None)
            ready = (await client.get(_TRADES)).json()
            assert ready["trades"] == [] and ready["window_seconds"] == 60

            first.frames.put_nowait(
                json.dumps(_trade_frame(ts, _trade_row("stale", ts - 61_000), _trade_row("first", ts - 1)))
            )
            last = _trade_row("second", ts) | {"S": "Sell", "RPI": True}
            first.frames.put_nowait(json.dumps(_trade_frame(ts, last, last)))
            await _eventually(lambda: first.frames.empty())
            window = (await client.get(_TRADES)).json()
            assert [trade["trade_id"] for trade in window["trades"]] == ["second", "first"]
            assert window["trades"][0] == {
                "trade_id": "second",
                "taker_side": "Sell",
                "event_time_ms": ts,
                "received_at_ms": window["trades"][0]["received_at_ms"],
                "sequence": 10,
                "price": "100.50",
                "size": "0.0010",
                "block_trade": False,
                "rpi_trade": True,
            }
            assert window["trades"][1]["rpi_trade"] is None
            rows = [_trade_row(f"burst-{i:02}", ts + 1) for i in range(70)]
            first.frames.put_nowait(json.dumps(_trade_frame(ts + 1, *rows)))
            await _eventually(lambda: first.frames.empty())
            window = (await client.get(_TRADES)).json()
            assert window["truncated"] is True and len(window["trades"]) == 60
            assert len({trade["trade_id"] for trade in window["trades"]}) == 60

            first.frames.put_nowait(json.dumps(_trade_frame(ts + 2, rows[-1] | {"p": "99"})))
            await _eventually(lambda: bool(second.sent))
            assert first.closed and (await client.get(_TRADES)).status_code == 503
            second.frames.put_nowait(json.dumps({"op": "subscribe", "success": True}))
            await _eventually(lambda: engine.trades("BTCUSDT") is not None)
            clean = (await client.get(_TRADES)).json()
            assert clean["trades"] == [] and clean["truncated"] is False
            assert clean["observing_since_ms"] > window["observing_since_ms"]

    asyncio.run(scenario())


def test_application_pings_and_orphan_ticker_cannot_mask_idle_symbol() -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        sockets = iter((first, second))

        async def connect(_: str) -> WebSocketConnection:
            return next(sockets)

        async def no_backoff(_delay: float) -> None:
            return

        adapter = BybitMarketDataAdapter(
            connector=connect, heartbeat_interval=0.02, idle_timeout=0.1, sleeper=no_backoff
        )
        await adapter.start(["BTCUSDT", "ETHUSDT"])
        try:
            ts = int(datetime.now(UTC).timestamp() * 1000)
            first.ticker("delta", ts, 10, bid1Price="99")
            await _eventually(lambda: bool(second.sent))
            assert first.closed
            assert any(json.loads(message) == {"op": "ping"} for message in first.sent)
            assert adapter.health().parsed == 0
            assert adapter.health().reconnects >= 1
        finally:
            await adapter.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("missing", ["depth", "liquidation_ack"])
def test_missing_subscription_bootstrap_reconnects_even_with_fresh_tickers(missing: str) -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        sockets = iter((first, second))

        async def connect(_: str) -> WebSocketConnection:
            return next(sockets)

        adapter = BybitMarketDataAdapter(
            connector=connect,
            subscribe_order_book=missing == "depth",
            subscribe_liquidations=missing == "liquidation_ack",
            heartbeat_interval=0.02,
            idle_timeout=0.1,
        )
        await adapter.start(["BTCUSDT"])
        try:
            for seq in range(20):
                ts = int(datetime.now(UTC).timestamp() * 1000)
                first.ticker("snapshot" if seq == 0 else "delta", ts, seq + 1, bid1Price="99")
                await asyncio.sleep(0.01)
            await _eventually(lambda: bool(second.sent))
            assert first.closed
            assert adapter.health().parsed > 1
            assert adapter.health().reconnects >= 1
            assert adapter.order_book("BTCUSDT") is None
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_liquidations_use_acknowledged_bounded_connection_windows() -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        engine = _engine(first, second)
        app = create_test_app(("BTCUSDT",), service=engine)
        path = f"{_MARKET}/liquidations"

        ts = int(datetime.now(UTC).timestamp() * 1000)
        trade = {"T": ts, "s": "BTCUSDT", "S": "Buy", "v": "0.00100", "p": "50000.010"}
        ack = json.dumps({"op": "subscribe", "success": True})

        def batch(socket: Socket, rows: list[dict[str, object]]) -> None:
            socket.frames.put_nowait(
                json.dumps({"topic": "allLiquidation.BTCUSDT", "type": "snapshot", "ts": ts, "data": rows})
            )

        async with (
            app.router.lifespan_context(app),
            async_market_client(app) as client,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url=f"http://{MARKET_AUTHORITY}"
            ) as anonymous,
        ):
            assert (await anonymous.get(path)).status_code == 401
            assert (await client.get("/api/v1/market/ETHUSDT/liquidations")).status_code == 404

            batch(first, [trade])
            await _eventually(lambda: first.frames.empty())
            assert (await client.get(path)).status_code == 503

            first.frames.put_nowait(ack)
            await _eventually(lambda: engine.liquidations("BTCUSDT") is not None)
            empty = await client.get(path)
            assert empty.status_code == 200
            assert empty.json()["events"] == []
            assert empty.json()["truncated"] is False
            begin = empty.json()["observing_since_ms"]

            batch(first, [trade] * 60)
            await _eventually(lambda: first.frames.empty())
            full = (await client.get(path)).json()
            assert len(full["events"]) == 60
            assert full["truncated"] is False
            assert all(row["position_side"] == "Buy" for row in full["events"])
            assert full["events"][0] == {
                "event_time_ms": ts,
                "received_at_ms": full["events"][0]["received_at_ms"],
                "position_side": "Buy",
                "bankruptcy_price": "50000.010",
                "executed_size": "0.00100",
            }
            assert full["events"][0]["received_at_ms"] >= begin

            batch(first, [trade] * 4096 + [{**trade, "S": "Sell"}])
            await _eventually(lambda: first.frames.empty())
            cropped = (await client.get(path)).json()
            assert len(cropped["events"]) == 60
            assert cropped["events"][0]["position_side"] == "Sell"
            assert cropped["truncated"] is True

            batch(first, [trade, {**trade, "s": "ETHUSDT"}])
            await _eventually(lambda: bool(second.sent))
            assert first.closed
            assert (await client.get(path)).status_code == 503
            second.frames.put_nowait(ack)
            await _eventually(lambda: engine.liquidations("BTCUSDT") is not None)
            rebuilt = (await client.get(path)).json()
            assert rebuilt["observing_since_ms"] > begin
            assert rebuilt["events"] == []
            assert rebuilt["truncated"] is False

    asyncio.run(scenario())
