"""Demo-owned dashboard facts and protective control; no venue IO."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from threading import Event
from time import time_ns

import pytest
from fastapi.testclient import TestClient
from quant_data.commands import CommandState, Environment, InvalidTransition, OrderCommand, OrderType, RiskCode, Side
from quant_data.ledger import CommandLedger
from quant_data.models import ExecutionCommand
from quant_data.native_cancel import NativeCancelStore
from quant_data.native_entry_control import NativeEntryControl
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_store import ReconciliationEvidence
from quant_engine.bybit_demo_control import DemoEntryControlStatus, DemoEntryRequest, DemoProtectiveControl
from quant_engine.bybit_demo_status import DemoOwnerStatus, create_demo_status_app
from quant_engine.bybit_entry_gate import BybitEntryGate
from quant_engine.bybit_session import BybitEntrySession
from quant_engine.bybit_stop_drain import BybitStopDrain
from quant_engine.native_risk_observation import native_risk_view
from quant_engine.paper_config import Capability
from quant_engine.trading_observation import demo_book
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

SESSION, ACCOUNT = "demo-dashboard", "demo-account"
OBSERVE = Capability(b"demo-observation-fixture-00000000001", SESSION, frozenset({"observe"}))
CONTROL = Capability(b"demo-protective-fixture-00000000001", SESSION, frozenset({"control"}))
ORIGIN = "http://127.0.0.1:8769"


def opened(
    engine: Engine, *, session_id: str = SESSION, account_ref: str = ACCOUNT, uid: str = "81234567"
) -> BybitEntrySession:
    session = BybitEntrySession(
        sessionmaker(engine),
        session_id=session_id,
        account_ref=account_ref,
        config_fingerprint="a" * 64,
        binding=ProfileBinding("demo-profile", uid, None, "demo", "linear", BybitRestEndpoint.DEMO.value),
        environment=ReconciliationEnvironment.DEMO,
        demo_entry_revision=0,
    )
    session.open()
    now = time_ns()
    position = {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "quantity": "2",
        "average_entry_price": "100",
        "position_index": 0,
        "mark_price": "101",
        "risk_observed_at_ns": now,
    }
    fill = {
        "trade_id": "demo-fill",
        "venue_order_id": "demo-order",
        "symbol": "BTCUSDT",
        "side": "BUY",
        "quantity": "0.1",
        "price": "100",
        "timestamp_ns": now - 10,
    }
    session.record_reconciliation(
        ReconciliationEvidence(
            session_id,
            1,
            {},
            [position],
            [],
            [fill],
            True,
            now,
            environment=ReconciliationEnvironment.DEMO,
        )
    )
    session.activate(1, now)
    return session


def controls(
    target: Path | str, engine: Engine, session: BybitEntrySession
) -> tuple[BybitEntryGate, DemoProtectiveControl]:
    control = NativeEntryControl(
        sessionmaker(engine), session.session_id, session.account_ref, environment=Environment.DEMO
    )
    gate = BybitEntryGate(target if isinstance(target, Path) else engine, control)
    drain = BybitStopDrain(
        gate,
        session,
        NativeCancelStore(sessionmaker(engine), session.session_id, environment=ReconciliationEnvironment.DEMO),
    )
    return gate, DemoProtectiveControl(session, gate, drain, (), enabled=True, cancellation_enabled=False)


def test_demo_risk_fills_and_scope_use_its_reconciliation(venue_storage: tuple[Path | str, Engine]) -> None:
    _, engine = venue_storage
    session = opened(engine)
    account, snapshot = session.observation()
    assert snapshot is not None
    view = native_risk_view(session, account, snapshot, protected=False, policy=None)
    assert view.environment == "demo" and view.limits is None
    assert view.exposure and view.exposure.gross_position_usdt == "202"
    book = demo_book(snapshot, session.recent_fills(snapshot))
    assert book.environment == "demo" and book.recent_fills
    assert book.recent_fills[0].trade_id == "demo-fill" and book.recent_fills[0].price == "100"
    for invalid in (
        replace(snapshot, session_id="another"),
        replace(snapshot, generation=1),
        replace(snapshot, revision=2),
        replace(snapshot, observed_at_ns=time_ns() - 31_000_000_000),
        replace(snapshot, environment=ReconciliationEnvironment.TESTNET),
    ):
        withheld = native_risk_view(session, account, invalid, protected=False, policy=None)
        assert withheld.exposure is None and withheld.valuation_time_ms is None and withheld.protected
    with pytest.raises(ValueError, match="scope_invalid"):
        native_risk_view(session, replace(account, session_id="another"), snapshot, protected=False, policy=None)
    session.begin_generation()
    now = time_ns()
    future = {
        "trade_id": "future-demo-fill",
        "venue_order_id": "demo-order",
        "symbol": "BTCUSDT",
        "side": "BUY",
        "quantity": "0.1",
        "price": "100",
        "timestamp_ns": now + 1_000_000_000,
    }
    assert isinstance(snapshot.executions, list)
    later = session.record_reconciliation(
        ReconciliationEvidence(
            SESSION,
            2,
            {},
            snapshot.positions,
            [],
            [*snapshot.executions, future],
            True,
            now,
            generation=1,
            environment=ReconciliationEnvironment.DEMO,
        )
    )
    restored = demo_book(later, session.recent_fills(later))
    assert restored.generation == 1 and restored.recent_fills
    assert [row.trade_id for row in restored.recent_fills] == ["demo-fill"]


def test_demo_control_api_has_separate_authority_and_durable_identity(venue_storage: tuple[Path | str, Engine]) -> None:
    target, engine = venue_storage
    session = opened(engine)
    gate, control = controls(target, engine, session)

    def status() -> DemoOwnerStatus:
        current, snapshot = session.observation()
        return DemoOwnerStatus(
            session_id=SESSION,
            generation=current.generation,
            reconciliation_revision=current.reconciliation_revision,
            ready=True,
            private_stream_healthy=True,
            queued_events=0,
            reconnects=0,
            reconciliation_complete=True,
            reconciliation_failed=False,
            reconciliation_latency_ms=None,
            entry_control=control.status(snapshot),
        )

    def risk():
        current, snapshot = session.observation()
        return native_risk_view(session, current, snapshot, protected=current.protected, policy=None)

    def book():
        snapshot = session.latest_reconciliation()
        return demo_book(snapshot, session.recent_fills(snapshot))

    app = create_demo_status_app(
        OBSERVE,
        "127.0.0.1:8769",
        status,
        book,
        lambda _: None,
        lambda _: None,
        read_risk=risk,
        control_capability=CONTROL,
        change_entry=control.change,
    )
    observer, operator = ({"Authorization": "Bearer " + item.token.decode()} for item in (OBSERVE, CONTROL))
    body = {"environment": "demo", "session_id": SESSION, "request_id": "demo-stop", "action": "stop"}
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get("/api/v1/demo/risk").status_code == 401
        assert client.get("/api/v1/demo/risk", headers=operator).status_code == 401
        assert client.get("/api/v1/demo/risk", headers=observer).json()["environment"] == "demo"
        assert client.get("/api/v1/demo/book", headers=observer).json()["recent_fills"][0]["trade_id"] == "demo-fill"
        endpoint = "/api/v1/demo/entry-control"
        assert client.post(endpoint, headers=observer, json=body).status_code == 401
        assert client.post(endpoint, headers={**operator, "Origin": ORIGIN}, json=body).status_code == 403
        assert client.post(endpoint, headers=operator, json=body | {"environment": "testnet"}).status_code == 422
        assert client.post(endpoint, headers=operator, json=body | {"session_id": "foreign"}).status_code == 403
        assert client.post(endpoint, headers=operator, json=body | {"action": "open"}).status_code == 422
        assert client.post(endpoint, headers=operator, json=body | {"padding": "x" * 2048}).status_code == 422
        applied = client.post(endpoint, headers=operator, json=body)
        assert applied.status_code == 200
        assert client.post(endpoint, headers=operator, json=body).json() == applied.json()
        assert client.post(endpoint, headers=operator, json=body | {"action": "freeze"}).status_code == 409
        legacy = client.get("/api/v1/demo/status", headers=observer).json()
        assert set(legacy) == {
            "environment",
            "session_id",
            "generation",
            "reconciliation_revision",
            "protected",
            "ready",
            "private_stream_healthy",
            "queued_events",
            "reconnects",
            "reconciliation_complete",
            "reconciliation_failed",
            "reconciliation_latency_ms",
        }
        assert "reconciliation_latency_ms" in legacy and legacy["reconciliation_latency_ms"] is None
        state = client.get("/api/v1/demo/status?include_entry_control=true", headers=observer).json()["entry_control"]
        assert client.get("/api/v1/demo/status?include_entry_control=false", headers=observer).json() == legacy
        assert (
            client.get("/api/v1/demo/status?include_entry_control=not-a-boolean", headers=observer).status_code == 422
        )
        assert state["mode"] == "stop" and state["frozen"] and not state["cancellation_enabled"]
        assert gate.control.state().revision == applied.json()["applied_revision"]
    restarted_gate, restarted = controls(target, engine, session)
    assert (
        restarted.change(DemoEntryRequest.model_validate(body)).applied_revision == applied.json()["applied_revision"]
    )
    assert restarted_gate.control.state().mode == "stop"
    disabled = create_demo_status_app(OBSERVE, "127.0.0.1:8769", status, book, lambda _: None, lambda _: None)
    with TestClient(disabled, base_url=ORIGIN) as client:
        assert (
            client.post("/api/v1/demo/entry-control", headers=observer, json=body).json()["detail"]
            == "entry_control_disabled"
        )
        assert client.get("/api/v1/demo/risk", headers=observer).status_code == 503


def test_demo_stop_serializes_with_entry_and_is_scoped(venue_storage: tuple[Path | str, Engine]) -> None:
    target, engine = venue_storage
    sessions = sessionmaker(engine)

    def check_interleaving(winner: str, uid: str) -> None:
        session_id, account_ref = f"{SESSION}-{winner}", f"{ACCOUNT}-{winner}"
        session = opened(engine, session_id=session_id, account_ref=account_ref, uid=uid)
        gate, protective = controls(target, engine, session)
        authorized = gate.control.state()
        opening_held, stop_contended, stop_invoked, stopped = Event(), Event(), Event(), Event()
        ordered: list[str] = []
        ledger = CommandLedger(sessions)
        now = time_ns()
        book = ledger.native_risk_book(session_id, account_ref, 0, 1, now, environment=Environment.DEMO)
        command = OrderCommand(
            Environment.DEMO,
            account_ref,
            f"racing-new-entry-{winner}",
            "BTCUSDT",
            Side.BUY,
            OrderType.LIMIT,
            Decimal("0.001"),
            Decimal(100),
            immediate_or_cancel=True,
        )

        def opening() -> None:
            if winner == "stop":
                assert stopped.wait(5), "stop must commit before the stale opening attempt"
            try:
                with gate.opening_window(authorized):
                    opening_held.set()
                    if winner == "opening":
                        assert stop_contended.wait(5), "stop must observe the actual occupied entry lock"
                        assert stop_invoked.wait(5), "protective control must be invoked while opening owns the gate"
                        assert not stopped.is_set()
                    admitted = ledger.admit_native(
                        command,
                        session_id,
                        0,
                        1,
                        True,
                        RiskCode.APPROVED,
                        risk_book_version=book.version,
                        policy_fingerprint="b" * 64,
                        context_fingerprint="c" * 64,
                        evaluated_at_ns=now,
                        expires_at_ns=now + 30_000_000_000,
                        reservation_price=Decimal(100),
                    )
                    assert admitted.state is CommandState.READY
                    ordered.append("admitted")
            except InvalidTransition:
                ordered.append("fenced")

        def stop() -> None:
            if winner == "opening":
                assert opening_held.wait(5), "opening must acquire the real gate first"
                # This nonblocking probe proves real SQLite/PG lock contention, not scheduler order.
                with pytest.raises(InvalidTransition, match="entry control lock busy"), gate.serialized():
                    pytest.fail("stop acquired an entry gate still owned by opening")
                stop_contended.set()
            stop_invoked.set()
            protective.change(
                DemoEntryRequest(
                    environment="demo", session_id=session_id, request_id=f"race-stop-{winner}", action="stop"
                )
            )
            ordered.append("stopped")
            stopped.set()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.submit(opening), pool.submit(stop)
            first.result(timeout=10)
            second.result(timeout=10)
        assert ordered == (["admitted", "stopped"] if winner == "opening" else ["stopped", "fenced"])
        with sessions() as db:
            rows = list(db.scalars(select(ExecutionCommand).where(ExecutionCommand.account_ref == account_ref)))
            assert len(rows) == (1 if winner == "opening" else 0)
            if rows:
                assert rows[0].environment == Environment.DEMO.value
                assert rows[0].state == CommandState.CANCELLED.value  # stop expires this undispatched intent
        assert gate.control.state().mode == "stop"
        assert session.snapshot().protected and session.snapshot().environment == ReconciliationEnvironment.DEMO.value
        with pytest.raises(InvalidTransition), gate.opening_window(authorized):
            pytest.fail("stopped entry reopened")
        with pytest.raises(InvalidTransition):
            NativeEntryControl(sessions, session_id, account_ref, environment=Environment.TESTNET).state()

    # Keep the existing [sqlite]/[postgres] CI selectors; each runs both forced interleavings.
    check_interleaving("opening", "81234567")
    check_interleaving("stop", "81234568")


def test_demo_status_opt_in_preserves_legacy_shape_nulls_and_internal_reads() -> None:
    current = DemoOwnerStatus(
        session_id=SESSION,
        generation=0,
        reconciliation_revision=0,
        ready=False,
        private_stream_healthy=False,
        queued_events=0,
        reconnects=0,
        reconciliation_complete=None,
        reconciliation_failed=False,
        reconciliation_latency_ms=None,
        entry_control=DemoEntryControlStatus.model_validate(
            {
                "control_enabled": False,
                "cancellation_enabled": False,
                "mode": "open",
                "frozen": False,
                "revision": 0,
                "managed_pending": 0,
                "outside_native_scope": 0,
                "other_open_orders": None,
                "latest_cancel_outcome": None,
                "latest_cancel_reasons": (),
            }
        ),
    )

    def no_book():
        raise ValueError("no fresh book")

    app = create_demo_status_app(OBSERVE, "127.0.0.1:8769", lambda: current, no_book, lambda _: None, lambda _: None)
    headers = {"Authorization": "Bearer " + OBSERVE.token.decode()}
    with TestClient(app, base_url=ORIGIN) as client:
        baseline = client.get("/api/v1/demo/status", headers=headers)
        assert baseline.status_code == 200
        old = baseline.json()
        assert set(old) == {
            "environment",
            "session_id",
            "generation",
            "reconciliation_revision",
            "protected",
            "ready",
            "private_stream_healthy",
            "queued_events",
            "reconnects",
            "reconciliation_complete",
            "reconciliation_failed",
            "reconciliation_latency_ms",
        }
        assert old["reconciliation_complete"] is None and old["reconciliation_latency_ms"] is None
        extended = client.get("/api/v1/demo/status?include_entry_control=true", headers=headers).json()
        assert extended.pop("entry_control")["control_enabled"] is False
        assert extended == old
        assert client.get("/api/v1/demo/status?include_entry_control=false", headers=headers).json() == old
        trading = client.get("/api/v1/bybit/status", headers=headers)
        assert trading.status_code == 200 and trading.json()["environment"] == "demo"
        assert trading.json()["reconciliation_complete"] is None
    assert current.entry_control is not None  # Default serialization must not mutate the live source object.
