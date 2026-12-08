"""Measure existing interfaces without exporting their payloads."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Mapping
from time import monotonic
from typing import TYPE_CHECKING

from quant_execution.bybit_read_limits import BybitReadRateLimited
from starlette.types import ASGIApp, Message, Receive, Scope, Send

if TYPE_CHECKING:
    from typing import TextIO

    from quant_execution.bybit_read_transport import ReadTransport

    from .monitoring import HealthMonitor
    from .operator_telemetry import RuntimeTelemetry, VenueReadOutcome


class MeasureHttp:
    def __init__(self, app: ASGIApp, telemetry: RuntimeTelemetry) -> None:
        self._app = app
        self._telemetry = telemetry

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = monotonic()
        status = 500

        async def observe(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self._app(scope, receive, observe)
        finally:
            self._telemetry.observe_http(monotonic() - started, status)


class MeasureVenueReads:
    def __init__(self, transport: ReadTransport, telemetry: RuntimeTelemetry) -> None:
        self._transport = transport
        self._telemetry = telemetry

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        started = monotonic()
        outcome: VenueReadOutcome = "transport_failed"
        try:
            body = self._transport.get(url, query, headers, timeout_seconds)
            outcome = "transport_completed"
            return body
        except BybitReadRateLimited as error:
            outcome = error.outcome
            raise
        finally:
            self._telemetry.observe_venue_read(monotonic() - started, outcome)


async def sample_market_health(telemetry: RuntimeTelemetry, monitor: HealthMonitor) -> None:
    while True:
        telemetry.observe_market(monitor.snapshot())
        await asyncio.sleep(2)


def owner_publisher(output: TextIO, telemetry: RuntimeTelemetry | None) -> Callable[[dict[str, object]], None]:
    def publish(status: dict[str, object]) -> None:
        observed = {key: value for key, value in status.items() if key != "strategy_activity"}
        print(json.dumps(observed, separators=(",", ":")), file=output, flush=True)
        if telemetry is not None:
            telemetry.observe_owner(status)

    return publish
