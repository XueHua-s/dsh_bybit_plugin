"""Run the Demo CLI, its signed reads, private stream and authenticated listener."""

import asyncio
import hashlib
import hmac
import json
import os
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, closing, contextmanager
from email.message import Message
from functools import partial
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import Request

import httpx
import pytest
from quant_engine.bybit_demo_owner import main
from quant_engine.market_data import WebSocketConnection
from quant_execution.bybit_preflight import BybitRestEndpoint
from quant_execution.bybit_read_transport import UrllibReadTransport
from test_bybit_owner_process import (
    _COLD_START_TIMEOUT_SECONDS,
    _database,
    _drain_until_shutdown,
    _process_environment,
    _Transport,
    _until,
)
from test_operator_telemetry import await_metrics, counts, gauge, receiver
from test_paper_capability_process import fetch_capability, free_port

_SESSION = "demo-owner-fixture"
_PROFILE = "demo-profile-fixture"
_UID = "593712"
_KEY = "fixture-demo-key"
_SECRET = b"fixture-demo-secret-bytes"
_DROP = "close-demo-stream"
_DENY = "refuse-demo-account-reports"
_REST = "https://api-demo.bybit.com"
_WIRE = "wss://stream-demo.bybit.com/v5/private"
_FLAGS_DIRECTORY = "BYBIT_TEST_DEMO_FLAGS"
_OWNER_TIMEOUT = _COLD_START_TIMEOUT_SECONDS
_until_demo = partial(_until, timeout=_OWNER_TIMEOUT)


class _DemoTransport(_Transport):
    def __init__(self, flags: Path) -> None:
        self._flags = flags

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        path = urlsplit(url).path
        assert url == _REST + path and 0 < timeout_seconds <= 5
        timestamp = headers["X-BAPI-TIMESTAMP"]
        message = timestamp + _KEY + headers["X-BAPI-RECV-WINDOW"] + query
        signature = hmac.new(_SECRET, message.encode(), hashlib.sha256).hexdigest()
        assert headers["X-BAPI-API-KEY"] == _KEY and hmac.compare_digest(headers["X-BAPI-SIGN"], signature)
        if path == "/v5/user/query-api":
            result = {"userID": int(_UID), "parentUid": "326518", "uta": 1, "apiKey": _KEY}
            return json.dumps({"retCode": 0, "result": result}).encode()
        assert path in {
            "/v5/account/wallet-balance",
            "/v5/position/list",
            "/v5/order/realtime",
            "/v5/order/history",
            "/v5/execution/list",
            "/v5/account/transaction-log",
        }
        if path == "/v5/account/wallet-balance":
            if (self._flags / _DENY).exists():
                return b'{"retCode":10006,"retMsg":"fixture-rate-limited"}'
            # Reuse the shared owner fixture's exact Unified wallet shape.
            from test_bybit_owner_process import _FIXTURE

            return super().get(url, query, {"X-BAPI-API-KEY": _FIXTURE["api_key"]}, timeout_seconds)
        if path == "/v5/position/list":
            position = {
                "symbol": "BTCUSDT",
                "side": "Buy",
                "size": "0.002",
                "avgPrice": "49500.25",
                "updatedTime": str(time.time_ns() // 1_000_000),
                "positionIdx": 0,
                "takeProfit": "52000",
                "stopLoss": "48000",
            }
            return json.dumps({"retCode": 0, "result": {"category": "linear", "list": [position]}}).encode()
        if path == "/v5/order/realtime":
            order = {
                "category": "linear",
                "orderId": "venue-outside-order",
                "orderLinkId": "",
                "symbol": "BTCUSDT",
                "side": "Buy",
                "qty": "0.001",
                "cumExecQty": "0",
                "price": "50000",
                "orderType": "Limit",
                "orderStatus": "New",
                "reduceOnly": False,
                # The venue only updates this timestamp when the order changes.
                "updatedTime": "1735689600000",
            }
            stop = {
                **order,
                "orderId": "venue-outside-stop",
                "side": "Sell",
                "price": "47950",
                "orderStatus": "Untriggered",
                "reduceOnly": True,
                "stopOrderType": "StopLoss",
                "triggerPrice": "48000.25",
                "triggerBy": "MarkPrice",
                "triggerDirection": 2,
            }
            order.update(triggerPrice="0.00", triggerBy="LastPrice", triggerDirection=0, stopOrderType="UNKNOWN")
            return json.dumps({"retCode": 0, "result": {"category": "linear", "list": [order, stop]}}).encode()
        return b'{"retCode":0,"result":{"category":"linear","list":[]}}'


class _FixtureResponse(BytesIO):
    def __init__(self, body: bytes) -> None:
        super().__init__(body)
        self.headers = Message()
        if b'"retCode":10006' in body:
            self.headers["X-Bapi-Limit-Reset-Timestamp"] = str(time.time_ns() // 1_000_000 + 2_000)


class _DemoOpener:
    def __init__(self, flags: Path) -> None:
        self._transport = _DemoTransport(flags)

    def open(self, request: Request, timeout: float) -> _FixtureResponse:
        assert request.get_method() == "GET"
        url = urlsplit(request.full_url)
        headers = {name.upper(): value for name, value in request.header_items()}
        result = self._transport.get(f"{url.scheme}://{url.netloc}{url.path}", url.query, headers, timeout)
        return _FixtureResponse(result)


class _DemoSocket:
    def __init__(self, flags: Path, first: bool) -> None:
        self._flags = flags
        self._first = first
        self._closed = False
        self._subscribed = False
        self._responses: asyncio.Queue[str] = asyncio.Queue()

    async def send(self, data: str) -> None:
        packet = json.loads(data)
        if packet["op"] == "auth":
            key, expires, signature = packet["args"]
            expected = hmac.new(_SECRET, f"GET/realtime{expires}".encode(), hashlib.sha256).hexdigest()
            assert key == _KEY and hmac.compare_digest(signature, expected)
        elif packet["op"] == "subscribe":
            assert packet["args"] == ["order.linear", "execution.linear"]
            self._subscribed = True
        elif packet["op"] == "ping":
            self._responses.put_nowait(json.dumps({"op": "pong", "req_id": packet["req_id"]}))
            return
        else:
            raise AssertionError("unexpected Demo private-stream message")
        self._responses.put_nowait(json.dumps({"op": packet["op"], "success": True}))

    async def recv(self) -> str:
        while not self._closed:
            if not self._responses.empty():
                return self._responses.get_nowait()
            if self._first and self._subscribed and (self._flags / _DROP).exists():
                break
            await asyncio.sleep(0.01)
        raise ConnectionError("Demo fixture stream closed")

    async def close(self) -> None:
        self._closed = True


@contextmanager
def _owner(
    database: Path | str,
    endpoint: Path,
    port: int,
    *,
    frame: dict[str, object],
    uid: str = _UID,
    telemetry_port: int | None = None,
    script: str = __file__,
    order: dict[str, object] | None = None,
    action_flag: str = "--approved-order-fd",
    flags: Path | None = None,
    extra: tuple[str, ...] = (),
) -> Iterator[subprocess.Popen[bytes]]:
    postgres = isinstance(database, str)
    if flags is None:
        assert isinstance(database, Path)
        flags = database.parent
    read_fd, write_fd = os.pipe()
    with ExitStack() as pipes, closing(os.fdopen(read_fd, "rb")), closing(os.fdopen(write_fd, "wb")) as writer:
        command = [
            sys.executable,
            script,
            "--postgres-service" if postgres else "--database",
            str(database),
            "--session",
            _SESSION,
            "--account-ref",
            "demo-alias-fixture",
            "--profile-ref",
            _PROFILE,
            "--expected-uid",
            uid,
            "--expected-parent-uid",
            "326518",
            "--credentials-fd",
            str(read_fd),
            "--status-capability-socket",
            str(endpoint),
            "--status-port",
            str(port),
            "--reconcile-interval",
            "0.1",
        ]
        if telemetry_port is not None:
            command.extend(("--telemetry-port", str(telemetry_port)))
        command.extend(extra)
        descriptors = (read_fd,)
        if order is not None:
            approved, outbound = os.pipe()
            pipes.callback(os.close, approved)
            with closing(os.fdopen(outbound, "wb", buffering=0)) as frame_pipe:
                frame_pipe.write(json.dumps(order).encode())
            command.extend((action_flag, str(approved), "--native-symbol", "BTCUSDT"))
            descriptors += (approved,)
        worker = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            pass_fds=descriptors,
            env={**_process_environment(postgres), _FLAGS_DIRECTORY: str(flags)},
            bufsize=0,
        )
        writer.write(json.dumps(frame).encode())
    try:
        yield worker
    finally:
        if worker.poll() is None:
            worker.kill()
        worker.communicate(timeout=5)


def _frame() -> dict[str, object]:
    return {"environment": "demo", "profile_ref": _PROFILE, "api_key": _KEY, "api_secret": _SECRET.decode()}


def _wait_status(client: httpx.Client, match: Callable[[dict[str, object]], bool]) -> dict[str, object]:
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        response = client.get("/api/v1/demo/status")
        if response.status_code == 200 and match(value := response.json()):
            return value
        time.sleep(0.02)
    raise AssertionError("Demo owner did not produce the expected capability status")


def test_demo_owner_reconciles_fails_closed_reconnects_and_exports_metrics(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with TemporaryDirectory(prefix="bqd-", dir=Path("/tmp").resolve()) as local, receiver() as (collector, batches):
        socket_path = Path(local) / "private" / "observe.sock"
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        with _owner(database, socket_path, port, frame=_frame(), telemetry_port=collector) as worker:
            _until_demo(worker, lambda row: row.get("ready") is True)
            with _drain_until_shutdown(worker) as logs:
                token = fetch_capability(socket_path, _SESSION, origin, environment="demo")
                with pytest.raises(ValueError, match="broker_refused"):
                    fetch_capability(socket_path, _SESSION, origin, environment="testnet")
                with httpx.Client(
                    base_url=origin, headers={"Authorization": f"Bearer {token}"}, trust_env=False
                ) as client:
                    first = _wait_status(client, lambda row: row.get("ready") is True)
                    assert first["protected"] and first["environment"] == "demo"
                    assert first["generation"] == 1
                    book = client.get("/api/v1/demo/book").json()
                    orders = {order["order_id"]: order for order in book["orders"]}
                    assert book["account_equity_usd"] == "100"
                    assert book["positions"][0]["average_entry_price"] == "49500.25"
                    assert book["positions"][0]["take_profit"] == "52000"
                    ordinary = orders["venue-outside-order"]
                    assert ordinary["limit_price"] == "50000"
                    assert "trigger_price" not in ordinary and "trigger_basis" not in ordinary
                    conditional = orders["venue-outside-stop"]
                    assert conditional["state"] == "conditional" and conditional["reduce_only"] is True
                    assert conditional["trigger_price"] == "48000.25"
                    assert conditional["trigger_basis"] == "MarkPrice"
                    assert conditional["trigger_direction"] == "fall"
                    assert conditional["stop_order_type"] == "StopLoss"
                    # The routes can read different reconciliation revisions.
                    projected_orders = client.get("/api/v1/orders").json()["orders"]
                    assert sorted(projected_orders, key=lambda row: row["order_id"]) == sorted(
                        book["orders"], key=lambda row: row["order_id"]
                    )
                    journal = client.get("/api/v1/events")
                    assert journal.status_code == 200 and journal.json()["status"]["protected"]
                    if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1":
                        result = subprocess.run(
                            [
                                "node",
                                "apps/dsh-plugin/test/demo-observation-process.ts",
                                origin,
                                str(socket_path),
                                _SESSION,
                            ],
                            cwd=Path(__file__).resolve().parents[4],
                            env={"PATH": os.environ["PATH"]},
                            capture_output=True,
                            timeout=20,
                            check=False,
                        )
                        assert result.returncode == 0, result.stderr.decode()
                    assert client.get("/api/v1/demo/book", headers={"Origin": origin}).status_code == 403
                    assert client.post("/api/v1/demo/book").status_code == 405
                    assert client.get("/api/v1/mainnet/book").status_code == 404
                    with httpx.Client(base_url=origin, trust_env=False) as anonymous:
                        assert anonymous.get("/api/v1/demo/book").status_code == 401
                    (tmp_path / _DENY).touch()
                    _wait_status(client, lambda row: row.get("reconciliation_failed") is True)
                    assert client.get("/api/v1/demo/book").status_code == 503
                    assert client.get("/api/v1/account").status_code == 503
                    metric = "bybit.read.throttles"
                    throttled = await_metrics(
                        batches,
                        lambda data: metric in data and {"rate_limited", "cooldown"} <= counts(data, metric).keys(),
                    )
                    assert all(value > 0 for value in counts(throttled.metrics(), metric).values())
                    (tmp_path / _DROP).touch()
                    _wait_status(
                        client, lambda row: row.get("ready") is False and row.get("private_stream_healthy") is False
                    )
                    (tmp_path / _DENY).unlink()
                    recovered = _wait_status(client, lambda row: row.get("ready") is True)
                    assert recovered["generation"] == 2 and recovered["reconnects"] == 1
                    receipt = await_metrics(batches, lambda data: gauge(data, "runtime.ready") == 1)
                    assert all(
                        needle not in receipt.body for needle in (_KEY.encode(), _SESSION.encode(), token.encode())
                    )
            output, errors = logs.result()
            assert worker.returncode == 0 and not errors
            assert all(needle not in output for needle in (_KEY.encode(), _SECRET, _SESSION.encode(), token.encode()))
            assert json.loads(output.splitlines()[-1])["state"] == "stopped"
        assert not socket_path.exists()
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT environment, generation, protected FROM account_sessions").fetchone() == (
            "demo",
            3,
            1,
        )
        assert db.execute("SELECT count(*) FROM execution_commands").fetchone() == (0,)


@pytest.mark.parametrize("mismatch", ["testnet_frame", "wrong_uid"])
def test_demo_owner_rejects_mismatched_scope_before_creating_session(tmp_path: Path, mismatch: str) -> None:
    database = _database(tmp_path)
    frame = _frame()
    uid = _UID
    if mismatch == "testnet_frame":
        frame["environment"] = "testnet"
    else:
        uid = "593713"
    with TemporaryDirectory(prefix="bqd-", dir=Path("/tmp").resolve()) as local:
        socket_path = Path(local) / "private" / "observe.sock"
        with _owner(database, socket_path, free_port(), frame=frame, uid=uid) as worker:
            output, errors = worker.communicate(timeout=20)
            assert worker.returncode == 1 and not output and errors == b"Demo reconciliation worker failed\n"
        assert not socket_path.exists()
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT count(*) FROM account_sessions").fetchone() == (0,)


if __name__ == "__main__":
    flags = Path(os.environ[_FLAGS_DIRECTORY])
    opened = 0

    async def connect(url: str) -> WebSocketConnection:
        global opened
        assert url == _WIRE
        opened += 1
        return _DemoSocket(flags, opened == 1)

    transport = UrllibReadTransport(endpoint=BybitRestEndpoint.DEMO)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(transport, "_opener", _DemoOpener(flags))
        main(transport=transport, connector=connect, lock_directory=flags / "account-locks")
