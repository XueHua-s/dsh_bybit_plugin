"""Engine-owned Bybit private transport and reconciliation fence."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from dataclasses import dataclass
from functools import partial
from time import time_ns
from typing import cast

from quant_data.reconciliation_events import NativeEventEvidence
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_http_provider import BybitReconciliationReader
from quant_execution.bybit_report_reader import execution_report, order_report

from .bybit_session import BybitAccountSession, BybitSessionUnavailable
from .bybit_websocket import PRIVATE_MESSAGE_LIMIT as _MAX_FRAME
from .bybit_websocket import BybitWebSocketRateLimited as _PrivateHandshakeLimited
from .bybit_websocket import connect_bybit_websocket
from .market_data import Connector, WebSocketConnection

_ENDPOINTS = {
    "demo": "wss://stream-demo.bybit.com/v5/private",
    "testnet": "wss://stream-testnet.bybit.com/v5/private",
    "mainnet": "wss://stream.bybit.com/v5/private",
}
_TOPICS = ("order.linear", "execution.linear")


async def _connect(url: str, *, proxy_url: str | None = None) -> WebSocketConnection:
    return await connect_bybit_websocket(url, _ENDPOINTS.values(), mode="private", proxy_url=proxy_url)


@dataclass(frozen=True)
class PrivateStreamHealth:
    generation: int | None
    healthy: bool
    queued_events: int
    reconnects: int
    reason: str | None


class BybitPrivateStream:
    """One owner and bounded queue per account generation. No order-entry operations."""

    def __init__(
        self,
        session: BybitAccountSession,
        provider: BybitReconciliationReader,
        *,
        connector: Connector | None = None,
        proxy_url: str | None = None,
        capacity: int = 256,
        heartbeat_seconds: float = 20,
        io_timeout: float = 5,
        retry_seconds: float = 1,
    ) -> None:
        if not 1 <= capacity <= 4096 or not 0 < heartbeat_seconds <= 20:
            raise ValueError("invalid private stream bounds")
        if not 0 < io_timeout <= 10 or not 0 < retry_seconds <= 30:
            raise ValueError("invalid private stream deadlines")
        self._session = session
        self._endpoint = _ENDPOINTS[session.binding().environment]
        self._provider = provider
        self._connector = partial(_connect, proxy_url=proxy_url) if connector is None else connector
        self._capacity = capacity
        self._heartbeat = heartbeat_seconds
        self._timeout = io_timeout
        self._retry = retry_seconds
        self._task: asyncio.Task[None] | None = None
        self._socket: WebSocketConnection | None = None
        self._stop = asyncio.Event()
        self._operation = asyncio.Lock()
        self._events: list[NativeEventEvidence] = []
        self._generation: int | None = None
        self._healthy_since: float | None = None
        self._reconnects = 0
        self._reason: str | None = None

    def health(self) -> PrivateStreamHealth:
        return PrivateStreamHealth(
            self._generation,
            self._healthy_since is not None and not self._stop.is_set(),
            len(self._events),
            self._reconnects,
            self._reason,
        )

    async def start(self) -> None:
        if self._task is not None or self._stop.is_set():
            raise RuntimeError("private_stream_already_started")
        self._generation = (await asyncio.to_thread(self._session.begin_generation)).generation
        self._task = asyncio.create_task(self._run(), name=f"bybit-private-{self._session.binding().environment}")

    async def close(self) -> None:
        self._stop.set()
        if self._socket is not None:
            await self._close_wire(self._socket)
        if self._task is not None:
            await self._task
        async with self._operation:
            pass

    async def reconcile(self) -> ReconciliationRecord:
        """Forward one coherent private buffer and use the existing signed REST join."""
        async with self._operation:
            generation = self._generation
            if self._healthy_since is None or self._stop.is_set() or generation is None:
                raise BybitSessionUnavailable("private_stream_unavailable")
            events = tuple(self._events)
            try:
                evidence = await asyncio.to_thread(
                    self._session.collect_reconciliation,
                    self._provider,
                    private_stream_healthy=True,
                    private_events=events,
                )
                if evidence.generation != generation or not self._current(generation, events):
                    raise BybitSessionUnavailable("private_reconciliation_stale")
                receipt = await asyncio.to_thread(self._session.record_reconciliation, evidence)
                if not self._current(generation, events):
                    raise BybitSessionUnavailable("private_reconciliation_stale")
                del self._events[: len(events)]
                return receipt
            except Exception:  # noqa: BLE001 - provider, protocol and database faults remain redacted
                await asyncio.to_thread(self._session.protect, "private_reconciliation_failed")
                raise BybitSessionUnavailable("private_reconciliation_failed") from None

    def _current(self, generation: int, events: tuple[NativeEventEvidence, ...]) -> bool:
        return (
            self._healthy_since is not None
            and not self._stop.is_set()
            and generation == self._generation
            and tuple(self._events) == events
        )

    async def _run(self) -> None:
        clock = asyncio.get_running_loop().time
        delay = self._retry
        while not self._stop.is_set():
            cooldown = 0.0
            try:
                await self._connection()
            except _PrivateHandshakeLimited as exc:
                self._reason = "private_stream_rate_limited"
                cooldown = exc.delay_seconds
            except Exception:  # noqa: BLE001 - never surface raw socket or auth errors
                self._reason = "private_stream_interrupted"
            finally:
                healthy_since = self._healthy_since
                self._healthy_since = None
                self._events.clear()
                if healthy_since is not None:
                    if clock() - healthy_since >= self._heartbeat:
                        delay = self._retry
                    try:
                        restarted = await asyncio.to_thread(self._session.begin_generation)
                        self._generation = restarted.generation
                    except Exception:  # noqa: BLE001 - fail closed on durable fencing failure
                        self._reason = "private_generation_fence_failed"
                        self._stop.set()
                if self._socket is not None:
                    await self._close_wire(self._socket)
                    self._socket = None
            if self._stop.is_set():
                return
            self._reconnects += 1
            try:
                await asyncio.wait_for(self._stop.wait(), max(delay, cooldown))
            except TimeoutError:
                delay = min(delay * 2, 30)

    async def _connection(self) -> None:
        credential = await asyncio.to_thread(self._provider.verified_stream_credential, self._session.binding())
        if self._stop.is_set():
            return
        socket = await asyncio.wait_for(self._connector(self._endpoint), self._timeout)
        self._socket = socket
        if self._stop.is_set():
            return
        expires = time_ns() // 1_000_000 + 5_000
        signature = hmac.new(credential.api_secret, f"GET/realtime{expires}".encode(), hashlib.sha256).hexdigest()
        await self._send(socket, {"op": "auth", "args": [credential.api_key, expires, signature]})
        del credential, signature
        await self._ack(socket, "auth")
        await self._send(socket, {"op": "subscribe", "args": list(_TOPICS)})
        await self._ack(socket, "subscribe")
        self._healthy_since = asyncio.get_running_loop().time()
        self._reason = None
        await self._listen(socket)

    async def _ack(self, socket: WebSocketConnection, operation: str) -> None:
        clock = asyncio.get_running_loop().time
        deadline = clock() + self._timeout
        while True:
            frame = await _receive(socket, max(0, deadline - clock()))
            if frame.get("op") == operation and frame.get("success") is True:
                return
            if operation != "subscribe" or "topic" not in frame:
                raise BybitSessionUnavailable("private_handshake_refused")
            await self._buffer(frame)

    async def _send(self, socket: WebSocketConnection, message: dict[str, object]) -> None:
        await asyncio.wait_for(socket.send(json.dumps(message)), self._timeout)

    async def _listen(self, socket: WebSocketConnection) -> None:
        clock = asyncio.get_running_loop().time
        deadline = clock() + self._heartbeat
        waiting_for_pong = False
        while not self._stop.is_set():
            try:
                frame = await _receive(socket, max(0, deadline - clock()))
            except TimeoutError:
                if waiting_for_pong:
                    raise
                await self._send(socket, {"op": "ping", "req_id": "private-heartbeat"})
                waiting_for_pong = True
                deadline = clock() + self._timeout
                continue
            if frame.get("op") == "pong" and frame.get("req_id") == "private-heartbeat" and waiting_for_pong:
                waiting_for_pong = False
                deadline = clock() + self._heartbeat
                continue
            await self._buffer(frame)

    async def _buffer(self, frame: dict[str, object]) -> None:
        events = _events_from(frame)
        if len(self._events) + len(events) > self._capacity:
            raise BybitSessionUnavailable("private_event_overflow")
        needs_protection = not self._events and not self._session.status().protected
        self._events.extend(events)
        if needs_protection:
            await asyncio.to_thread(self._session.protect, "private_reconciliation_pending")

    async def _close_wire(self, socket: WebSocketConnection) -> None:
        try:
            await asyncio.wait_for(socket.close(), self._timeout)
        except Exception:  # noqa: BLE001 - closing diagnostics must not leak wire details
            return


async def _receive(socket: WebSocketConnection, timeout: float) -> dict[str, object]:
    message = await asyncio.wait_for(socket.recv(), timeout)
    if len(message) > _MAX_FRAME or (isinstance(message, str) and len(message.encode()) > _MAX_FRAME):
        raise BybitSessionUnavailable("private_frame_too_large")
    frame: object = json.loads(message)
    if not isinstance(frame, dict):
        raise BybitSessionUnavailable("private_frame_invalid")
    return cast(dict[str, object], frame)


def _events_from(frame: dict[str, object]) -> list[NativeEventEvidence]:
    topic = frame.get("topic")
    if topic not in _TOPICS and topic not in ("order", "execution"):
        raise BybitSessionUnavailable("private_topic_invalid")
    data = frame.get("data")
    if not isinstance(data, list) or not data or len(data) > 4096:
        raise BybitSessionUnavailable("private_events_invalid")
    order = topic in ("order", "order.linear")
    events: list[NativeEventEvidence] = []
    for row in data:
        if not isinstance(row, dict) or row.get("category") != "linear":
            raise BybitSessionUnavailable("private_category_invalid")
        report = order_report(row) if order else execution_report(row)
        events.append(
            NativeEventEvidence(
                event_id="ws:" + cast(str, report["event_id"]),
                event_type="order" if order else "execution",
                state=cast(str, report["status"]) if order else "TRADE",
                occurred_at_ns=cast(int, report["timestamp_ns"]),
                payload=report,
                client_order_id=cast(str | None, report["client_order_id"]),
                venue_order_id=cast(str, report["venue_order_id"]),
            )
        )
    return events
