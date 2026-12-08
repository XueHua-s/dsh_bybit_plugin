"""Capture the synthetic book under its existing owner lock."""

import asyncio
from time import time_ns

from quant_data.commands import CommandState
from quant_data.trading_event_read import TradingJournalPage

from .paper_admission import PaperAdmission, PaperUnavailable
from .trading_observation import TradingBook, paper_book

_LIVE_COMMANDS = {
    CommandState.ADMITTED,
    CommandState.READY,
    CommandState.DISPATCHING,
    CommandState.ACCEPTED,
    CommandState.PARTIALLY_FILLED,
    CommandState.RECONCILIATION_REQUIRED,
}


async def capture_paper_book(admission: PaperAdmission) -> TradingBook:
    def capture() -> TradingBook:
        with admission._lock:
            try:
                store = admission._store
                if store is None:
                    raise PaperUnavailable("paper_book_unavailable")
                if admission._state == "running":
                    admission._drain()
                durable = store.snapshot(admission.config.session_id, admission._owner)
                orders = tuple(
                    store.get(item.command_id, durable.session_id, admission._owner) for item in durable.reservations
                )
                if any(row.state not in _LIVE_COMMANDS for row in orders):
                    raise PaperUnavailable("paper_book_orders_unreconciled")
                native = None
                if admission._state == "running" and admission._runtime is not None and not durable.protected:
                    native = admission._runtime.snapshot()
                now = time_ns()
                if native is not None and not (
                    native.process_alive
                    and native.status == "running"
                    and native.event_stream_complete
                    and native.failure_reason is None
                    and 0 <= now - native.market_timestamp_ns <= admission.config.policy.snapshot_ttl_ms * 1_000_000
                    and {item.symbol: item.quantity for item in durable.positions if item.quantity}
                    == {item.symbol: item.position_quantity for item in native.instruments if item.position_quantity}
                    and set(native.open_order_ids) <= {row.native_client_order_id for row in orders}
                ):
                    native = None
                return paper_book(durable, native, orders, now // 1_000_000)
            except Exception:  # noqa: BLE001 - a read failure cannot disclose raw persistence or IPC data
                raise PaperUnavailable("paper_book_unavailable") from None

    return await asyncio.to_thread(capture)


async def read_paper_events(admission: PaperAdmission, after: int | None) -> TradingJournalPage:
    def read() -> TradingJournalPage:
        with admission._lock:
            store = admission._store
            if store is None:
                raise PaperUnavailable("paper_journal_unavailable")
            return store.trading_events(admission.config.session_id, admission._owner, after)

    return await asyncio.to_thread(read)
