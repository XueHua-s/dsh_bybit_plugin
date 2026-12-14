"""Expose committed session counts to OpenTelemetry without joining the owner loop."""

from collections.abc import Callable
from time import monotonic

from opentelemetry.metrics import CallbackOptions, Meter, Observation
from quant_data.runtime_order_metrics import OrderTotals


def register_order_metrics(meter: Meter, read: Callable[[], OrderTotals | None]) -> Callable[[], None]:
    latest: OrderTotals | None = None
    refresh_after = 0.0

    def snapshot() -> OrderTotals | None:
        nonlocal latest, refresh_after
        if monotonic() >= refresh_after:
            latest = read()
            # The callbacks in a collection share the same committed snapshot.
            refresh_after = monotonic() + 1
        return latest

    def responses(_options: CallbackOptions) -> tuple[Observation, ...]:
        totals = snapshot()
        if totals is None:
            return ()
        return (
            Observation(totals.not_rejected, {"outcome": "not_rejected"}),
            Observation(totals.rejected, {"outcome": "rejected"}),
        )

    def rate(_options: CallbackOptions) -> tuple[Observation, ...]:
        totals = snapshot()
        value = None if totals is None else totals.rejection_rate
        return () if value is None else (Observation(value),)

    def risk_events(_options: CallbackOptions) -> tuple[Observation, ...]:
        totals = snapshot()
        if totals is None:
            return ()
        return (
            Observation(totals.risk_rejections, {"kind": "admission_rejected"}),
            Observation(totals.paper_protections, {"kind": "paper_protection"}),
            Observation(totals.emergency_transitions, {"kind": "emergency_transition"}),
            Observation(totals.authorization_protections, {"kind": "authorization_protection"}),
        )

    def invalidate() -> None:
        nonlocal refresh_after
        refresh_after = 0

    meter.create_observable_counter("bybit_quant.orders.responses", [responses], unit="{order}")
    meter.create_observable_gauge("bybit_quant.orders.rejection.rate", [rate], unit="1")
    meter.create_observable_counter("bybit_quant.risk.events", [risk_events], unit="{event}")
    return invalidate
