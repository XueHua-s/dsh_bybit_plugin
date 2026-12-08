"""Send a durable simulated-venue claim once through the owned native strategy."""

from time import time_ns
from typing import Protocol

from quant_data.commands import CommandRecord, CommandState
from quant_data.ledger import CommandLedger
from quant_execution.bybit_native_node import NativeOrder

from .admission import NativeDispatchClaim
from .bybit_entry_gate import EntryWindow
from .bybit_session import BybitAccountSession, BybitEntrySession, BybitSessionUnavailable


class NativeOrderSink(Protocol):
    def prepare(self, record: CommandRecord, now_ns: int) -> NativeOrder: ...

    def send(self, order: NativeOrder) -> None: ...


class NativeHandoff:
    """Owner-loop only. A local handoff returns no venue acknowledgement."""

    def __init__(self, session: BybitAccountSession, ledger: CommandLedger, sink: NativeOrderSink) -> None:
        self._session = session
        self._ledger = ledger
        self._sink = sink

    def submit(self, claim: NativeDispatchClaim, window: EntryWindow | None = None) -> CommandRecord:
        record = self._ledger.get(claim.command_id)
        mode = record.command.exit_mode
        if mode is None:
            if not isinstance(self._session, BybitEntrySession):
                raise BybitSessionUnavailable("native_entry_handoff_unavailable")
            account = self._session.require_ready(record.command.symbol)
        else:
            account = self._session.snapshot()
            if not account.protected or account.status != mode.value:
                raise BybitSessionUnavailable("native_exit_handoff_unavailable")
        if (claim.generation, claim.reconciliation_revision) != (account.generation, account.reconciliation_revision):
            raise BybitSessionUnavailable("native_handoff_stale")
        if record.state is not CommandState.DISPATCHING:
            raise BybitSessionUnavailable("native_handoff_unavailable")
        if (
            record.native_client_order_id != claim.native_client_order_id
            or record.command.account_ref != account.account_ref
            or record.command.environment.value != account.environment
        ):
            raise BybitSessionUnavailable("native_handoff_identity_mismatch")
        try:
            order = self._sink.prepare(record, time_ns())
            if order.client_order_id.value != record.native_client_order_id:
                raise ValueError("native_prepared_identity_mismatch")
            if mode is not None and not order.is_reduce_only:
                raise ValueError("native_exit_flag_missing")
        except (RuntimeError, ValueError, TypeError):
            self._session.protect("native_order_preparation_failed", command_id=record.id)
            raise BybitSessionUnavailable("native_order_preparation_failed") from None
        won, accepted = self._ledger.claim_native_dispatch(
            record.id,
            self._session.session_id,
            claim.generation,
            claim.reconciliation_revision,
            time_ns(),
            handoff=True,
        )
        if not won:
            raise BybitSessionUnavailable("native_handoff_unavailable")
        if claim.expires_at_ns is not None and time_ns() >= claim.expires_at_ns:
            self._session.protect("native_handoff_expired", command_id=record.id)
            raise BybitSessionUnavailable("native_handoff_expired")
        if window is not None:
            window.require()
        self._session.require_owner()
        try:
            self._sink.send(order)
        except Exception:  # noqa: BLE001 - ambiguous submit details never cross the adapter
            self._session.protect("native_handoff_uncertain", command_id=record.id)
            raise BybitSessionUnavailable("native_handoff_uncertain") from None
        return accepted
