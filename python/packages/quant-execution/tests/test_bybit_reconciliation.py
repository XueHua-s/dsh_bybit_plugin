"""Offline reconciliation projection tests; no Bybit transport is used."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from quant_data.commands import CommandRecord, CommandState, Environment, OrderCommand, OrderType, RiskCode, Side
from quant_data.ledger import CommandLedger
from quant_data.models import AccountSession
from quant_data.native_execution_evidence import terminal_signed_execution
from quant_data.reconciliation_events import NativeEventEvidence
from quant_data.reconciliation_store import ReconciliationStore
from quant_execution.bybit_reconciliation import (
    BybitReconciliationBatch,
    BybitReconciliationProjector,
    ReconciliationError,
)
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2] / "quant-data"


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "execution.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path}")
    command.upgrade(config, "head")
    return path


def opened(path: Path) -> tuple[ReconciliationStore, Engine]:
    engine = create_engine(f"sqlite:///{path}")
    store = ReconciliationStore(sessionmaker(engine))
    store.open_session("session", "account", "a" * 64, expected_uid="uid")
    return store, engine


def batch(**overrides: object) -> BybitReconciliationBatch:
    values: dict[str, object] = {
        "session_id": "session",
        "generation": 0,
        "revision": 1,
        "observed_at_ns": 1_000_000_000,
        "wallet": {
            "account_type": "UNIFIED",
            "total_equity_usdt": "1000",
            "available_margin_usdt": "900",
            "observed_at_ns": 1_000_000_000,
        },
        "positions": [],
        "orders": [],
        "executions": [],
        "expected_client_order_ids": (),
        "expected_venue_order_ids": (),
    }
    values.update(overrides)
    return BybitReconciliationBatch(**values)  # type: ignore[arg-type]


def order(
    *, status: str = "New", client_order_id: str | None = "client-1", filled_quantity: str = "0"
) -> dict[str, object]:
    return {
        "event_id": "order-event-1",
        "client_order_id": client_order_id,
        "venue_order_id": "venue-1",
        "symbol": "BTCUSDT",
        "side": "Buy",
        "status": status,
        "quantity": "1",
        "filled_quantity": filled_quantity,
        "timestamp_ns": 1_000_000_000,
        "reason": None,
    }


def execution(quantity: str) -> dict[str, object]:
    return {
        "event_id": "execution-event-1",
        "trade_id": "trade-1",
        "client_order_id": "client-1",
        "venue_order_id": "venue-1",
        "symbol": "BTCUSDT",
        "side": "Buy",
        "quantity": quantity,
        "price": "60000",
        "timestamp_ns": 1_000_000_000,
    }


def private_event() -> NativeEventEvidence:
    return NativeEventEvidence(
        event_id="private-1",
        event_type="order",
        state="ACCEPTED",
        occurred_at_ns=1_000_000_000,
        payload={"source": "private-stream", "status": "Accepted"},
        client_order_id="client-1",
        venue_order_id="venue-1",
    )


def test_rest_orders_and_executions_are_not_mislabelled_as_private_events(database: Path) -> None:
    store, engine = opened(database)
    try:
        result = BybitReconciliationProjector(store).project(
            batch(
                orders=[order(status="PartiallyFilled", filled_quantity="0.5")],
                executions=[execution("0.5")],
                expected_client_order_ids=("client-1",),
            ),
            now_ns=1_000_000_001,
        )
        assert result.complete
        assert result.orders == [
            {
                "event_id": "order-event-1",
                "client_order_id": "client-1",
                "venue_order_id": "venue-1",
                "symbol": "BTCUSDT",
                "side": "BUY",
                "status": "PARTIALLY_FILLED",
                "quantity": "1",
                "filled_quantity": "0.5",
                "timestamp_ns": 1_000_000_000,
                "reason": None,
            }
        ]
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM native_execution_events")).scalar_one() == 0
    finally:
        engine.dispose()


def test_only_explicit_private_events_enter_native_event_ledger(database: Path) -> None:
    store, engine = opened(database)
    try:
        BybitReconciliationProjector(store).project(
            batch(
                private_events=(private_event(),),
                expected_client_order_ids=("client-1",),
                expected_venue_order_ids=("venue-1",),
            ),
            now_ns=1_000_000_001,
        )
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM native_execution_events")).scalar_one() == 1
            assert (
                connection.execute(text("SELECT payload_json FROM native_execution_events"))
                .scalar_one()
                .find("private-stream")
                >= 0
            )
    finally:
        engine.dispose()


def test_projector_protects_complete_fill_with_mismatched_execution_quantity(database: Path) -> None:
    store, engine = opened(database)
    try:
        result = BybitReconciliationProjector(store).project(
            batch(
                orders=[order(status="Filled", filled_quantity="1")],
                expected_client_order_ids=("client-1",),
            ),
            now_ns=1_000_000_001,
        )
        assert not result.complete
        assert result.protected_reason == "execution_fill_mismatch"
    finally:
        engine.dispose()


def test_projector_protects_unknown_order_identity(database: Path) -> None:
    store, engine = opened(database)
    try:
        result = BybitReconciliationProjector(store).project(
            batch(orders=[order(client_order_id=None)]),
            now_ns=1_000_000_001,
        )
        assert not result.complete
        assert result.protected_reason == "unknown_order_identity"
    finally:
        engine.dispose()


def test_projector_protects_unlinked_private_event_identity(database: Path) -> None:
    store, engine = opened(database)
    try:
        result = BybitReconciliationProjector(store).project(
            batch(private_events=(private_event(),)),
            now_ns=1_000_000_001,
        )
        assert not result.complete
        assert result.protected_reason == "unknown_private_event_identity"
    finally:
        engine.dispose()


def test_batch_rejects_string_identity_collection() -> None:
    with pytest.raises(ReconciliationError, match="identity_invalid"):
        batch(expected_client_order_ids="client-1")


def _claim_fixture(store: ReconciliationStore, engine: Engine) -> tuple[CommandLedger, CommandRecord]:
    projector = BybitReconciliationProjector(store)
    assert projector.project(batch(), now_ns=1_000_000_000).complete
    assert not store.activate("session", 0, 1, 1_000_000_000).protected
    ledger = CommandLedger(sessionmaker(engine))
    record = _claim(ledger, "request")
    assert store.begin_generation("session", 0).protected
    return ledger, record


def _claim(ledger: CommandLedger, request_id: str) -> CommandRecord:
    record = ledger.admit_native(
        OrderCommand(
            Environment.TESTNET, "account", request_id, "BTCUSDT", Side.BUY, OrderType.LIMIT, Decimal(1), Decimal(100)
        ),
        "session",
        0,
        1,
        True,
        RiskCode.APPROVED,
        risk_book_version=ledger.native_risk_book("session", "account", 0, 1, 1_000_000_000).version,
        policy_fingerprint="b" * 64,
        context_fingerprint="c" * 64,
        evaluated_at_ns=1_000_000_000,
        expires_at_ns=2_000_000_000,
        reservation_price=Decimal(100),
    )
    claimed, record = ledger.claim_native_dispatch(record.id, "session", 0, 1, 1_000_000_001)
    assert claimed
    return record


def _reservation(engine: Engine, command_id: str) -> tuple[str, str] | None:
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT remaining_quantity, reserved_notional FROM execution_reservations WHERE command_id=:id"),
            {"id": command_id},
        ).one_or_none()
        return None if row is None else (str(row[0]), str(row[1]))


@pytest.mark.parametrize(
    ("terminal", "fill", "state"), [("Filled", "1", CommandState.FILLED), ("Cancelled", "0.5", CommandState.CANCELLED)]
)
def test_joined_testnet_reports_resolve_and_settle_original_order(
    database: Path, terminal: str, fill: str, state: CommandState
) -> None:
    store, engine = opened(database)
    try:
        ledger, record = _claim_fixture(store, engine)
        client = record.native_client_order_id
        projector = BybitReconciliationProjector(store)
        partial = batch(
            generation=1,
            revision=2,
            expected_client_order_ids=(client,),
            orders=[order(status="PartiallyFilled", client_order_id=client, filled_quantity="0.5")],
            executions=[{**execution("0.5"), "client_order_id": client}],
        )
        result = projector.project(partial, now_ns=1_000_000_001)
        assert result.complete
        assert projector.project(partial, now_ns=1_000_000_001) == result
        assert ledger.get(record.id).state is CommandState.PARTIALLY_FILLED
        assert _reservation(engine, record.id) == ("0.5", "50")
        assert not store.activate("session", 1, 2, 1_000_000_002).protected
        with sessionmaker(engine)() as db:
            account = db.get(AccountSession, "session")
            assert account is not None and terminal_signed_execution(db, account, "request") is None

        finished = batch(
            generation=1,
            revision=3,
            expected_client_order_ids=(client,),
            orders=[order(status=terminal, client_order_id=client, filled_quantity=fill)],
            executions=[
                {**execution("0.5"), "client_order_id": client, "fee_amount": "-0.020000", "fee_currency": "USDT"},
                *(
                    [{**execution("0.5"), "client_order_id": client, "trade_id": "trade-2", "event_id": "fill-2"}]
                    if fill == "1"
                    else []
                ),
            ],
        )
        assert not projector.project(replace(finished, private_stream_healthy=False), now_ns=1_000_000_003).complete
        assert ledger.get(record.id).state is CommandState.PARTIALLY_FILLED
        finished = replace(finished, revision=4)
        verified = projector.project(finished, now_ns=1_000_000_004)
        assert verified.complete
        outcome = ledger.get(record.id)
        assert outcome.native_client_order_id == client
        assert outcome.state is state
        assert outcome.cumulative_filled == Decimal(fill)
        assert _reservation(engine, record.id) is None
        assert projector.project(replace(finished, revision=5), now_ns=1_000_000_005).complete
        assert ledger.get(record.id).version == outcome.version
        assert not ledger.claim_native_dispatch(record.id, "session", 1, 5, 1_000_000_006)[0]
        store.open_session("other-session", "other-account", "a" * 64, expected_uid="other-uid")
        with sessionmaker(engine)() as db:
            account, other = db.get(AccountSession, "session"), db.get(AccountSession, "other-session")
            assert account is not None and other is not None
            signed = terminal_signed_execution(db, account, "request")
            assert signed is not None and signed.revision == 4 and signed.evidence_digest == verified.evidence_digest
            assert tuple(item.fee_usdt for item in signed.fills) == (
                (Decimal("-0.02"), None) if fill == "1" else (Decimal("-0.02"),)
            )
            assert terminal_signed_execution(db, other, "request") is None
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM native_execution_events")).scalar_one() == 0
    finally:
        engine.dispose()


def test_ambiguous_fees_leave_the_signed_quantity_available() -> None:
    base = execution("1") | {"fee_amount": "0.02", "fee_currency": "USDT"}
    snapshot = BybitReconciliationProjector.normalize(
        batch(
            expected_client_order_ids=("client-1",),
            orders=[order(status="Filled", filled_quantity="1")],
            executions=[base, base | {"fee_amount": "0.03"}],
        ),
        now_ns=1_000_000_000,
    )
    assert snapshot.complete
    assert isinstance(snapshot.executions, list) and len(snapshot.executions) == 1
    assert "fee_amount" not in snapshot.executions[0] and snapshot.executions[0]["quantity"] == "1"


@pytest.mark.parametrize("change", ["symbol", "venue", "duplicate_trade"])
def test_conflicting_native_settlement_protects_and_preserves_reservation(database: Path, change: str) -> None:
    store, engine = opened(database)
    try:
        ledger, record = _claim_fixture(store, engine)
        client = record.native_client_order_id
        projector = BybitReconciliationProjector(store)
        partial = batch(
            generation=1,
            revision=2,
            expected_client_order_ids=(client,),
            orders=[order(status="PartiallyFilled", client_order_id=client, filled_quantity="0.5")],
            executions=[{**execution("0.5"), "client_order_id": client}],
        )
        assert projector.project(partial, now_ns=1_000_000_001).complete
        original = ledger.get(record.id)
        assert not store.activate("session", 1, 2, 1_000_000_002).protected
        report = order(status="Filled", client_order_id=client, filled_quantity="1")
        fill = {**execution("1"), "client_order_id": client}
        if change == "symbol":
            report["symbol"] = fill["symbol"] = "ETHUSDT"
        elif change == "venue":
            report["venue_order_id"] = fill["venue_order_id"] = "other-venue"
        fills = [fill]
        if change == "duplicate_trade":
            fill["quantity"] = "0.5"
            fills.append({**fill, "event_id": "separate-event-same-trade"})
        conflict = replace(partial, revision=3, orders=[report], executions=fills)
        result = projector.project(conflict, now_ns=1_000_000_003)
        assert not result.complete and result.protected_reason == "native_report_settlement_conflict"
        assert store.account_session("session").protected
        assert ledger.get(record.id) == original
        assert _reservation(engine, record.id) == ("0.5", "50")
        assert projector.project(conflict, now_ns=1_000_000_003) == result
    finally:
        engine.dispose()


@pytest.mark.parametrize("change", ["symbol", "duplicate_trade"])
def test_conflict_rolls_back_settlement_of_other_native_orders_in_same_revision(database: Path, change: str) -> None:
    store, engine = opened(database)
    try:
        projector = BybitReconciliationProjector(store)
        assert projector.project(batch(), now_ns=1_000_000_000).complete
        assert not store.activate("session", 0, 1, 1_000_000_000).protected
        ledger = CommandLedger(sessionmaker(engine))
        first = _claim(ledger, "a-first")
        second = _claim(ledger, "b-second")
        valid = order(status="Filled", client_order_id=first.native_client_order_id, filled_quantity="1")
        invalid = {
            **order(status="Filled", client_order_id=second.native_client_order_id, filled_quantity="1"),
            "symbol": "ETHUSDT" if change == "symbol" else "BTCUSDT",
            "event_id": "second-order",
            "venue_order_id": "venue-2",
        }
        fills = [
            {**execution("1"), "client_order_id": first.native_client_order_id},
            {
                **execution("1"),
                "symbol": invalid["symbol"],
                "client_order_id": second.native_client_order_id,
                "venue_order_id": "venue-2",
                "event_id": "second-fill",
            },
        ]
        result = projector.project(
            batch(
                revision=2,
                orders=[valid, invalid],
                executions=fills,
                expected_client_order_ids=(first.native_client_order_id, second.native_client_order_id),
            ),
            now_ns=1_000_000_002,
        )
        assert result.protected_reason == "native_report_settlement_conflict"
        assert ledger.get(first.id) == first
        assert ledger.get(second.id) == second
        assert _reservation(engine, first.id) == ("1", "100")
        assert _reservation(engine, second.id) == ("1", "100")
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("states", "complete"),
    [
        (("Untriggered", "Triggered", "New", "Cancelled"), True),
        (("Untriggered", "Deactivated"), True),
        (("Triggered", "Untriggered"), False),
    ],
)
def test_conditional_order_progression(states: tuple[str, ...], complete: bool) -> None:
    rows = [
        {
            **order(status=state),
            "event_id": f"step-{index}",
            "timestamp_ns": 1_000_000_000 + index,
            "trigger_price": "60000.2500",
            "trigger_direction": "rise",
            "trigger_basis": "MarkPrice",
            "stop_order_type": "TakeProfit",
        }
        for index, state in enumerate(states)
    ]
    projected = BybitReconciliationProjector.normalize(
        batch(orders=rows, expected_client_order_ids=("client-1",)), now_ns=1_000_000_100
    )
    assert projected.complete is complete
    if not complete:
        assert projected.protected_reason == "order_progression_invalid"
    assert isinstance(projected.orders, list)
    assert [row["status"] for row in projected.orders] == [state.upper() for state in states]
    assert all(row["trigger_price"] == "60000.25" for row in projected.orders)
    assert all(row["stop_order_type"] == "TakeProfit" for row in projected.orders)
