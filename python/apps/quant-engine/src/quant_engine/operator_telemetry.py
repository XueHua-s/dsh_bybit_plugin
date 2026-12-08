"""Fixed runtime projections and measurement boundaries for operator metrics."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from functools import partial
from math import isfinite
from time import monotonic
from typing import TYPE_CHECKING, Literal, TextIO
from uuid import uuid4

import psutil
from opentelemetry.metrics import CallbackOptions, Observation

from .order_metrics_instruments import register_order_metrics
from .strategy_runtime_metrics import StrategyRuntimeMetrics

if TYPE_CHECKING:
    from pathlib import Path

    from opentelemetry.sdk.metrics import MeterProvider
    from quant_data.runtime_order_metrics import OrderTotals
    from quant_execution.paper_models import PaperSnapshot

    from .monitoring import HealthResponse

type Role = Literal["market", "demo_owner", "testnet_owner", "mainnet_owner", "internal_paper"]
type Value = int | float
type VenueReadOutcome = Literal["transport_completed", "transport_failed", "rate_limited", "cooldown"]

_LOGGER = logging.getLogger(__name__)
_ENVIRONMENT: dict[Role, str] = {
    "market": "testnet",
    "demo_owner": "demo",
    "testnet_owner": "testnet",
    "mainnet_owner": "mainnet",
    "internal_paper": "internal_paper",
}
_FIELDS = {
    "runtime.ready": "1",
    "runtime.protected": "1",
    "runtime.native_running": "1",
    "process.memory.rss": "By",
    "process.cpu.user": "s",
    "process.cpu.system": "s",
    "market.queue.depth": "{event}",
    "market.events.parsed": "{event}",
    "market.events.discarded": "{event}",
    "market.exchange.lag.max": "s",
    "market.observation.age.max": "s",
    "websocket.healthy": "1",
    "websocket.reconnects": "{attempt}",
    "websocket.private.queue.depth": "{event}",
    "orders.admission.queue.depth": "{order}",
    "orders.events.queue.depth": "{event}",
    "orders.native.acceptance.last": "ms",
    "orders.paper.observation.last": "ms",
    "reconciliation.complete": "1",
    "reconciliation.failed": "1",
    "reconciliation.duration.last": "ms",
    "reconciliation.age": "ms",
    "strategy.proposal.queue.depth": "{proposal}",
    "strategy.proposal.age": "ms",
}


class RuntimeTelemetry:
    def __init__(
        self,
        provider: MeterProvider,
        read_orders: Callable[[], OrderTotals | None] | None = None,
        read_strategy_phase: Callable[[int], str | None] | None = None,
    ) -> None:
        self._provider: MeterProvider | None = provider
        meter = provider.get_meter("bybit_quant.runtime")
        self._refresh_orders = None if read_orders is None else register_order_metrics(meter, read_orders)
        self._strategy = None if read_strategy_phase is None else StrategyRuntimeMetrics(meter, read_strategy_phase)
        self._sample: tuple[float, dict[str, Value]] | None = None
        self._paper_running: bool | None = None
        self._process = psutil.Process()
        for field, unit in _FIELDS.items():
            meter.create_observable_gauge(f"bybit_quant.{field}", [self._observe(field)], unit=unit)
        meter.create_observable_gauge("bybit_quant.runtime.sample.age", [self._age], unit="s")
        self._http = meter.create_histogram("bybit_quant.http.server.duration", unit="s")
        self._venue = meter.create_histogram("bybit_quant.bybit.read.duration", unit="s")
        self._venue_throttles = meter.create_counter("bybit_quant.bybit.read.throttles", unit="{event}")

    def _observe(self, field: str) -> Callable[[CallbackOptions], tuple[Observation, ...]]:
        def observe(_options: CallbackOptions) -> tuple[Observation, ...]:
            sample = self._sample
            value = None if sample is None else sample[1].get(field)
            return () if value is None else (Observation(value),)

        return observe

    def _age(self, _options: CallbackOptions) -> tuple[Observation, ...]:
        sample = self._sample
        return () if sample is None else (Observation(monotonic() - sample[0]),)

    def _record(self, fields: Mapping[str, object]) -> None:
        sample: dict[str, Value] = {}
        for field, value in fields.items():
            if type(value) is bool:
                sample[field] = int(value)
            elif isinstance(value, (int, float)) and -(2**53 - 1) <= value <= 2**53 - 1 and isfinite(value):
                sample[field] = value
        try:
            cpu = self._process.cpu_times()
            sample.update(
                {
                    "process.memory.rss": self._process.memory_info().rss,
                    "process.cpu.user": cpu.user,
                    "process.cpu.system": cpu.system,
                }
            )
        except (psutil.Error, OSError):
            pass  # Missing process readings leave the remaining sample usable.
        self._sample = monotonic(), sample

    def observe_market(self, snapshot: HealthResponse) -> None:
        market = snapshot.market
        sample: dict[str, object] = {"runtime.ready": snapshot.ready}
        if market is not None:
            sample.update(
                {
                    "market.queue.depth": market.queue_depth,
                    "market.events.parsed": market.parsed,
                    "market.events.discarded": market.discarded,
                    "market.exchange.lag.max": max(
                        (v for v in market.exchange_lag_seconds.values() if v is not None), default=None
                    ),
                    "market.observation.age.max": max(
                        (v for v in market.freshness_seconds.values() if v is not None), default=None
                    ),
                    "websocket.healthy": market.state == "connected",
                    "websocket.reconnects": market.reconnects,
                }
            )
        self._record(sample)

    def observe_owner(self, status: Mapping[str, object]) -> None:
        if self._strategy is not None:
            self._strategy.observe(status)
        native = status.get("native_state", status.get("native_node_state"))
        inactive = status.get("state") in ("ownership_lost", "native_recovering", "stopped")
        activity = status.get("strategy_activity")
        latest = activity.get("latest") if isinstance(activity, Mapping) else None
        self._record(
            {
                "runtime.ready": False if inactive else status.get("ready", status.get("reconciliation_fresh")),
                "runtime.protected": status.get("protected"),
                "runtime.native_running": native in ("running", "connected") if isinstance(native, str) else None,
                "market.queue.depth": status.get("native_market_queue"),
                "orders.events.queue.depth": status.get("native_execution_event_queue"),
                "orders.native.acceptance.last": status.get("native_acceptance_latency_ms"),
                "reconciliation.complete": status.get("reconciliation_complete"),
                "reconciliation.failed": status.get("reconciliation_failed"),
                "reconciliation.duration.last": status.get("reconciliation_latency_ms"),
                "reconciliation.age": status.get("reconciliation_age_ms"),
                "strategy.proposal.queue.depth": activity.get("queue_depth") if isinstance(activity, Mapping) else None,
                "strategy.proposal.age": latest.get("age_ms") if isinstance(latest, Mapping) else None,
                "websocket.healthy": status.get("private_stream_healthy"),
                "websocket.reconnects": status.get("reconnects"),
                "websocket.private.queue.depth": status.get("queued_events"),
            }
        )

    def observe_paper(self, native: PaperSnapshot | None, queue_depth: int) -> None:
        running = bool(native is not None and native.process_alive and native.status == "running")
        last = self._sample
        if running == self._paper_running and last is not None and monotonic() - last[0] < 2:
            return
        self._paper_running = running
        self._record(
            {
                "runtime.native_running": running,
                "orders.admission.queue.depth": queue_depth,
                "orders.paper.observation.last": None if native is None else native.order_observation_latency_ms,
            }
        )

    def observe_http(self, elapsed: float, status: int) -> None:
        outcome = "server_error" if status >= 500 else "client_error" if status >= 400 else "success"
        self._http.record(elapsed, {"outcome": outcome})

    def observe_venue_read(self, elapsed: float, outcome: VenueReadOutcome) -> None:
        if outcome != "cooldown":
            self._venue.record(elapsed, {"outcome": outcome})
        if outcome in ("rate_limited", "cooldown"):
            self._venue_throttles.add(1, {"outcome": outcome})

    def close(self) -> None:
        """Flush once during service shutdown, before a runner re-raises its stop signal."""
        provider, self._provider = self._provider, None
        if provider is None:
            return
        if self._refresh_orders is not None:
            self._refresh_orders()
        try:
            provider.shutdown(timeout_millis=2_000)
        except Exception:  # noqa: BLE001 - collector shutdown cannot mask the owner's exit status
            _LOGGER.warning('{"event":"telemetry_shutdown_incomplete","signal":"metrics"}')


def add_telemetry_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--telemetry-port", type=_collector_port, metavar="PORT", help="export OTLP metrics to a local collector port"
    )


def _collector_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("telemetry port must be between 1 and 65535")
    return port


@contextmanager
def runtime_telemetry(
    port: int | None,
    role: Role,
    *,
    diagnostics: TextIO | None = None,
    order_scope: tuple[Path | str, str] | None = None,
) -> Iterator[RuntimeTelemetry | None]:
    if port is None:
        yield None
        return

    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import Resource

    from .otlp_exporter import LoopbackMetricsExporter

    reader = PeriodicExportingMetricReader(
        LoopbackMetricsExporter(port, diagnostics=diagnostics),
        export_interval_millis=5_000,
        export_timeout_millis=1_000,
    )
    environment = _ENVIRONMENT[role]
    provider = MeterProvider(
        resource=Resource(
            {
                "service.name": f"bybit-quant-{role}",
                "service.instance.id": str(uuid4()),
                "deployment.environment.name": environment,
            }
        ),
        metric_readers=[reader],
        shutdown_on_exit=False,
    )
    read_orders = read_strategy_phase = read_engine = None
    if order_scope is not None:
        from quant_data.runtime_order_metrics import read_order_totals, read_postgres_order_totals

        database, session_id = order_scope
        if isinstance(database, str):
            from quant_data.postgres_runtime import postgres_service_engine

            read_engine = postgres_service_engine(database)
            read_orders = partial(read_postgres_order_totals, read_engine, environment, session_id)
            if role == "testnet_owner":
                from quant_data.native_strategy_store import read_postgres_strategy_phase

                read_strategy_phase = partial(read_postgres_strategy_phase, read_engine, session_id)
        else:
            database = database.resolve()
            read_orders = partial(read_order_totals, database, environment, session_id)
            if role == "testnet_owner":
                from quant_data.native_strategy_store import read_native_strategy_phase

                read_strategy_phase = partial(read_native_strategy_phase, database, session_id)
    telemetry = RuntimeTelemetry(provider, read_orders, read_strategy_phase)
    try:
        yield telemetry
    finally:
        try:
            telemetry.close()
        finally:
            if read_engine is not None:
                read_engine.dispose()
