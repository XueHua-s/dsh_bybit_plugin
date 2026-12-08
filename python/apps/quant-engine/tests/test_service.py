"""Offline integration through the real adapter, consumer, supervisor and ASGI lifespan."""

import argparse
import asyncio
import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from market_http_fixture import MARKET_AUTHORITY, MARKET_HEADERS, async_market_client, create_test_app
from quant_engine.bootstrap import loopback_host
from quant_engine.market_data import WebSocketConnection
from quant_engine.service import EngineService, MarketWorker


class Socket:
    def __init__(self) -> None:
        self.frames: asyncio.Queue[str] = asyncio.Queue()
        self.closed = False
        self.subscriptions: list[str] = []

    async def send(self, data: str) -> None:
        self.subscriptions.append(data)

    async def recv(self) -> str:
        return await self.frames.get()

    async def close(self) -> None:
        self.closed = True

    def ticker(self, *, timestamp: int | None = None) -> None:
        self.frames.put_nowait(
            json.dumps(
                {
                    "topic": "tickers.BTCUSDT",
                    "type": "snapshot",
                    "ts": timestamp if timestamp is not None else int(datetime.now(UTC).timestamp() * 1000),
                    "data": {"symbol": "BTCUSDT", "lastPrice": "50000", "bid1Price": "49999", "ask1Price": "50001"},
                }
            )
        )

    def depth(self) -> None:
        self.frames.put_nowait(
            json.dumps(
                {
                    "topic": "orderbook.50.BTCUSDT",
                    "type": "snapshot",
                    "ts": int(datetime.now(UTC).timestamp() * 1_000),
                    "data": {"s": "BTCUSDT", "u": 1, "seq": 1, "b": [["49999", "1"]], "a": [["50001", "1"]]},
                }
            )
        )


async def eventually(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(2):
        while not condition():
            await asyncio.sleep(0.001)


def test_lifespan_drains_real_adapter_and_reports_status() -> None:
    async def scenario() -> None:
        socket = Socket()

        async def connect(url: str) -> WebSocketConnection:
            assert url == "wss://stream-testnet.bybit.com/v5/public/linear"
            return socket

        engine = EngineService(("BTCUSDT",), connector=connect, poll_interval=0.001)
        app = create_test_app(("BTCUSDT",), service=engine)
        async with (
            app.router.lifespan_context(app),
            async_market_client(app) as client,
        ):
            empty = await client.get("/api/v1/health")
            assert empty.status_code == 503
            assert empty.json()["status"] == "degraded"
            assert (await client.get("/api/v1/market/BTCUSDT")).status_code == 503
            assert (await client.get("/api/v1/market/ETHUSDT")).status_code == 404
            socket.depth()
            for _ in range(600):
                socket.ticker()
            await eventually(
                lambda: (
                    engine.latest("BTCUSDT") is not None
                    and (market := engine.supervisor.snapshot().market_data) is not None
                    and market.parsed == 600
                    and market.queue_depth == 0
                )
            )
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            facts = health.json()
            assert facts["ready"] is True
            assert facts["market"]["queue_depth"] == 0
            assert facts["market"]["parsed"] == 600
            assert facts["process"]["rss_bytes"] > 0
            assert facts["process"]["cpu_user_seconds"] >= 0
            assert facts["execution"]["order_latency_ms"] is None
            assert facts["execution"]["order_rejection_rate"] is None
            assert facts["execution"]["reconciliation"] == "unknown"
            ticker = await client.get("/api/v1/market/BTCUSDT")
            assert ticker.status_code == 200
            assert ticker.json()["last_price"] == 50000
            assert socket.subscriptions
            socket.frames.put_nowait(
                json.dumps(
                    {
                        "topic": "tickers.BTCUSDT",
                        "ts": int(datetime.now(UTC).timestamp() * 1000),
                        "type": "delta",
                        "data": {"symbol": "BTCUSDT", "bid1Price": "49998"},
                    }
                )
            )
            await eventually(lambda: (event := engine.latest("BTCUSDT")) is not None and event.bid_price == 49998)
            partial = (await client.get("/api/v1/market/BTCUSDT")).json()
            assert partial["partial"] is False
            assert partial["last_price"] == 50000
            provenance = await client.get("/api/v1/market/BTCUSDT/provenance")
            assert provenance.status_code == 503
        assert socket.closed
        assert engine.latest("BTCUSDT") is None
        assert engine.supervisor.snapshot().state == "stopped"
        assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task() and not task.done()]

    asyncio.run(scenario())


def test_consumer_failure_exhausts_restart_budget_and_closes_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    async def failed_consumer(_self: MarketWorker) -> None:
        raise ValueError("injected consumer fault")

    monkeypatch.setattr(MarketWorker, "_consume", failed_consumer)

    async def scenario() -> None:
        sockets: list[Socket] = []

        async def connect(_url: str) -> WebSocketConnection:
            socket = Socket()
            sockets.append(socket)
            return socket

        engine = EngineService(("BTCUSDT",), connector=connect, max_restarts=1, poll_interval=0.001)
        app = create_test_app(("BTCUSDT",), service=engine)
        async with app.router.lifespan_context(app):
            await eventually(lambda: engine.supervisor.snapshot().state == "failed")
            async with async_market_client(app) as client:
                health = await client.get("/api/v1/health")
                assert health.status_code == 503
                assert health.json()["status"] == "unavailable"
                assert health.json()["restart_count"] == 1
                assert health.json()["last_error"] is not None
                assert (await client.get("/api/v1/market/BTCUSDT")).status_code == 503
            assert len(sockets) == 2
            assert all(socket.closed for socket in sockets)
        assert not [task for task in asyncio.all_tasks() if task is not asyncio.current_task() and not task.done()]

    asyncio.run(scenario())


def test_stale_data_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    # Leave the exchange timestamp valid while making the receipt stale.
    from collections.abc import Mapping
    from dataclasses import replace

    from quant_engine.market_data import BybitMarketDataAdapter, TickerEvent

    parse = BybitMarketDataAdapter._parse

    def stale_receipt(frame: Mapping[str, object]) -> TickerEvent | None:
        event = parse(frame)
        if event is None:
            return None
        return replace(event, received_at=(datetime.now(UTC) - timedelta(minutes=5)).isoformat())

    monkeypatch.setattr(BybitMarketDataAdapter, "_parse", staticmethod(stale_receipt))

    async def scenario() -> None:
        socket = Socket()

        async def connect(_url: str) -> WebSocketConnection:
            return socket

        engine = EngineService(("BTCUSDT",), connector=connect)
        app = create_test_app(("BTCUSDT",), service=engine, stale_after=1)
        async with app.router.lifespan_context(app):
            socket.ticker()
            await eventually(lambda: engine.latest("BTCUSDT") is not None)
            async with async_market_client(app) as client:
                assert (await client.get("/api/v1/market/BTCUSDT")).status_code == 503
                assert (await client.get("/api/v1/health")).json()["ready"] is False

    asyncio.run(scenario())


def test_offline_schema_and_config_guard() -> None:
    app = create_test_app(("BTCUSDT",))
    schema = app.openapi()
    assert set(schema["paths"]) == {
        "/api/v1/backtests",
        "/api/v1/backtests/{id}",
        "/api/v1/performance",
        "/api/v1/health",
        "/api/v1/instruments",
        "/api/v1/strategies",
        "/api/v1/market/{symbol}",
        "/api/v1/market/{symbol}/instrument",
        "/api/v1/market/{symbol}/orderbook",
        "/api/v1/market/{symbol}/liquidations",
        "/api/v1/market/{symbol}/trades",
        "/api/v1/market/{symbol}/venue-evidence",
        "/api/v1/market/{symbol}/provenance",
        "/api/v1/research/strategy-evidence",
        "/api/v1/research/strategies",
        "/api/v1/research/strategies/{strategy_id}/{version}",
        "/api/v1/research/strategy-performance/{dataset_version}/{strategy_id}/{version}",
        "/api/v1/research/strategy-backtests",
        "/api/v1/research/factors",
        "/api/v1/research/candidates",
        "/api/v1/research/candidate-validations",
        "/api/v1/research/model-evaluations",
        "/api/v1/research/scheduled-reviews",
        "/api/v1/research/reports/{kind}/{report_sha256}",
    }
    assert set(schema["paths"]["/api/v1/research/strategy-backtests"]) == {"post"}
    assert set(schema["paths"]["/api/v1/research/candidate-validations"]) == {"post"}
    assert set(schema["paths"]["/api/v1/research/scheduled-reviews"]) == {"get"}
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    for methods in schema["paths"].values():
        for route in methods.values():
            assert route["security"] == [{"HTTPBearer": []}]
            assert {"401", "403"} <= route["responses"].keys()
    assert all(
        set(schema["paths"][path]) == {"get"}
        for path in schema["paths"]
        if path.startswith(("/api/v1/market/", "/api/v1/research/strategies")) or "strategy-performance" in path
    )
    assert "HealthResponse" in schema["components"]["schemas"]
    assert loopback_host("127.0.0.1") == "127.0.0.1"
    assert loopback_host("::1") == "::1"
    for host in ("0.0.0.0", "example.com", "192.168.1.2"):
        with pytest.raises(argparse.ArgumentTypeError):
            loopback_host(host)
    for symbols in ((), ("",), ("BTC/USDT",)):
        with pytest.raises(ValueError):
            create_test_app(symbols)
    for stale_after in (0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            create_test_app(("BTCUSDT",), stale_after=stale_after)


def test_market_and_research_authenticate_before_reading_the_body() -> None:
    async def verify() -> None:
        app = create_test_app(("BTCUSDT",))
        transport = httpx.ASGITransport(app=app)
        streamed = False

        async def untrusted_body() -> AsyncIterator[bytes]:
            nonlocal streamed
            streamed = True
            yield b"invalid json"

        async with httpx.AsyncClient(transport=transport, base_url=f"http://{MARKET_AUTHORITY}") as client:
            for route in ("/api/v1/health", "/api/v1/market/BTCUSDT", "/api/v1/research/strategies"):
                assert (await client.get(route)).status_code == 401
            research = "/api/v1/research/strategy-evidence"
            assert (await client.post(research, content=untrusted_body())).status_code == 401
            assert not streamed
            assert (await client.get("/api/v1/health", headers={"Authorization": "Bearer wrong"})).status_code == 401
            duplicate = list(MARKET_HEADERS.items()) + [("Authorization", "Bearer wrong")]
            assert (await client.get("/api/v1/health", headers=duplicate)).status_code == 401
            for forbidden in ({"Origin": f"http://{MARKET_AUTHORITY}"}, {"Host": "foreign.invalid"}):
                assert (await client.post(research, headers=MARKET_HEADERS | forbidden)).status_code == 403
            assert (await client.get("/api/v1/research/strategies", headers=MARKET_HEADERS)).status_code == 200
            assert (await client.get("/openapi.json", headers=MARKET_HEADERS)).status_code == 404

    asyncio.run(verify())


@pytest.mark.parametrize("offset", [-300, 300])
def test_exchange_timestamp_age_rejected(offset: int) -> None:
    async def scenario() -> None:
        socket = Socket()

        async def connect(_url: str) -> WebSocketConnection:
            return socket

        engine = EngineService(("BTCUSDT",), connector=connect)
        app = create_test_app(("BTCUSDT",), service=engine)
        async with app.router.lifespan_context(app):
            socket.ticker(timestamp=int((datetime.now(UTC).timestamp() + offset) * 1000))
            if offset < 0:
                await eventually(lambda: engine.latest("BTCUSDT") is not None)
            else:
                await eventually(
                    lambda: (market := engine.supervisor.snapshot().market_data) is not None and market.discarded == 1
                )
                assert engine.latest("BTCUSDT") is None
            async with async_market_client(app) as client:
                assert (await client.get("/api/v1/health")).status_code == 503
                assert (await client.get("/api/v1/market/BTCUSDT")).status_code == 503

    asyncio.run(scenario())


def test_extreme_exchange_timestamp_discarded_before_http() -> None:
    async def scenario() -> None:
        socket = Socket()

        async def connect(_url: str) -> WebSocketConnection:
            return socket

        engine = EngineService(("BTCUSDT",), connector=connect)
        app = create_test_app(("BTCUSDT",), service=engine)
        async with app.router.lifespan_context(app):
            socket.ticker(timestamp=10**400)
            await eventually(
                lambda: (market := engine.supervisor.snapshot().market_data) is not None and market.discarded == 1
            )
            async with async_market_client(app) as client:
                assert (await client.get("/api/v1/health")).status_code == 503
                assert (await client.get("/api/v1/market/BTCUSDT")).status_code == 503
            assert engine.latest("BTCUSDT") is None

    asyncio.run(scenario())
