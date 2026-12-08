"""Ingest native paper evidence and keep depth consumption bound to a quote."""

from decimal import Decimal
from time import time_ns

from quant_data.admission_contracts import NativeObservation, PaperFundingSettlement
from quant_data.admission_store import AdmissionStore
from quant_data.commands import CommandRecord, CommandState, Side
from quant_data.ledger import CommandLedger
from quant_data.paper_trial_store import PaperTrialStore
from quant_execution.paper_runtime import PaperRuntime

_STATES = {
    "ACCEPTED": CommandState.ACCEPTED,
    "PARTIALLY_FILLED": CommandState.PARTIALLY_FILLED,
    "FILLED": CommandState.FILLED,
    "CANCELED": CommandState.CANCELLED,
    "CANCELLED": CommandState.CANCELLED,
    "REJECTED": CommandState.REJECTED,
    "DENIED": CommandState.REJECTED,
}
_TRANSITIONS = frozenset(
    {"OrderAccepted", "OrderFilled", "OrderCanceled", "OrderRejected", "OrderDenied", "OrderExpired"}
)
_ZERO = Decimal(0)
_TERMINAL = frozenset({CommandState.CANCELLED, CommandState.REJECTED, CommandState.RISK_REJECTED, CommandState.FILLED})


class UnknownPaperOrder(RuntimeError):
    pass


class PaperObservations:
    """Used by one paper admission owner while its serialization lock is held."""

    def __init__(self, session: str, owner: str) -> None:
        self._session = session
        self._owner = owner
        self._ids: dict[str, str] = {}
        self._totals: dict[str, tuple[Decimal, Decimal]] = {}
        self._consumed: dict[tuple[str, Side], Decimal] = {}

    def register(self, record: CommandRecord) -> None:
        self._ids[record.native_client_order_id] = record.id

    def consumed(self, symbol: str, side: Side) -> Decimal:
        return self._consumed.get((symbol, side), _ZERO)

    def advance_depth(self, symbol: str) -> None:
        for side in Side:
            self._consumed.pop((symbol, side), None)

    def settle_order(
        self, store: AdmissionStore, ledger: CommandLedger, runtime: PaperRuntime, order: CommandRecord
    ) -> CommandRecord:
        if runtime.snapshot().open_order_ids == (order.native_client_order_id,):
            runtime.cancel(order.native_client_order_id)
        self.drain(store, ledger, runtime)
        record = store.get(order.id, self._session, self._owner)
        if runtime.snapshot().open_order_ids or record.state not in _TERMINAL:
            raise RuntimeError("research_order_unsettled")
        return record

    def settle_funding(
        self, store: AdmissionStore, runtime: PaperRuntime, journal: PaperTrialStore, terms: PaperFundingSettlement
    ) -> None:
        durable = store.snapshot(self._session, self._owner)
        before = runtime.snapshot()
        native = next((item for item in before.instruments if item.symbol == terms.symbol), None)
        position = next((item.quantity for item in durable.positions if item.symbol == terms.symbol), _ZERO)
        adjustment = terms.cash_delta(position)
        if (
            durable.protected
            or durable.reservations
            or before.status != "running"
            or before.open_order_ids
            or native is None
            or native.position_quantity != position
            or before.balance_total != durable.balance
            or before.balance_free + adjustment < 0
        ):
            raise RuntimeError("research_funding_unreconciled")
        after = runtime.settle_funding(terms)
        if (
            after.status != "running"
            or after.open_order_ids
            or after.instruments != before.instruments
            or after.realized_pnl != before.realized_pnl
            or after.balance_total != before.balance_total + adjustment
            or after.balance_free != before.balance_free + adjustment
        ):
            raise RuntimeError("research_funding_native_mismatch")
        journal.settle_funding(self._owner, durable.generation, time_ns(), terms, after.balance_total)

    def drain(self, store: AdmissionStore, ledger: CommandLedger, runtime: PaperRuntime) -> None:
        for event in runtime.read_events():
            command_id = self._ids.get(event.client_order_id)
            if command_id is None:
                raise UnknownPaperOrder("unknown_native_event")
            state = _STATES.get(event.status) if event.event_type in _TRANSITIONS else None
            if state is None:
                store.record_native(
                    self._session,
                    self._owner,
                    command_id,
                    event.event_id,
                    event.event_type,
                    event.timestamp_ns,
                )
                continue
            notional, fee = self._totals.get(command_id, (_ZERO, _ZERO))
            if event.last_fill_quantity:
                notional += event.last_fill_quantity * (event.last_fill_price or _ZERO)
                fee += event.commission or _ZERO
                command = ledger.get(command_id).command
                key = (command.symbol, command.side)
                self._consumed[key] = self._consumed.get(key, _ZERO) + event.last_fill_quantity
            self._totals[command_id] = (notional, fee)
            store.observe(
                self._session,
                self._owner,
                NativeObservation(
                    command_id,
                    event.event_id,
                    state,
                    event.cumulative_filled_quantity,
                    notional,
                    fee,
                    event.timestamp_ns,
                ),
            )
