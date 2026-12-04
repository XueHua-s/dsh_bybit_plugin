"""Drain tracked Mainnet orders through a verified native node while entry is revoked."""

from collections.abc import Callable

from quant_data.commands import InvalidTransition
from quant_data.mainnet_emergency import MainnetCancellationPermit, MainnetEmergencyStore
from quant_data.native_cancel import NativeCancelTarget
from quant_data.reconciliation_store import ReconciliationRecord

from .bybit_operator_cancel import CancelRuntime
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitAccountSession


class MainnetEmergencyDrain:
    def __init__(
        self,
        store: MainnetEmergencyStore,
        session: BybitAccountSession,
        stream: BybitPrivateStream,
        symbols: tuple[str, ...],
    ) -> None:
        self._store = store
        self._session = session
        self._stream = stream
        self._symbols = frozenset(symbols)
        self._last_target = ""

    def advance(
        self,
        permit: MainnetCancellationPermit,
        evidence: ReconciliationRecord | None,
        native: CancelRuntime,
        stopping: Callable[[], bool],
    ) -> None:
        if evidence is None or not evidence.complete or permit.generation != evidence.generation:
            return

        def ready() -> bool:
            private, execution = self._stream.health(), native.health()
            return (
                not stopping()
                and private.healthy
                and private.queued_events == 0
                and private.generation == evidence.generation
                and execution.state == "connected"
                and execution.execution_event_queue == 0
            )

        def verify(target: NativeCancelTarget) -> None:
            if target.command.command.symbol not in self._symbols:
                raise InvalidTransition("Mainnet cancellation symbol outside owner scope")
            native.verify_cancel(target)

        def send(target: NativeCancelTarget) -> None:
            self._session.require_owner()
            native.cancel(target)

        if not ready():
            return
        targets = self._store.targets(permit)
        if not targets:
            return
        # A stale local target must not prevent later orders from being checked.
        command_id = min(targets, key=lambda value: (value <= self._last_target, value))
        self._last_target = command_id
        try:
            with self._session.execution_window():
                self._store.cancel(permit, command_id, evidence.generation, evidence.revision, verify, send, ready)
        except Exception:  # noqa: BLE001 - any claimed action stays visible for signed reconciliation
            return
