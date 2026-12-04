"""Drive a durable stop through the existing scoped Nautilus cancel pipeline."""

from collections.abc import Callable
from time import time_ns
from typing import TypedDict

from quant_data.commands import CommandState
from quant_data.native_cancel import NativeCancelStore
from quant_data.native_entry_control import EntryControlState, EntryMode
from quant_data.order_report import WORKING_ORDER_STATES
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_http_provider import BybitDemoReconciliationReader, BybitReadOnlyProvider

from .bybit_entry_gate import BybitEntryGate
from .bybit_operator_cancel import CancelRuntime, OperatorCancel, OperatorCancelExecution
from .bybit_operator_frame import OperatorReceipt
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitAccountSession

_OPEN = frozenset({CommandState.ACCEPTED, CommandState.PARTIALLY_FILLED})
_ATTEMPT_WINDOW_NS = 30_000_000_000


class StopDrainFacts(TypedDict):
    mode: EntryMode
    frozen: bool
    revision: int
    managed_pending: int
    outside_native_scope: int
    other_open_orders: int | None
    latest_cancel_outcome: str | None
    latest_cancel_reasons: tuple[str, ...]


class BybitStopDrain:
    """Cancel at most one outstanding audited order per reconciliation turn."""

    def __init__(self, gate: BybitEntryGate, session: BybitAccountSession, store: NativeCancelStore) -> None:
        if session.binding().environment not in ("testnet", "demo"):
            raise ValueError("native stop environment invalid")
        self._gate = gate
        self._session = session
        self._store = store
        self._last_target = ""
        self._last_attempt: tuple[EntryControlState, OperatorReceipt] | None = None

    def facts(self, symbols: tuple[str, ...], snapshot: ReconciliationRecord | None) -> StopDrainFacts:
        state = self._gate.control.state()
        pending = self._gate.control.pending(state)
        tracked = {row.native_client_order_id for row in pending}
        other_open = None
        if state.mode == "stop" and snapshot is not None and snapshot.complete and isinstance(snapshot.orders, list):
            other_open = sum(
                row["status"] in WORKING_ORDER_STATES and row["client_order_id"] not in tracked
                for row in snapshot.orders
            )
        last = self._last_attempt
        latest = last[1] if last is not None and last[0] == state else None
        return {
            "mode": state.mode,
            "frozen": state.frozen,
            "revision": state.revision,
            "managed_pending": len(pending),
            "outside_native_scope": sum(row.command.symbol not in symbols for row in pending),
            "other_open_orders": other_open,
            "latest_cancel_outcome": None if latest is None else latest.outcome,
            "latest_cancel_reasons": () if latest is None else latest.reasons,
        }

    async def step(
        self,
        snapshot: ReconciliationRecord | None,
        stream: BybitPrivateStream,
        native: CancelRuntime,
        provider: BybitReadOnlyProvider | BybitDemoReconciliationReader,
        symbols: tuple[str, ...],
        *,
        stopping: Callable[[], bool],
    ) -> None:
        if snapshot is None or not snapshot.complete or stopping():
            return
        state = self._gate.control.state()
        if state.mode != "stop":
            return
        pending = sorted(self._gate.control.pending(state), key=lambda row: (row.id <= self._last_target, row.id))
        for row in pending:
            if row.state not in _OPEN or row.command.symbol not in symbols:
                continue
            request_id = f"stop:{state.revision}:{row.id}"
            if self._store.lookup(request_id, row.id) is not None:
                continue
            self._last_target = row.id
            environment = self._session.binding().environment
            if environment not in ("testnet", "demo"):
                raise ValueError("native stop environment invalid")
            action = OperatorCancel(request_id, row.id, time_ns() + _ATTEMPT_WINDOW_NS, environment=environment)
            execution = OperatorCancelExecution(
                action, self._session, self._store, cancel_window=lambda: self._gate.stop_window(state)
            )
            receipt = await execution.attempt(snapshot, stream, native, provider, symbols, stopping=stopping)
            if receipt is not None:
                self._last_attempt = (state, receipt)
            return
