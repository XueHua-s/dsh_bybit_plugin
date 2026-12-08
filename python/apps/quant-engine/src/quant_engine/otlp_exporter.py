"""Deliver SDK metric batches to the operator's local OTLP/HTTP receiver."""

import logging
from contextlib import suppress
from http.client import HTTPConnection, HTTPException
from typing import TextIO

from opentelemetry.exporter.otlp.proto.common.metrics_encoder import encode_metrics
from opentelemetry.sdk.metrics.export import MetricExporter, MetricExportResult, MetricsData

_LOGGER = logging.getLogger(__name__)


class LoopbackMetricsExporter(MetricExporter):
    """OTLP Protobuf over a fixed path, with no proxy or redirect processing."""

    def __init__(self, port: int, *, diagnostics: TextIO | None = None) -> None:
        super().__init__()
        self._port = port
        self._diagnostics = diagnostics
        self._previous_success: bool | None = None

    def export(self, metrics_data: MetricsData, timeout_millis: float = 1_000, **kwargs: object) -> MetricExportResult:
        request = encode_metrics(metrics_data).SerializeToString()
        connection = HTTPConnection("127.0.0.1", self._port, timeout=min(timeout_millis / 1_000, 1.0))
        try:
            connection.request("POST", "/v1/metrics", request, {"Content-Type": "application/x-protobuf"})
            with connection.getresponse() as response:
                success = response.status == 200
        except (OSError, HTTPException):
            success = False
        finally:
            connection.close()
        if success != self._previous_success:
            if not success:
                self._notice('{"event":"telemetry_export_failed","signal":"metrics"}', logging.WARNING)
            elif self._previous_success is False:
                self._notice('{"event":"telemetry_export_recovered","signal":"metrics"}', logging.INFO)
        self._previous_success = success
        return MetricExportResult.SUCCESS if success else MetricExportResult.FAILURE

    def force_flush(self, timeout_millis: float = 1_000) -> bool:
        return True  # The SDK reader owns periodic and final collection.

    def shutdown(self, timeout_millis: float = 1_000, **kwargs: object) -> None:
        return  # Each batch closes its own socket.

    def _notice(self, message: str, level: int) -> None:
        if self._diagnostics is None:
            _LOGGER.log(level, message)
        else:
            with suppress(OSError, ValueError):
                print(message, file=self._diagnostics, flush=True)
