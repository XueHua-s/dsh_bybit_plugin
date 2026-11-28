"""Authorize and reconcile one native cancellation without enabling exposure."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from time import time_ns
from typing import Literal, Protocol

from quant_data.commands import CommandState, LedgerConflict, identifier
from quant_data.native_cancel import NativeCancelStore, NativeCancelTarget
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_http_provider import BybitDemoReconciliationReader, BybitReadOnlyProvider
from quant_execution.bybit_native_node import NativeNodeHealth
from quant_execution.bybit_preflight import require_testnet_trade_key

from .bybit_entry_gate import EntryWindow
from .bybit_operator_frame import OperatorReceipt, parse_operator_frame
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitAccountSession

_TERMINAL = frozenset({CommandState.FILLED, CommandState.CANCELLED, CommandState.REJECTED})


class CancelRuntime(Protocol):
    def health(self) -> NativeNodeHealth: ...

    def verify_cancel(self, target: NativeCancelTarget) -> None: ...

    def cancel(self, target: NativeCancelTarget) -> None: ...


@dataclass(frozen=True)
class OperatorCancel:
    request_id: str
    command_id: str
    expires_at_ns: int
    environment: Literal["demo", "testnet"] = "testnet"

    @classmethod
    def parse(
        cls,
        frame: bytes,
        *,
        session_id: str,
        account_ref: str,
        profile_ref: str,
        environment: Literal["demo", "testnet"] = "testnet",
    ) -> "OperatorCancel":
        body, expires = parse_operator_frame(
            frame,
            {"request_id", "command_id"},
            session_id=session_id,
            account_ref=account_ref,
            profile_ref=profile_ref,
            environment=environment,
        )
        request, command = body["request_id"], body["command_id"]
        if not isinstance(request, str) or not isinstance(command, str):
            raise TypeError("operator_cancel_ids_required")
        return cls(identifier(request, "cancel request"), identifier(command, "command"), expires, environment)


class OperatorCancelExecution:
    status_field = "operator_cancel"

    def __init__(
        self,
        action: OperatorCancel,
        session: BybitAccountSession,
        store: NativeCancelStore,
        *,
        cancel_window: Callable[[], AbstractContextManager[EntryWindow | None]] = nullcontext,
    ) -> None:
        if action.environment != session.binding().environment:
            raise ValueError("operator_cancel_environment_mismatch")
        self._action = action
        self._session = session
        self._store = store
        self._cancel_window = cancel_window

    def prior_receipt(self, symbols: tuple[str, ...], *, stopping: Callable[[], bool]) -> OperatorReceipt | None:
        """Resolve replays and refusals before a native node is needed."""
        action = self._action
        try:
            prior = self._store.lookup(action.request_id, action.command_id)
        except LedgerConflict:
            return OperatorReceipt("refused", ("operator_cancel_request_conflict",))
        if prior is not None:
            return OperatorReceipt("existing", command_id=prior.id)
        if stopping() or time_ns() >= action.expires_at_ns:
            return OperatorReceipt("refused", ("operator_cancel_authority_expired_or_stopping",))
        try:
            record = self._store.command(action.command_id)
        except (ValueError, RuntimeError):
            return OperatorReceipt("refused", ("operator_cancel_evidence_unavailable",))
        if record.command.symbol not in symbols:
            return OperatorReceipt("refused", ("operator_cancel_evidence_unavailable",))
        if record.state in _TERMINAL:
            return OperatorReceipt("already_terminal", command_id=record.id)
        return None

    async def attempt(
        self,
        snapshot: ReconciliationRecord | None,
        stream: BybitPrivateStream,
        native: CancelRuntime,
        provider: BybitReadOnlyProvider | BybitDemoReconciliationReader,
        symbols: tuple[str, ...],
        *,
        stopping: Callable[[], bool],
    ) -> OperatorReceipt | None:
        action = self._action
        receipt = self.prior_receipt(symbols, stopping=stopping)
        if receipt is not None:
            return receipt
        now = time_ns()
        try:
            if not _ready(snapshot, stream, native):
                return None
            generation = stream.health().generation
            binding = self._session.binding()
            if isinstance(provider, BybitDemoReconciliationReader):
                await asyncio.to_thread(provider.verified_trade_credential, binding)
            else:
                await asyncio.to_thread(require_testnet_trade_key, binding, provider, now // 1_000_000)
            current = await stream.reconcile()
            now = time_ns()
            if (
                current.generation != generation
                or not _ready(current, stream, native)
                or stopping()
                or now >= action.expires_at_ns
            ):
                return OperatorReceipt("refused", ("operator_cancel_evidence_changed",))
            record = self._store.command(action.command_id)
            if record.state in _TERMINAL:
                return OperatorReceipt("already_terminal", command_id=record.id)
            with self._cancel_window() as window:
                target = self._store.target(record.id, current.generation, current.revision, now)
                native.verify_cancel(target)
                claimed_at = time_ns()
                if claimed_at >= action.expires_at_ns:
                    return OperatorReceipt("refused", ("operator_cancel_authority_expired_or_stopping",))
                if not self._store.claim(action.request_id, target, current.generation, current.revision, claimed_at):
                    return OperatorReceipt("existing", command_id=record.id)
                return self._send(native, target, window)
        except (ValueError, RuntimeError):
            return OperatorReceipt("refused", ("operator_cancel_evidence_unavailable",))

    def _send(self, native: CancelRuntime, target: NativeCancelTarget, window: EntryWindow | None) -> OperatorReceipt:
        self._session.snapshot()
        if time_ns() >= self._action.expires_at_ns:
            return OperatorReceipt("reconciliation_pending", ("operator_cancel_expired_at_handoff",), target.command.id)
        if window is not None:
            window.require()
        self._session.require_owner()
        try:
            native.cancel(target)
        except Exception:  # noqa: BLE001 - a native adapter exception can contain raw transport details
            return OperatorReceipt(
                "reconciliation_pending", ("operator_cancel_handoff_unconfirmed",), target.command.id
            )
        return OperatorReceipt("handed_off", command_id=target.command.id)


def _ready(snapshot: ReconciliationRecord | None, stream: BybitPrivateStream, native: CancelRuntime) -> bool:
    private, node = stream.health(), native.health()
    return (
        snapshot is not None
        and snapshot.complete
        and private.healthy
        and private.queued_events == 0
        and private.generation == snapshot.generation
        and node.state == "connected"
        and node.execution_event_queue == 0
    )
