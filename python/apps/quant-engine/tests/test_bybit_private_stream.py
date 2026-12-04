"""Offline Bybit private WebSocket owner and durable reconciliation checks."""

import asyncio
import hashlib
import hmac
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from http import HTTPStatus
from itertools import pairwise
from pathlib import Path
from threading import Event
from time import time_ns

import pytest
from alembic import command
from alembic.config import Config
from quant_data.commands import CommandState, Environment, OrderCommand, OrderType, RiskCode, Side
from quant_data.ledger import CommandLedger
from quant_data.reconciliation_store import ReconciliationEvidence
from quant_engine import bybit_private_stream
from quant_engine.bybit_private_stream import BybitPrivateStream
from quant_engine.bybit_profiles import TrustedBybitProfile
from quant_engine.bybit_session import BybitSession, BybitSessionUnavailable
from quant_engine.market_data import WebSocketConnection
from quant_execution.bybit_http_provider import BybitCredential, BybitReadOnlyProvider
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from websockets.asyncio.server import ServerConnection, serve
from websockets.http11 import Request, Response

_ROOT = Path(__file__).resolve().parents[3] / "packages" / "quant-data"
_SECRET = b"fixture-private-stream-signing-data"
_KEY = "fixture-stream-key"


class _Resolver:
    def resolve(self, profile_ref: str) -> BybitCredential:
        assert profile_ref == "private-fixture"
        return BybitCredential(_KEY, _SECRET)


@dataclass
class _Socket:
    reject_auth: bool = False
    answer_pings: bool = True
    incoming: asyncio.Queue[str | None] = field(default_factory=asyncio.Queue)
    subscribed: list[str] = field(default_factory=list)
    auth_signature_verified: bool = False

    def frame(self, message: dict[str, object]) -> None:
        self.incoming.put_nowait(json.dumps(message))

    async def send(self, data: str) -> None:
        packet = json.loads(data)
        op = packet["op"]
        if op == "auth":
            key, expires, signature = packet["args"]
            expected = hmac.new(_SECRET, f"GET/realtime{expires}".encode(), hashlib.sha256).hexdigest()
            self.auth_signature_verified = key == _KEY and hmac.compare_digest(signature, expected)
            self.frame({"op": "auth", "success": not self.reject_auth})
        elif op == "subscribe":
            self.subscribed.extend(packet["args"])
            self.frame({"op": "subscribe", "success": True})
        elif op == "ping" and self.answer_pings:
            self.frame({"op": "pong", "req_id": packet["req_id"]})

    async def recv(self) -> str:
        message = await self.incoming.get()
        if message is None:
            raise ConnectionError("fixture disconnect")
        return message

    async def close(self) -> None:
        self.incoming.put_nowait(None)


def _provider(responder: Callable[[str], dict[str, object]] | None = None) -> BybitReadOnlyProvider:
    class Transport:
        def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
            if url.endswith("/v5/user/query-api"):
                report: dict[str, object] = {"userID": "81234567"}
            else:
                assert responder is not None
                report = responder(url)
            return json.dumps({"retCode": 0, "result": report}).encode()

    return BybitReadOnlyProvider(_Resolver(), Transport())


def _session(tmp_path: Path):
    database = tmp_path / "private.sqlite"
    config = Config(str(_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    session = BybitSession(
        sessions,
        session_id="private-session",
        account_ref="private-account",
        profile=TrustedBybitProfile("private-fixture", "81234567"),
        config_fingerprint="a" * 64,
    )
    session.open()
    return session, CommandLedger(sessions), engine


async def _until(predicate: Callable[[], bool]) -> None:
    async with asyncio.timeout(5):
        while not predicate():
            await asyncio.sleep(0.005)


def test_authenticated_private_reconciliation_and_disconnect_fence(tmp_path: Path) -> None:
    session, ledger, engine = _session(tmp_path)
    now_ns = time_ns()
    session.record_reconciliation(
        ReconciliationEvidence("private-session", 1, {"equity": "1000"}, [], [], [], True, now_ns)
    )
    session.activate(1, now_ns)
    record = ledger.admit_native(
        OrderCommand(
            Environment.TESTNET,
            "private-account",
            "request",
            "BTCUSDT",
            Side.BUY,
            OrderType.LIMIT,
            Decimal(1),
            Decimal(100),
        ),
        "private-session",
        0,
        1,
        True,
        RiskCode.APPROVED,
        risk_book_version=ledger.native_risk_book("private-session", "private-account", 0, 1, now_ns).version,
        policy_fingerprint="b" * 64,
        context_fingerprint="c" * 64,
        evaluated_at_ns=now_ns,
        expires_at_ns=now_ns + 20_000_000_000,
        reservation_price=Decimal(100),
    )
    assert ledger.claim_native_dispatch(record.id, "private-session", 0, 1, now_ns + 1)[0]

    order = {
        "category": "linear",
        "orderId": "venue-1",
        "orderLinkId": record.native_client_order_id,
        "symbol": "BTCUSDT",
        "side": "Buy",
        "qty": "1",
        "cumExecQty": "1",
        "orderStatus": "Filled",
        "updatedTime": str(now_ns // 1_000_000 + 1),
        "ignored_secret_like_field": "ignored-value",
    }
    execution = {
        "category": "linear",
        "orderId": "venue-1",
        "orderLinkId": record.native_client_order_id,
        "symbol": "BTCUSDT",
        "side": "Buy",
        "execId": "trade-1",
        "execType": "Trade",
        "execQty": "1",
        "execPrice": "100",
        "execTime": str(now_ns // 1_000_000 + 1),
    }

    pause_read = Event()
    read_started = Event()
    release_read = Event()

    def responder(url: str) -> dict[str, object]:
        if url.endswith("/wallet-balance"):
            if pause_read.is_set():
                read_started.set()
                assert release_read.wait(5), "fixture read was not released"
            return {"list": [{"accountType": "UNIFIED", "totalEquity": "1000", "totalAvailableBalance": "900"}]}
        rows: list[object] = []
        if url.endswith("/order/history"):
            rows.append(order)
        if url.endswith("/execution/list"):
            rows.append(execution)
        return {"category": "linear", "list": rows}

    async def scenario() -> None:
        sockets: list[_Socket] = []

        async def connect(url: str) -> WebSocketConnection:
            assert url == "wss://stream-testnet.bybit.com/v5/private"
            socket = _Socket()
            sockets.append(socket)
            return socket

        stream = BybitPrivateStream(session, _provider(responder), connector=connect, retry_seconds=0.01)
        await stream.start()
        try:
            await _until(lambda: stream.health().healthy)
            assert sockets[0].auth_signature_verified
            assert sockets[0].subscribed == ["order.linear", "execution.linear"]
            assert ledger.get(record.id).state is CommandState.RECONCILIATION_REQUIRED
            sockets[0].frame({"topic": "order.linear", "data": [order]})
            sockets[0].frame({"topic": "execution.linear", "data": [execution]})
            await _until(lambda: stream.health().queued_events == 2)
            evidence = await stream.reconcile()
            assert evidence.complete
            assert stream.health().queued_events == 0
            assert ledger.get(record.id).state is CommandState.FILLED
            with engine.connect() as connection:
                rows = connection.execute(text("SELECT event_type, payload_json FROM native_execution_events")).all()
            assert {row.event_type for row in rows} == {"order", "execution"}
            assert all("ignored-value" not in row.payload_json for row in rows)

            session.activate(2, time_ns())
            assert not session.status().protected
            sockets[0].frame({"topic": "execution.linear", "data": [execution]})
            await _until(lambda: stream.health().queued_events == 1 and session.status().protected)
            assert session.status().protected
            pause_read.set()
            joining = asyncio.create_task(stream.reconcile())
            try:
                await _until(read_started.is_set)
                sockets[0].frame({"topic": "order.linear", "data": [order]})
                await _until(lambda: stream.health().queued_events == 2)
            finally:
                pause_read.clear()
                release_read.set()
            with pytest.raises(BybitSessionUnavailable, match="private_reconciliation_failed"):
                await joining
            assert session.status().reconciliation_revision == 2
            assert (await stream.reconcile()).complete
            with engine.connect() as connection:
                assert connection.execute(text("SELECT count(*) FROM native_execution_events")).scalar_one() == 2
            session.activate(3, time_ns())
            await sockets[0].close()
            await _until(lambda: len(sockets) >= 2 and stream.health().healthy)
            assert stream.health().generation == 2
            assert stream.health().reconnects == 1
            assert session.status().protected
        finally:
            await stream.close()
        assert not stream.health().healthy
        assert session.status().protected

    try:
        asyncio.run(scenario())
    finally:
        engine.dispose()


@pytest.mark.parametrize("fault", ["auth", "heartbeat", "overflow"])
def test_private_stream_faults_revoke_health_and_preserve_protection(tmp_path: Path, fault: str) -> None:
    session, _, engine = _session(tmp_path)

    async def scenario() -> None:
        sockets: list[_Socket] = []

        async def connect(_: str) -> WebSocketConnection:
            socket = _Socket(reject_auth=fault == "auth", answer_pings=fault != "heartbeat")
            sockets.append(socket)
            return socket

        stream = BybitPrivateStream(
            session,
            _provider(),
            connector=connect,
            capacity=1,
            heartbeat_seconds=0.15,
            io_timeout=0.15,
            retry_seconds=1,
        )
        await stream.start()
        try:
            if fault == "overflow":
                await _until(lambda: stream.health().healthy)
                order = {
                    "category": "linear",
                    "orderId": "venue",
                    "orderLinkId": "",
                    "symbol": "BTCUSDT",
                    "side": "Buy",
                    "qty": "1",
                    "cumExecQty": "0",
                    "orderStatus": "New",
                    "updatedTime": "100000",
                }
                sockets[0].frame({"topic": "order.linear", "data": [order, order]})
            await _until(lambda: stream.health().reconnects >= 1)
            assert not stream.health().healthy
            assert stream.health().queued_events == 0
            assert session.status().protected
            if fault == "auth":
                assert sockets[0].subscribed == []
            else:
                assert stream.health().generation == 2
        finally:
            await stream.close()

    try:
        asyncio.run(scenario())
    finally:
        engine.dispose()


@pytest.mark.parametrize("status", [HTTPStatus.TOO_MANY_REQUESTS, HTTPStatus.FORBIDDEN])
def test_private_websocket_upgrade_honors_rate_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: HTTPStatus
) -> None:
    session, _, engine = _session(tmp_path)

    async def scenario() -> None:
        attempts: list[float] = []
        clock = asyncio.get_running_loop().time

        def reject_first(socket: ServerConnection, request: Request) -> Response | None:
            assert request.path == "/v5/private"
            attempts.append(clock())
            if len(attempts) != 1:
                return None
            body = "Access too frequent" if status == HTTPStatus.FORBIDDEN else "Limited"
            reply = socket.respond(status, body)
            reply.headers["Retry-After"] = "1"
            return reply

        async def authenticate(socket: ServerConnection) -> None:
            assert json.loads(await socket.recv())["op"] == "auth"
            await socket.send(json.dumps({"op": "auth", "success": True}))
            assert json.loads(await socket.recv())["op"] == "subscribe"
            await socket.send(json.dumps({"op": "subscribe", "success": True}))
            await socket.wait_closed()

        async with serve(authenticate, "127.0.0.1", 0, process_request=reject_first) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            monkeypatch.setitem(bybit_private_stream._ENDPOINTS, "testnet", f"ws://127.0.0.1:{port}/v5/private")
            stream = BybitPrivateStream(session, _provider(), retry_seconds=0.02)
            await stream.start()
            try:
                await _until(lambda: stream.health().reconnects == 1)
                assert stream.health().reason == "private_stream_rate_limited"
                assert not stream.health().healthy
                assert session.status().protected
                if status == HTTPStatus.FORBIDDEN:
                    await asyncio.sleep(0.1)
                    assert len(attempts) == 1
                else:
                    await _until(lambda: stream.health().healthy)
                    assert len(attempts) == 2
                    assert attempts[1] - attempts[0] >= 1
                    assert stream.health().reason is None
                    assert session.status().protected
            finally:
                await asyncio.wait_for(stream.close(), 1)

    try:
        asyncio.run(scenario())
    finally:
        engine.dispose()


def test_private_websocket_flaps_keep_exponential_backoff(tmp_path: Path) -> None:
    session, _, engine = _session(tmp_path)

    class FlappingSocket(_Socket):
        async def send(self, data: str) -> None:
            await super().send(data)
            if json.loads(data)["op"] == "subscribe":
                await self.close()

    async def scenario() -> None:
        started: list[float] = []

        async def connect(_: str) -> WebSocketConnection:
            started.append(asyncio.get_running_loop().time())
            return FlappingSocket()

        stream = BybitPrivateStream(session, _provider(), connector=connect, retry_seconds=0.05)
        await stream.start()
        try:
            await _until(lambda: len(started) >= 4)
            gaps = [second - first for first, second in pairwise(started)]
            assert gaps[0] >= 0.05
            assert gaps[1] >= 0.1
            assert gaps[2] >= 0.2
            assert session.status().protected
        finally:
            await stream.close()

    try:
        asyncio.run(scenario())
    finally:
        engine.dispose()
