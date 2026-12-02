"""Verify public market and research connections through the Bybit wire boundary."""

import asyncio
import json
import sys
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from time import time_ns

import pytest
from quant_engine import research_cli
from quant_engine.market_data import BybitMarketDataAdapter, WebSocketConnection, _connect
from websockets.asyncio.server import ServerConnection, serve
from websockets.http11 import Request, Response

_PATH = "/v5/public/linear"


def _ticker() -> str:
    return json.dumps(
        {
            "topic": "tickers.BTCUSDT",
            "type": "snapshot",
            "ts": time_ns() // 1_000_000,
            "data": {"symbol": "BTCUSDT", "lastPrice": "100"},
        }
    )


async def _until(predicate: Callable[[], bool]) -> None:
    async with asyncio.timeout(5):
        while not predicate():
            await asyncio.sleep(0.005)


async def _send_ticker(socket: ServerConnection) -> None:
    assert json.loads(await socket.recv()) == {"op": "subscribe", "args": ["tickers.BTCUSDT"]}
    await socket.send(_ticker())
    await socket.wait_closed()


def test_public_worker_honors_retry_after_before_fresh_ticker(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        attempts: list[float] = []
        clock = asyncio.get_running_loop().time

        def reject_first(socket: ServerConnection, request: Request) -> Response | None:
            assert request.path == _PATH
            attempts.append(clock())
            if len(attempts) != 1:
                return None
            reply = socket.respond(HTTPStatus.TOO_MANY_REQUESTS, "Limit fixture")
            reply.headers["Retry-After"] = "1"
            return reply

        async with serve(_send_ticker, "127.0.0.1", 0, process_request=reject_first) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            monkeypatch.setattr(BybitMarketDataAdapter, "TESTNET_URL", f"ws://127.0.0.1:{port}{_PATH}")
            adapter = BybitMarketDataAdapter(jitter=lambda: 0)
            await adapter.start(["BTCUSDT"])
            try:
                await _until(lambda: adapter.health().reconnects == 1)
                assert adapter.health().state == "rate_limited"
                assert adapter.health().queue_depth == 0
                ticker = await asyncio.wait_for(adapter.next_event(), 4)
                assert adapter.is_current(ticker)
                assert len(attempts) == 2 and attempts[1] - attempts[0] >= 1
                assert adapter.health().state == "connected"
            finally:
                await adapter.close()

    asyncio.run(scenario())


def test_public_worker_stops_during_frequency_ban(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        attempts = 0
        delays: asyncio.Queue[float] = asyncio.Queue()

        def banned(socket: ServerConnection, request: Request) -> Response:
            nonlocal attempts
            assert request.path == _PATH
            attempts += 1
            reply = socket.respond(HTTPStatus.FORBIDDEN, "Access too frequent")
            reply.headers["Retry-After"] = "1"
            return reply

        async def pause(delay: float) -> None:
            delays.put_nowait(delay)
            await asyncio.sleep(delay)

        async with serve(_send_ticker, "127.0.0.1", 0, process_request=banned) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            monkeypatch.setattr(BybitMarketDataAdapter, "TESTNET_URL", f"ws://127.0.0.1:{port}{_PATH}")
            adapter = BybitMarketDataAdapter(jitter=lambda: 0, sleeper=pause)
            await adapter.start(["BTCUSDT"])
            try:
                assert await asyncio.wait_for(delays.get(), 1) >= 600
                assert adapter.health().state == "rate_limited"
            finally:
                await asyncio.wait_for(adapter.close(), 1)
            assert attempts == 1 and adapter.health().state == "closed"

    asyncio.run(scenario())


def test_public_handshake_refuses_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        paths: list[str] = []

        def redirect(socket: ServerConnection, request: Request) -> Response | None:
            paths.append(request.path)
            if request.path != _PATH:
                return None
            reply = socket.respond(HTTPStatus.FOUND, "Redirect fixture")
            reply.headers["Location"] = "/unexpected"
            return reply

        async def unexpected(socket: ServerConnection) -> None:
            await socket.wait_closed()

        async with serve(unexpected, "127.0.0.1", 0, process_request=redirect) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            endpoint = f"ws://127.0.0.1:{port}{_PATH}"
            monkeypatch.setattr(BybitMarketDataAdapter, "TESTNET_URL", endpoint)
            with pytest.raises(ConnectionError, match="redirect_denied"):
                socket = await _connect(endpoint)
                await socket.close()
        assert paths == [_PATH]

    asyncio.run(scenario())


def test_short_subscriptions_keep_increasing_bounded_backoff() -> None:
    class ShortSocket:
        def __init__(self) -> None:
            self.sent_ticker = False

        async def send(self, _data: str) -> None:
            return

        async def recv(self) -> str:
            if not self.sent_ticker:
                self.sent_ticker = True
                return _ticker()
            raise ConnectionError("fixture disconnect")

        async def close(self) -> None:
            return

    async def scenario() -> None:
        delays: list[float] = []

        async def connect(_: str) -> WebSocketConnection:
            return ShortSocket()

        async def pause(delay: float) -> None:
            delays.append(delay)
            if len(delays) == 3:
                await asyncio.Future()

        adapter = BybitMarketDataAdapter(connector=connect, sleeper=pause, jitter=lambda: 1, max_backoff=1.5)
        await adapter.start(["BTCUSDT"])
        try:
            await _until(lambda: len(delays) == 3)
            assert delays == [0.75, 1.5, 1.5]
            assert adapter.health().parsed == 3
        finally:
            await adapter.close()

    asyncio.run(scenario())


def test_research_tape_observes_origin_cooldown_without_publishing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "tape.json"

    async def scenario() -> None:
        requests: list[str] = []

        def limit(socket: ServerConnection, request: Request) -> Response:
            requests.append(request.path)
            reply = socket.respond(HTTPStatus.TOO_MANY_REQUESTS, "upstream-text-fixture")
            reply.headers["Retry-After"] = "60"
            return reply

        async with serve(_send_ticker, "127.0.0.1", 0, process_request=limit) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            endpoint = f"ws://127.0.0.1:{port}{_PATH}"
            monkeypatch.setattr(BybitMarketDataAdapter, "TESTNET_URL", endpoint)
            with pytest.raises(ConnectionError, match="rate_limited"):
                await _connect(endpoint)
            monkeypatch.setattr(
                sys,
                "argv",
                [
                    "quant-engine-research",
                    "passive-capture",
                    "--symbol",
                    "BTCUSDT",
                    "--dataset-version",
                    "cooldown-fixture",
                    "--duration-sec",
                    "5",
                    "--output",
                    str(output),
                ],
            )
            with pytest.raises(SystemExit) as result:
                await asyncio.to_thread(research_cli.main)
            assert result.value.code == 1
        assert requests == [_PATH]

    asyncio.run(scenario())
    assert not output.exists()
    captured = capsys.readouterr()
    assert "bybit_websocket_rate_limited" in captured.err and "retry" in captured.err
    assert "upstream-text-fixture" not in captured.err and captured.out == ""
