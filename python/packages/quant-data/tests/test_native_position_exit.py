"""Exercise the protected exit at the durable admission and recovery boundary."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from test_command_ledger import intent, native_ready

from quant_data.commands import CommandRecord, CommandState, InvalidTransition, OrderCommand, OrderType, RiskCode, Side
from quant_data.ledger import CommandLedger
from quant_data.migrations import upgrade_sqlite
from quant_data.native_position_exit import require_position_exit
from quant_data.reconciliation_store import ReconciliationEvidence, ReconciliationStore

_SESSION = "native-session"
_ACCOUNT = "account-fixture"


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "position-exit.sqlite"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(path)
    return path


def _admit(ledger: CommandLedger, order: OrderCommand) -> CommandRecord:
    book = ledger.native_risk_book(_SESSION, _ACCOUNT, 0, 2, 20, position_exit=True)
    return ledger.admit_native(
        order,
        _SESSION,
        0,
        2,
        True,
        RiskCode.APPROVED,
        risk_book_version=book.version,
        policy_fingerprint="c" * 64,
        context_fingerprint="d" * 64,
        evaluated_at_ns=20,
        expires_at_ns=100,
        reservation_price=Decimal(100),
    )


def _exit_order(positions: ReconciliationStore, index: int) -> OrderCommand:
    positions.protect(_SESSION, "operator_fixture")
    positions.record(
        ReconciliationEvidence(
            _SESSION,
            2,
            {},
            [
                {
                    "symbol": "BTCUSDT",
                    "side": "BUY",
                    "quantity": "2",
                    "position_index": index,
                    "position_observed_at_ns": 19,
                }
            ],
            [],
            [],
            True,
            20,
        )
    )
    return replace(
        intent(), side=Side.SELL, reduce_only=True, immediate_or_cancel=True, expected_position_quantity=Decimal(2)
    )


def test_exit_cannot_bind_hedged_position(database: Path) -> None:
    ledger, store = native_ready(database)
    order = _exit_order(store, 1)
    with pytest.raises(InvalidTransition, match="not one-way"):
        _admit(ledger, order)
    assert ledger.find(order) is None


def test_restart_expires_exit_that_never_acquired_dispatch_and_releases_its_reservation(database: Path) -> None:
    ledger, store = native_ready(database)
    order = _exit_order(store, 0)
    record = _admit(ledger, order)
    assert record.state is CommandState.READY
    with pytest.raises(InvalidTransition, match="position exit outcome remains unresolved"):
        store.activate(_SESSION, 0, 2, 21)
    restarted = store.begin_generation(_SESSION, 0)
    assert restarted.protected
    current = ledger.get(record.id)
    assert current.state is CommandState.CANCELLED
    assert current.native_client_order_id == record.native_client_order_id
    assert ledger.events(record.id)[-1].event_id == "internal:native-expired-before-dispatch"
    store.record(ReconciliationEvidence(_SESSION, 3, {}, [], [], [], True, 22, generation=1))
    assert ledger.native_risk_book(_SESSION, _ACCOUNT, 1, 3, 22, position_exit=True).reservations == ()
    assert not ledger.claim_native_dispatch(record.id, _SESSION, 1, 3, 22)[0]


def test_exit_settlement_requires_signed_reduce_only_confirmation(database: Path) -> None:
    ledger, store = native_ready(database)
    record = _admit(ledger, _exit_order(store, 0))
    assert ledger.claim_native_dispatch(record.id, _SESSION, 0, 2, 21)[0]
    assert ledger.claim_native_dispatch(record.id, _SESSION, 0, 2, 22, handoff=True)[0]
    order = {
        "client_order_id": record.native_client_order_id,
        "venue_order_id": "exit-fixture",
        "symbol": "BTCUSDT",
        "side": "SELL",
        "status": "CANCELLED",
        "quantity": "1",
        "filled_quantity": "0",
        "timestamp_ns": 23,
    }
    unverified = store.record(ReconciliationEvidence(_SESSION, 3, {}, [], [order], [], True, 23))
    assert not unverified.complete and ledger.get(record.id).state is CommandState.DISPATCHING
    conditional = store.record(
        ReconciliationEvidence(
            _SESSION, 4, {}, [], [{**order, "reduce_only": True, "trigger_price": "95"}], [], True, 24
        )
    )
    assert not conditional.complete and ledger.get(record.id).state is CommandState.DISPATCHING
    verified = store.record(ReconciliationEvidence(_SESSION, 5, {}, [], [{**order, "reduce_only": True}], [], True, 25))
    assert verified.complete and ledger.get(record.id).state is CommandState.CANCELLED


@pytest.mark.parametrize("status", ["UNTRIGGERED", "TRIGGERED", "DEACTIVATED"])
def test_conditional_order_competes_with_position_exit_until_deactivated(database: Path, status: str) -> None:
    ledger, store = native_ready(database)
    intent = _exit_order(store, 0)
    book = ledger.native_risk_book(_SESSION, _ACCOUNT, 0, 2, 20, position_exit=True)
    snapshot = replace(book.reconciliation, orders=[{"symbol": intent.symbol, "status": status}])
    current = replace(book, reconciliation=snapshot)
    if status == "DEACTIVATED":
        require_position_exit(current, intent, 20)
    else:
        with pytest.raises(InvalidTransition, match="competing order"):
            require_position_exit(current, intent, 20)


def test_conditional_settlement_keeps_reservation_on_mismatch_and_partial_fill(database: Path) -> None:
    ledger, store = native_ready(database)
    command = replace(
        _exit_order(store, 0), order_type=OrderType.STOP_LIMIT, immediate_or_cancel=False, trigger_price=Decimal(100)
    )
    record = _admit(ledger, command)
    assert ledger.claim_native_dispatch(record.id, _SESSION, 0, 2, 21)[0]
    assert ledger.claim_native_dispatch(record.id, _SESSION, 0, 2, 22, handoff=True)[0]
    assert command.limit_price is not None
    identity = {
        "client_order_id": record.native_client_order_id,
        "venue_order_id": "condition-fixture",
        "symbol": "BTCUSDT",
        "side": "SELL",
    }
    report = {
        **identity,
        "status": "UNTRIGGERED",
        "quantity": "1",
        "filled_quantity": "0",
        "timestamp_ns": 23,
        "reduce_only": True,
        "trigger_price": "100",
        "trigger_direction": "fall",
        "trigger_basis": "LastPrice",
        "limit_price": str(command.limit_price),
    }
    changed = store.record(
        ReconciliationEvidence(_SESSION, 3, {}, [], [{**report, "trigger_basis": "MarkPrice"}], [], True, 23)
    )
    assert not changed.complete and ledger.get(record.id).state is CommandState.DISPATCHING
    accepted = store.record(ReconciliationEvidence(_SESSION, 4, {}, [], [report], [], True, 24))
    assert accepted.complete and ledger.get(record.id).state is CommandState.ACCEPTED
    partial = {**report, "status": "PARTIALLY_FILLED", "filled_quantity": "0.25", "timestamp_ns": 25}
    fill = {**identity, "trade_id": "trade-1", "quantity": "0.25"}
    invalid = store.record(
        ReconciliationEvidence(
            _SESSION, 5, {}, [], [partial], [{**fill, "price": str(command.limit_price - 1)}], True, 25
        )
    )
    assert not invalid.complete and ledger.get(record.id).state is CommandState.ACCEPTED
    fill["price"] = str(command.limit_price)
    assert store.record(ReconciliationEvidence(_SESSION, 6, {}, [], [partial], [fill], True, 26)).complete
    assert ledger.get(record.id).state is CommandState.PARTIALLY_FILLED
    assert ledger.get(record.id).cumulative_filled == Decimal("0.25")
    reserves = ledger.native_risk_book(_SESSION, _ACCOUNT, 0, 6, 26, position_exit=True).reservations
    assert len(reserves) == 1 and reserves[0].remaining_quantity == Decimal("0.75")
    cancelled = {**partial, "status": "CANCELLED", "timestamp_ns": 27}
    assert store.record(ReconciliationEvidence(_SESSION, 7, {}, [], [cancelled], [fill], True, 27)).complete
    assert ledger.get(record.id).state is CommandState.CANCELLED
    assert ledger.native_risk_book(_SESSION, _ACCOUNT, 0, 7, 27, position_exit=True).reservations == ()
