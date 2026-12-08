"""Decode real OTLP/HTTP payloads from isolated engine and owner processes."""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from typing import NamedTuple

import httpx
import pytest
from alembic import command
from market_http_fixture import async_market_client, create_test_app
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import ExportMetricsServiceRequest
from opentelemetry.proto.metrics.v1.metrics_pb2 import Metric
from quant_data.migrations import migration_config
from quant_engine.market_data import WebSocketConnection
from quant_engine.operator_telemetry import runtime_telemetry
from quant_engine.service import EngineService
from quant_engine.telemetry_adapters import MeasureVenueReads
from quant_execution.bybit_preflight import ProviderUnavailable
from sqlalchemy.engine import Engine
from test_admission import config_at
from test_bybit_mainnet_owner import _complete, _owner
from test_bybit_mainnet_owner import _database as _mainnet_database
from test_bybit_owner_process import _database, _drain_until_shutdown, _process, _until, _until_recovered
from test_paper_capability_process import running
from test_service import Socket, eventually

_PREFIX = "bybit_quant."


class Receipt(NamedTuple):
    path: str
    body: bytes

    def metrics(self) -> dict[str, Metric]:
        payload = ExportMetricsServiceRequest.FromString(self.body)
        return {
            item.name.removeprefix(_PREFIX): item
            for resource in payload.resource_metrics
            for scope in resource.scope_metrics
            for item in scope.metrics
        }


@contextmanager
def receiver(*, redirect: bool = False) -> Iterator[tuple[int, Queue[Receipt]]]:
    messages: Queue[Receipt] = Queue()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def do_POST(self) -> None:
            if self.headers["Content-Type"] != "application/x-protobuf":
                self.send_error(415)
                return
            size = int(self.headers["Content-Length"])
            messages.put(Receipt(self.path, self.rfile.read(size)))
            self.send_response(307 if redirect else 200)
            if redirect:
                self.send_header("Location", "/redirect-target")
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield server.server_port, messages
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        assert not thread.is_alive()


def gauge(metrics: dict[str, Metric], name: str) -> int | float | None:
    measure = metrics.get(name)
    if measure is None or not measure.gauge.data_points:
        return None
    point = measure.gauge.data_points[0]
    return point.as_int if point.WhichOneof("value") == "as_int" else point.as_double


def counts(metrics: dict[str, Metric], name: str) -> dict[str, int]:
    return {point.attributes[0].value.string_value: point.as_int for point in metrics[name].sum.data_points}


def active_label(metrics: dict[str, Metric], name: str) -> str | None:
    if name not in metrics:
        return None
    points = {point.attributes[0].value.string_value: point.as_int for point in metrics[name].gauge.data_points}
    assert set(points.values()) == {0, 1} and sum(points.values()) == 1
    return next(label for label, value in points.items() if value == 1)


def await_metrics(messages: Queue[Receipt], match: Callable[[dict[str, Metric]], bool]) -> Receipt:
    deadline = monotonic() + 16
    while monotonic() < deadline:
        receipt = messages.get(timeout=max(0.01, deadline - monotonic()))
        assert receipt.path == "/v1/metrics"
        if match(receipt.metrics()):
            return receipt
    raise AssertionError("OTLP measurement did not arrive")


def test_market_collects_real_websocket_health_and_http_duration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "untrusted.attribute=telemetry-external-canary")

    async def scenario() -> None:
        socket = Socket()

        async def connect(_url: str) -> WebSocketConnection:
            return socket

        with receiver() as (port, messages), runtime_telemetry(port, "market") as telemetry:
            engine = EngineService(("BTCUSDT",), connector=connect, poll_interval=0.01)
            app = create_test_app(("BTCUSDT",), service=engine, telemetry=telemetry)
            async with (
                app.router.lifespan_context(app),
                async_market_client(app) as client,
            ):
                assert (await client.get("/api/v1/health")).status_code == 503
                assert (
                    await client.get("/telemetry-input-canary", headers={"X-Canary": "telemetry-header-canary"})
                ).status_code == 404
                socket.depth()
                socket.ticker()
                await eventually(lambda: engine.latest("BTCUSDT") is not None)
                assert (await client.get("/api/v1/health")).status_code == 200
                receipt = await asyncio.to_thread(
                    await_metrics, messages, lambda facts: gauge(facts, "runtime.ready") == 1
                )
                metrics = receipt.metrics()
                assert gauge(metrics, "market.events.parsed") == 1
                assert gauge(metrics, "market.queue.depth") == 0 and gauge(metrics, "websocket.healthy") == 1
                assert (gauge(metrics, "process.memory.rss") or 0) > 0
                assert gauge(metrics, "market.exchange.lag.max") is not None
                assert "orders.native.acceptance.last" not in metrics
                points = metrics["http.server.duration"].histogram.data_points
                assert {point.attributes[0].value.string_value: point.count for point in points} == {
                    "success": 1,
                    "client_error": 1,
                    "server_error": 1,
                }
                if b"canary" in receipt.body or b"BTCUSDT" in receipt.body:
                    raise AssertionError("unbounded attribute exported")
                assert (await client.get("/api/v1/health")).status_code == 200
            assert socket.closed
            final = messages.get(timeout=2).metrics()["http.server.duration"].histogram.data_points
            assert sum(point.count for point in final) == 4

    asyncio.run(scenario())


@pytest.fixture(params=("sqlite", "postgres"))
def paper_telemetry_database(request: pytest.FixtureRequest, tmp_path: Path) -> Path | str:
    if request.param == "sqlite":
        return config_at(tmp_path).database
    engine: Engine = request.getfixturevalue("postgres_engine")
    service: str = request.getfixturevalue("postgres_service")
    with engine.connect() as db:
        config = migration_config()
        config.attributes["connection"] = db
        command.upgrade(config, "head")
    return service


def test_brokered_paper_process_exports_actual_native_order_observation(paper_telemetry_database: Path | str) -> None:
    session = "session-fixture"
    with TemporaryDirectory(prefix="bqotel-", dir=Path("/tmp").resolve()) as private, receiver() as (port, messages):
        capability_path = Path(private) / "private" / "c"
        with running(paper_telemetry_database, session, capability_path, telemetry_port=port) as (_, origin, headers):
            with httpx.Client(base_url=origin, headers=headers, trust_env=False, timeout=8) as client:
                base = "/api/v1/trading"
                scope = {"environment": "internal_paper", "session_id": session}
                assert client.post(f"{base}/start", json=scope).status_code == 200
                order = {
                    **scope,
                    "request_id": "telemetry-fill",
                    "symbol": "BTCUSDT",
                    "side": "buy",
                    "order_type": "limit",
                    "quantity": "0.001",
                    "limit_price": "50000",
                }
                assert client.post(f"{base}/commands", json=order).status_code == 202
                deadline = monotonic() + 8
                while client.get(f"{base}/commands/by-request/telemetry-fill").json()["state"] != "filled":
                    assert monotonic() < deadline
                    sleep(0.02)
                rejected = client.post(f"{base}/commands", json={**order, "request_id": "risk-veto", "quantity": "1"})
                assert rejected.status_code == 202 and rejected.json()["state"] == "risk_rejected"
                replay = client.post(f"{base}/commands", json={**order, "request_id": "risk-veto", "quantity": "1"})
                assert replay.json()["command_id"] == rejected.json()["command_id"]
            receipt = await_metrics(messages, lambda facts: gauge(facts, "orders.paper.observation.last") is not None)
            metrics = receipt.metrics()
            assert gauge(metrics, "runtime.native_running") == 1
            assert gauge(metrics, "orders.rejection.rate") == 0
            assert counts(metrics, "orders.responses") == {"not_rejected": 1, "rejected": 0}
            assert counts(metrics, "risk.events")["admission_rejected"] == 1
            if b"telemetry-fill" in receipt.body or headers["Authorization"].encode().split()[1] in receipt.body:
                raise AssertionError("paper request detail was exported")
        assert not capability_path.exists()
        final = await_metrics(messages, lambda facts: gauge(facts, "runtime.native_running") == 0)
        assert counts(final.metrics(), "risk.events")["paper_protection"] >= 1


def test_native_owners_export_real_reconciliation_without_identity(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with receiver() as (port, messages), _process(database, "--telemetry-port", str(port)) as process:
        assert _until_recovered(process)[-1]["ready"] is True
        with _drain_until_shutdown(process):
            receipt = await_metrics(
                messages,
                lambda facts: (
                    gauge(facts, "websocket.reconnects") == 1 and gauge(facts, "reconciliation.complete") == 1
                ),
            )
            metrics = receipt.metrics()
            assert gauge(metrics, "runtime.ready") == 1
            assert gauge(metrics, "runtime.protected") == 1
            assert counts(metrics, "orders.responses") == {"not_rejected": 0, "rejected": 0}
            assert "orders.rejection.rate" not in metrics
            if b"owner-fixture-session" in receipt.body:
                raise AssertionError("Testnet session was exported")
        assert process.returncode == 0
        await_metrics(messages, lambda facts: gauge(facts, "runtime.ready") == 0 and "websocket.healthy" not in facts)

    mainnet_path = tmp_path / "mainnet-telemetry.sqlite"
    _mainnet_database(mainnet_path)
    with receiver() as (port, messages), _owner(mainnet_path, telemetry_port=port) as process:
        _until(process, _complete)
        with _drain_until_shutdown(process):
            receipt = await_metrics(
                messages,
                lambda facts: gauge(facts, "reconciliation.complete") == 1 and "orders.responses" in facts,
            )
            metrics = receipt.metrics()
            assert gauge(metrics, "runtime.ready") == 1
            assert gauge(metrics, "runtime.protected") == 1
            assert metrics["bybit.read.duration"].histogram.data_points[0].count > 0
            assert gauge(metrics, "strategy.proposal.queue.depth") == 0
            assert gauge(metrics, "reconciliation.age") is not None
            assert "strategy.proposal.age" not in metrics
            if b"fixture-mainnet-session" in receipt.body:
                raise AssertionError("Mainnet session was exported")
        assert process.returncode == 0


def test_exporter_ignores_otlp_env_and_does_not_follow_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    class Refused:
        def get(self, url: str, query: str, headers: object, timeout_seconds: float) -> bytes:
            raise ProviderUnavailable("synthetic transport refused")

    with receiver(redirect=True) as (port, messages):
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", f"http://127.0.0.1:{port}/env-endpoint")
        with runtime_telemetry(None, "market") as disabled:
            assert disabled is None
        assert messages.empty()
        diagnostics = StringIO()
        with runtime_telemetry(port, "testnet_owner", diagnostics=diagnostics) as telemetry:
            assert telemetry is not None
            read = MeasureVenueReads(Refused(), telemetry)
            with pytest.raises(ProviderUnavailable):
                read.get("https://api-testnet.bybit.com/fixture", "opaque=canary", {"secret": "canary"}, 1)
        receipt = messages.get(timeout=2)
        assert receipt.path == "/v1/metrics" and messages.empty()
        assert diagnostics.getvalue().strip() == '{"event":"telemetry_export_failed","signal":"metrics"}'
        points = receipt.metrics()["bybit.read.duration"].histogram.data_points
        assert points[0].attributes[0].value.string_value == "transport_failed" and points[0].count == 1
        if b"canary" in receipt.body or b"api-testnet" in receipt.body:
            raise AssertionError("transport detail was exported")
