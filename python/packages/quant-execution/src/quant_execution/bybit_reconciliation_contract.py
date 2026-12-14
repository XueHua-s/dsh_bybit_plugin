"""Canonical inputs and safe errors for the Bybit REST/private evidence join."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_events import NativeEventEvidence


class ReconciliationError(ValueError):
    """A report cannot be safely projected; the code is safe to expose."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class BybitReconciliationBatch:
    """A single server-owned join of canonical REST and private reports.

    The booleans are explicit because the upstream adapter can return an empty
    list after a transport/API error.  Callers must set the corresponding flag
    false in that case; an empty list with all flags true means a verified empty
    report, not an implicit account reset.
    """

    session_id: str
    generation: int
    revision: int
    observed_at_ns: int
    wallet: Mapping[str, object]
    positions: Sequence[Mapping[str, object]]
    orders: Sequence[Mapping[str, object]]
    executions: Sequence[Mapping[str, object]]
    orders_complete: bool = True
    positions_complete: bool = True
    executions_complete: bool = True
    pagination_complete: bool = True
    private_stream_healthy: bool = True
    expected_client_order_ids: Collection[str] = field(default_factory=tuple)
    expected_venue_order_ids: Collection[str] = field(default_factory=tuple)
    private_events: tuple[NativeEventEvidence, ...] = ()
    environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET

    def __post_init__(self) -> None:
        if not isinstance(self.environment, ReconciliationEnvironment):
            raise ReconciliationError("environment_invalid")
        if not isinstance(self.session_id, str) or not self.session_id:
            raise ReconciliationError("session_invalid")
        if type(self.generation) is not int or self.generation < 0:
            raise ReconciliationError("generation_invalid")
        if type(self.revision) is not int or self.revision <= 0:
            raise ReconciliationError("revision_invalid")
        if type(self.observed_at_ns) is not int or self.observed_at_ns < 0:
            raise ReconciliationError("timestamp_invalid")
        for name in (
            "orders_complete",
            "positions_complete",
            "executions_complete",
            "pagination_complete",
            "private_stream_healthy",
        ):
            if type(getattr(self, name)) is not bool:
                raise ReconciliationError("coverage_invalid")
        if not isinstance(self.wallet, Mapping) or not all(
            isinstance(row, Mapping) for row in (*self.positions, *self.orders, *self.executions)
        ):
            raise ReconciliationError("report_schema_invalid")
        for values in (self.expected_client_order_ids, self.expected_venue_order_ids):
            if (
                isinstance(values, (str, bytes))
                or not isinstance(values, Collection)
                or any(not isinstance(item, str) or not item for item in values)
            ):
                raise ReconciliationError("identity_invalid")
            if len(values) > 10_000:
                raise ReconciliationError("identity_limit")
        if type(self.private_events) is not tuple or any(
            not isinstance(event, NativeEventEvidence) for event in self.private_events
        ):
            raise ReconciliationError("private_event_schema_invalid")
