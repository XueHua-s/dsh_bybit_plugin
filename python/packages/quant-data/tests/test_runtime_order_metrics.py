"""Verify committed first-response counters and migration on isolated databases."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from test_admission_store import admitted, decision, intent, obs, opened, store
from test_reconciliation_store import evidence, native_event

from alembic import command as alembic_command
from quant_data.admission_store import AdmissionStore
from quant_data.commands import CommandState, Environment, RiskCode
from quant_data.ledger import _transition_in_session
from quant_data.migrations import migration_config, upgrade_sqlite
from quant_data.models import AccountSession
from quant_data.native_admission_record import NativeRiskRecord, persist_native_decision
from quant_data.native_entry_control import NativeEntryControl
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_store import ReconciliationStore
from quant_data.runtime_order_metrics import OrderTotals, read_order_totals
from quant_data.sqlite_recovery import restore_sqlite


def _database(directory: Path, revision: str = "head") -> Path:
    database = directory / "order-metrics.sqlite"
    with closing(sqlite3.connect(database)) as db:
        db.execute("PRAGMA user_version=0")
    upgrade_sqlite(database, revision)
    return database


def _paper_dispatch(paper: AdmissionStore, request: str) -> str:
    identity = admitted(paper, request)
    generation = paper.snapshot("session", "owner").generation
    assert paper.claim_dispatch("session", "owner", generation, identity, 110)[0]
    return identity


def _paper_reject_by_risk(paper: AdmissionStore) -> None:
    disallowed = replace(decision(), allowed=False, code=RiskCode.LIMIT)
    rejected = paper.decide(
        "session", "owner", paper.snapshot("session", "owner").generation, intent("risk"), disallowed
    )
    replay = paper.decide("session", "owner", 0, intent("risk"), disallowed)
    assert replay.id == rejected.id and replay.state is CommandState.RISK_REJECTED


def _venue_fixture(
    sessions: sessionmaker[Session], environment: ReconciliationEnvironment, session_id: str
) -> tuple[str, str, ReconciliationStore, dict[str, object]]:
    owner_store = ReconciliationStore(sessions, environment=environment)
    account = owner_store.open_session(session_id, "venue-alias", "d" * 64, expected_uid="42")
    with sessions.begin() as db:
        owner = db.get(AccountSession, account.session_id)
        assert owner is not None
        order = replace(intent("venue"), environment=Environment(environment.value), account_ref=account.account_ref)
        details = NativeRiskRecord(True, RiskCode.APPROVED, "test-book", "b" * 64, "c" * 64, 100, 1000, Decimal(100))
        persist_native_decision(
            db, owner, replace(order, request_id="venue-risk"), replace(details, allowed=False, code=RiskCode.LIMIT)
        )
        rejected = persist_native_decision(db, owner, order, details)
        unconfirmed = persist_native_decision(db, owner, replace(order, request_id="no-report"), details)
        for row in (rejected, unconfirmed):
            _transition_in_session(
                db, row.id, "internal:native-dispatch", CommandState.DISPATCHING, Decimal(0), None, {CommandState.READY}
            )
    report = {
        "client_order_id": rejected.native_client_order_id,
        "venue_order_id": "fixture-venue-order",
        "symbol": "BTCUSDT",
        "side": "BUY",
        "quantity": "1",
        "filled_quantity": "0",
        "status": "REJECTED",
        "timestamp_ns": 120,
    }
    return rejected.id, unconfirmed.id, owner_store, report


def test_migration_backfills_committed_first_responses_and_preserves_legacy_backup(tmp_path: Path) -> None:
    database = _database(tmp_path, "0021_paper_equity")
    paper = opened(database)
    _paper_reject_by_risk(paper)
    accepted = _paper_dispatch(paper, "paper-fill")
    paper.observe("session", "owner", obs(accepted, "accepted", CommandState.ACCEPTED, "0", "0"))
    fill = obs(accepted, "fill", CommandState.FILLED, "1", "100", 121)
    paper.observe("session", "owner", fill)
    denied = _paper_dispatch(paper, "paper-reject")
    denial = obs(denied, "rejected", CommandState.REJECTED, "0", "0")
    paper.observe("session", "owner", denial)
    _paper_dispatch(paper, "pending")

    engine = create_engine(f"sqlite:///{database}")
    try:
        _, _, venue, report = _venue_fixture(sessionmaker(engine), ReconciliationEnvironment.TESTNET, "test-session")
        assert venue.record(replace(evidence(1), orders=[report])).complete
        assert venue.record(replace(evidence(2), orders=[report])).complete
    finally:
        engine.dispose()

    assert read_order_totals(database, "internal_paper", "session") is None
    updated = upgrade_sqlite(database, "0022_runtime_order_metrics")
    restored = restore_sqlite(updated.backup, tmp_path / "restored.sqlite", updated.backup_sha256)
    assert read_order_totals(restored, "internal_paper", "session") is None
    with closing(sqlite3.connect(database)) as db, closing(sqlite3.connect(restored)) as backup:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == ("0022_runtime_order_metrics",)
        for table in ("execution_commands", "command_events", "admission_decisions", "paper_native_events"):
            assert (
                db.execute(f"SELECT * FROM {table}").fetchall() == backup.execute(f"SELECT * FROM {table}").fetchall()
            )

    assert read_order_totals(database, "internal_paper", "session") == OrderTotals(1, 1, 1, 0, 0, 0)
    assert read_order_totals(database, "testnet", "test-session") == OrderTotals(0, 1, 1, 0, 0, 0)
    assert read_order_totals(database, "mainnet", "test-session") is None
    paper = store(database)
    paper.observe("session", "owner", fill)
    paper.observe("session", "owner", denial)
    _paper_reject_by_risk(paper)
    second = _paper_dispatch(paper, "new-reject")
    paper.observe("session", "owner", obs(second, "new-denial", CommandState.REJECTED, "0", "0"))
    paper.protect("session", "owner", "fixture_protection")
    final = OrderTotals(1, 2, 1, 1, 0, 0)
    assert read_order_totals(database, "internal_paper", "session") == final

    config = migration_config()
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    alembic_command.downgrade(config, "0021_paper_equity")
    assert read_order_totals(database, "internal_paper", "session") is None
    alembic_command.upgrade(config, "head")
    assert read_order_totals(database, "internal_paper", "session") == final


def test_venue_counts_only_verified_scope_and_transaction_commit(tmp_path: Path) -> None:
    database = _database(tmp_path)
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    try:
        test_id, unconfirmed, testnet, report = _venue_fixture(
            sessions, ReconciliationEnvironment.TESTNET, "test-session"
        )
        _, _, mainnet, mainnet_report = _venue_fixture(sessions, ReconciliationEnvironment.MAINNET, "mainnet-session")
        zero = OrderTotals(0, 0, 1, 0, 0, 0)
        assert read_order_totals(database, "testnet", "test-session") == zero and zero.rejection_rate is None
        rejected = native_event("private-rejection", state="REJECTED")
        assert not testnet.record(evidence(1, complete=False, reason="gap", native_events=(rejected,))).complete
        assert read_order_totals(database, "testnet", "test-session") == zero

        with sessions() as session:
            _transition_in_session(
                session, test_id, "internal:venue-report:uncommitted", CommandState.REJECTED, Decimal(0), None, None
            )
            session.rollback()
        assert read_order_totals(database, "testnet", "test-session") == zero
        assert testnet.record(replace(evidence(2), orders=[report])).complete
        assert testnet.record(replace(evidence(3), orders=[report])).complete
        assert read_order_totals(database, "testnet", "test-session") == OrderTotals(0, 1, 1, 0, 0, 0)
        control = NativeEntryControl(sessions, "test-session", "venue-alias")
        assert control.change("freeze", "operator-freeze", 130) == control.change("freeze", "operator-freeze", 131)
        assert read_order_totals(database, "testnet", "test-session") == OrderTotals(0, 1, 1, 0, 1, 0)
        with sessions.begin() as session:
            _transition_in_session(
                session,
                unconfirmed,
                "internal:local-stop",
                CommandState.CANCELLED,
                Decimal(0),
                None,
                {CommandState.DISPATCHING},
            )
        assert read_order_totals(database, "testnet", "test-session") == OrderTotals(0, 1, 1, 0, 1, 0)

        accepted = replace(
            evidence(1),
            orders=[{**mainnet_report, "status": "CANCELLED"}],
            session_id="mainnet-session",
            environment=ReconciliationEnvironment.MAINNET,
        )
        assert mainnet.record(accepted).complete
        assert read_order_totals(database, "mainnet", "mainnet-session") == OrderTotals(1, 0, 1, 0, 0, 1)
        assert read_order_totals(database, "testnet", "mainnet-session") is None
    finally:
        engine.dispose()


def test_demo_upgrade_rebuilds_a_legacy_orphan_projection(tmp_path: Path) -> None:
    database = _database(tmp_path, "0023_demo_account_scope")
    engine = create_engine(f"sqlite:///{database}")
    try:
        sessions = sessionmaker(engine)
        rejected, _, _, _ = _venue_fixture(sessions, ReconciliationEnvironment.DEMO, "demo-session")
        with sessions.begin() as db:
            _transition_in_session(
                db, rejected, "internal:venue-report:old", CommandState.REJECTED, Decimal(0), None, None
            )
    finally:
        engine.dispose()
    with closing(sqlite3.connect(database)) as db, db:
        db.execute(
            "INSERT INTO runtime_first_order_responses VALUES (?, 'demo', 'demo-session', 0)",
            (rejected,),
        )
    upgrade_sqlite(database)
    assert read_order_totals(database, "demo", "demo-session") == OrderTotals(0, 1, 1, 0, 0, 0)
