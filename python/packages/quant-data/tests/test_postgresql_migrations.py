"""Exercise the complete migration chain on an opt-in, isolated PostgreSQL schema."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from threading import Barrier

import pytest
from alembic.script import ScriptDirectory
from sqlalchemy import BigInteger, inspect, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from test_admission_store import decision, intent, obs
from test_market_store import record
from test_reconciliation_store import evidence
from test_runtime_order_metrics import _venue_fixture

from alembic import command
from quant_data.admission_store import AdmissionStore
from quant_data.commands import CommandState, Environment, InvalidTransition
from quant_data.ledger import _transition_in_session
from quant_data.mainnet_authorization_models import (
    MainnetAuthorizationEvent,
    MainnetEmergencyApproval,
    MainnetExitApproval,
)
from quant_data.market_store import MarketSnapshotRecord, MarketSnapshotStore
from quant_data.migrations import (
    _POSTGRES_MIGRATION_NAMESPACE,
    migration_config,
    revision_is_at_least,
    upgrade_postgres,
)
from quant_data.native_entry_control import NativeEntryControl
from quant_data.native_strategy_activation import STRATEGY_ACTIVATION_REVISION
from quant_data.native_strategy_selection import StoredStrategySelection
from quant_data.native_strategy_store import NativeStrategyStore, StrategyQueueUnavailable, read_postgres_strategy_phase
from quant_data.postgres_approval_fence import APPROVAL_CLAIMS
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_store import ReconciliationStore
from quant_data.research_ledger import ResearchLedger

(_HEAD,) = ScriptDirectory.from_config(migration_config()).get_heads()
_EPOCH_NS = 1_800_000_000_000_000_000


def _migrate(engine: Engine, revision: str = "head", *, downgrade: bool = False) -> None:
    with engine.connect() as db:
        config = migration_config()
        config.attributes["connection"] = db
        migrate = command.downgrade if downgrade else command.upgrade
        migrate(config, revision)


def test_postgres_upgrade_command_confirms_identity_and_preserves_account(
    postgres_engine: Engine, postgres_service: str
) -> None:
    with postgres_engine.connect() as db:
        database, schema = db.execute(text("SELECT current_database(), current_schema()")).one()

    def run(from_revision: str, revision: str, *, confirmed_schema: str = schema) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "quant_data.migrations",
                "--postgres-service",
                postgres_service,
                "--confirm-database",
                database,
                "--confirm-schema",
                confirmed_schema,
                "--from-revision",
                from_revision,
                "--revision",
                revision,
            ],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )

    prior = "0024_demo_order_metrics"
    rejected = run("base", prior, confirmed_schema="unconfirmed_schema")
    assert rejected.returncode == 1 and rejected.stdout == "" and "Verify the connection" in rejected.stderr
    with postgres_engine.begin() as db:
        assert not inspect(db).has_table("alembic_version", schema=schema)
        db.execute(text("SELECT pg_advisory_xact_lock(:namespace, 1)"), {"namespace": _POSTGRES_MIGRATION_NAMESPACE})
        with pytest.raises(RuntimeError, match="another PostgreSQL migration is running"):
            upgrade_postgres(f"{postgres_service}-alias", database=database, schema=schema, from_revision="base")

    initialized = run("base", prior)
    assert initialized.returncode == 0 and initialized.stdout.strip() == f"Verified PostgreSQL revision {prior}"
    store = ReconciliationStore(sessionmaker(postgres_engine), environment=ReconciliationEnvironment.TESTNET)
    original = store.open_session("restore-session", "testnet-fixture", "e" * 64, expected_uid="751986")
    assert run("base", _HEAD).returncode == 1
    upgraded = run(prior, "head")
    assert upgraded.returncode == 0 and upgraded.stdout.strip() == f"Verified PostgreSQL revision {_HEAD}"
    assert run(_HEAD, _HEAD).returncode == 0
    assert run(_HEAD, prior).returncode == 1
    assert store.account_session(original.session_id) == original
    with postgres_engine.connect() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == _HEAD


def test_market_service_profile_upserts_concurrent_observations(postgres_engine: Engine, postgres_service: str) -> None:
    _migrate(postgres_engine, "0004_admission_state")
    with pytest.raises(RuntimeError, match="must be migrated to 0005"):
        MarketSnapshotStore.postgres(postgres_service)
    _migrate(postgres_engine)

    store = MarketSnapshotStore.postgres(postgres_service)
    first = record()
    latest = replace(first, last_price=None, received_at="later", event_time_ms=first.event_time_ms + 1)
    barrier = Barrier(2, timeout=5)

    def upsert(observation: MarketSnapshotRecord) -> None:
        barrier.wait()
        store.upsert(observation)

    try:
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(upsert, (first, latest)))
        store.upsert(first)
        assert store.latest("testnet", first.symbol) == latest
        assert store.latest("demo", first.symbol) is None
        with postgres_engine.begin() as db:
            assert db.scalar(text("SELECT COUNT(*) FROM market_snapshot_projections")) == 1
            db.exec_driver_sql("ALTER TABLE market_snapshot_projections RENAME TO market_snapshot_unavailable")
        with pytest.raises(RuntimeError, match="^market database is unavailable$"):
            store.latest("testnet", first.symbol)
    finally:
        store.close()


def test_postgres_paper_transactions_share_one_reservation_and_dispatch_claim(postgres_engine: Engine) -> None:
    _migrate(postgres_engine)
    sessions = sessionmaker(postgres_engine.execution_options(isolation_level="REPEATABLE READ"))
    paper = AdmissionStore(sessions)
    paper.open_session(Environment.INTERNAL_PAPER, "paper-account", "session", "owner", "a" * 64, Decimal(10000))
    barrier = Barrier(4, timeout=5)

    def admit(_: int) -> str:
        barrier.wait()
        return paper.decide("session", "owner", 0, intent(), decision()).id

    with ThreadPoolExecutor(4) as pool:
        ids = list(pool.map(admit, range(4)))
    identity = ids[0]
    assert set(ids) == {identity}
    snapshot = paper.snapshot("session", "owner")
    assert snapshot.generation == 1 and len(snapshot.reservations) == 1
    assert paper.decisions(identity, "session", "owner") == (decision(),)

    def claim(_: int) -> bool:
        barrier.wait()
        try:
            return paper.claim_dispatch("session", "owner", 1, identity, 110)[0]
        except InvalidTransition as error:
            assert str(error) == "stale context generation"
            return False

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(claim, range(4))) == 1
    paper.observe("session", "owner", obs(identity, "venue-accepted", CommandState.ACCEPTED, "0", "0"))
    paper.observe("session", "owner", obs(identity, "venue-filled", CommandState.FILLED, "1", "100"))
    after = paper.snapshot("session", "owner")
    assert after.reservations == () and after.positions[0].quantity == 1
    with postgres_engine.connect() as db:
        assert db.scalar(text("SELECT COUNT(*) FROM execution_commands")) == 1
        assert db.scalar(text("SELECT not_rejected FROM runtime_order_totals WHERE session_id='session'")) == 1


def _totals(db: Connection) -> tuple[int, ...]:
    return tuple(
        db.execute(
            text("""
        SELECT not_rejected, rejected, risk_rejections FROM runtime_order_totals
        WHERE environment='demo' AND session_id='demo-session'
    """)
        ).one()
    )


def test_clean_upgrade_downgrade_and_reupgrade(postgres_engine: Engine) -> None:
    _migrate(postgres_engine)
    with postgres_engine.connect() as db:
        assert revision_is_at_least(db, _HEAD)
        assert revision_is_at_least(db, "0006_ai_paper_decision_binding")
        for table, name in (
            ("market_snapshot_projections", "event_time_ms"),
            ("paper_sessions", "last_admitted_at_ns"),
            ("admission_decisions", "evaluated_at_ns"),
            ("admission_decisions", "expires_at_ns"),
            ("paper_reservations", "last_event_ns"),
            ("paper_native_events", "occurred_at_ns"),
        ):
            assert isinstance(
                next(col["type"] for col in inspect(db).get_columns(table) if col["name"] == name), BigInteger
            )
    _migrate(postgres_engine, "base", downgrade=True)
    with postgres_engine.connect() as db:
        assert inspect(db).get_table_names() == ["alembic_version"]
        assert not revision_is_at_least(db, _HEAD)
        assert (
            db.scalar(
                text("""
            SELECT COUNT(*) FROM pg_proc AS p JOIN pg_namespace AS n ON n.oid=p.pronamespace
            WHERE n.nspname=current_schema()
        """)
            )
            == 0
        )
    _migrate(postgres_engine)
    with postgres_engine.connect() as db:
        assert revision_is_at_least(db, _HEAD)


def test_postgres_selection_projection_rebuilds_initial_and_reversal_plans(postgres_engine: Engine) -> None:
    _migrate(postgres_engine, STRATEGY_ACTIVATION_REVISION)
    sessions = sessionmaker(postgres_engine)
    reconciliation = ReconciliationStore(sessions, environment=ReconciliationEnvironment.TESTNET)
    account = reconciliation.open_session("selection-session", "fixture-scope", "e" * 64, expected_uid="751986")
    session_id, generation = account.session_id, account.generation
    store = NativeStrategyStore(sessions, session_id, reversals=True)
    symbol = "BTCUSDT"

    def plan(at_ms: int, strategy: str | None) -> str:
        return json.dumps(
            {
                "environment": "testnet",
                "session_id": session_id,
                "generation": generation,
                "as_of_ms": at_ms,
                "choices": [
                    {
                        "symbol": symbol,
                        "strategy_id": strategy,
                        "strategy_version": None if strategy is None else "0.1.0",
                    }
                ],
            }
        )

    def stage(request_id: str) -> None:
        store.enqueue(
            request_id,
            (symbol,),
            grant_id=request_id,
            grant_digest="a" * 64,
            generation=generation,
            entry_revision=0,
            expires_at_ns=_EPOCH_NS,
            max_attempts=1,
        )
        assert store.claim(generation) is not None

    def record(request_id: str, document: str) -> None:
        stage(request_id)
        store.record_plan(request_id, document)

    record("before-reversal", plan(100, "sma_cross"))
    store.stage_reversal("before-reversal", symbol, Decimal("-0.1"))
    store.finish("before-reversal", "awaiting_close", None)
    store.record_reverse_plan("before-reversal", plan(200, "ema_cross"))
    store.finish("before-reversal", "refused", "fixture_no_entry", expected="evaluating_reverse")
    record("same-version", plan(300, "ema_cross"))
    store.finish("same-version", "refused", "fixture_no_entry")
    record("abstention", plan(400, None))
    store.finish("abstention", "refused", "fixture_no_entry")

    _migrate(postgres_engine)
    store = NativeStrategyStore(sessions, session_id, reversals=True, selection_history=True)
    assert store.selections((symbol, "ETHUSDT")) == {symbol: StoredStrategySelection("ema_cross", "0.1.0", 200)}
    record("new-switch", plan(500, "sma_cross"))
    store.finish("new-switch", "refused", "fixture_no_entry")
    record("repeat-after-upgrade", plan(600, "sma_cross"))
    store.finish("repeat-after-upgrade", "refused", "fixture_no_entry")
    expected = {symbol: StoredStrategySelection("sma_cross", "0.1.0", 500)}
    assert store.selections((symbol,)) == expected
    _migrate(postgres_engine, STRATEGY_ACTIVATION_REVISION, downgrade=True)
    _migrate(postgres_engine)
    assert store.selections((symbol,)) == expected and len(store.recent_plans()) == 5
    stage("previous-owner")
    successor = reconciliation.begin_generation(session_id, generation)
    with pytest.raises(StrategyQueueUnavailable, match="strategy_selection_scope_changed"):
        store.record_plan("previous-owner", plan(700, "ema_cross"))
    generation = successor.generation
    stage("before-freeze")
    NativeEntryControl(sessions, session_id, account.account_ref).change("freeze", "fixture-freeze", _EPOCH_NS)
    with pytest.raises(StrategyQueueUnavailable, match="strategy_selection_scope_changed"):
        store.record_plan("before-freeze", plan(800, "ema_cross"))
    assert store.selections((symbol,)) == expected and len(store.recent_plans()) == 5


def test_postgres_testnet_uid_migration_keeps_legacy_rows_on_conflict(
    postgres_engine: Engine, postgres_service: str
) -> None:
    prior = "0024_demo_order_metrics"
    _migrate(postgres_engine, prior)
    ledger = ReconciliationStore(sessionmaker(postgres_engine))
    ledger.open_session("legacy-first", "legacy-one", "a" * 64, expected_uid="42")
    ledger.open_session("legacy-second", "legacy-two", "b" * 64, expected_uid="42")
    with postgres_engine.connect() as db:
        database, schema = db.execute(text("SELECT current_database(), current_schema()")).one()
    with pytest.raises(IntegrityError, match="uq_postgres_testnet_account_uid"):
        upgrade_postgres(postgres_service, database=database, schema=schema, from_revision=prior)
    with postgres_engine.connect() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == prior
        assert db.scalars(text("SELECT id FROM account_sessions ORDER BY id")).all() == [
            "legacy-first",
            "legacy-second",
        ]


def test_postgres_testnet_queries_read_fills_strategy_history_and_committed_phase(postgres_engine: Engine) -> None:
    _migrate(postgres_engine)
    sessions = sessionmaker(postgres_engine)
    ledger = ReconciliationStore(sessions)
    ledger.open_session("test-session", "account-alias", "a" * 64, expected_uid="42")
    fill = {"timestamp_ns": _EPOCH_NS - 10, "trade_id": "trade-1", "venue_order_id": "order-1"}
    captured = ledger.record(replace(evidence(1, observed_at_ns=_EPOCH_NS), executions=[fill]))
    latest = ledger.record(replace(evidence(2, observed_at_ns=_EPOCH_NS + 10), executions=[fill]))
    assert ledger.recent_fills(captured) == ledger.recent_fills(latest) == (fill,)
    store = NativeStrategyStore(sessions, "test-session")
    assert read_postgres_strategy_phase(postgres_engine, "test-session", 0) == "idle"
    for name, document in (
        ("with-newer-timestamp", '{"as_of_ms":1900000000000}'),
        ("with-older-timestamp", '{"as_of_ms":1800000000000}'),
    ):
        assert (
            store.enqueue(
                name,
                ("BTCUSDT",),
                grant_id="grant",
                grant_digest="d" * 64,
                generation=0,
                entry_revision=0,
                expires_at_ns=_EPOCH_NS + 100,
                max_attempts=2,
            ).outcome
            == "queued"
        )
        assert read_postgres_strategy_phase(postgres_engine, "test-session", 0) == "queued"
        assert store.claim(0) is not None
        store.record_plan(name, document)
        store.finish(name, "completed", "fixture")
    assert [item.request.request_id for item in store.recent_plans()] == [
        "with-newer-timestamp",
        "with-older-timestamp",
    ]
    assert read_postgres_strategy_phase(postgres_engine, "test-session", 1) is None
    research = ResearchLedger(sessions)
    evaluation = research.record_evaluation('{"research":true}', _EPOCH_NS // 1_000_000)
    assert research.record_evaluation('{"research":true}', _EPOCH_NS // 1_000_000 + 1) == evaluation
    assert research.evaluation(evaluation) == '{"research":true}'


def test_demo_history_backfills_and_later_responses_count_once(postgres_engine: Engine) -> None:
    _migrate(postgres_engine, "0023_demo_account_scope")
    sessions = sessionmaker(postgres_engine)
    rejected, accepted, _, _ = _venue_fixture(sessions, ReconciliationEnvironment.DEMO, "demo-session")
    with sessions.begin() as db:
        _transition_in_session(db, rejected, "internal:venue-report:old", CommandState.REJECTED, Decimal(0), None, None)
    _migrate(postgres_engine)
    with postgres_engine.connect() as db:
        assert _totals(db) == (0, 1, 1)

    with sessions() as db:
        _transition_in_session(
            db, accepted, "internal:venue-report:accepted", CommandState.ACCEPTED, Decimal(0), None, None
        )
        db.rollback()
    with postgres_engine.connect() as db:
        assert _totals(db) == (0, 1, 1)
    with sessions.begin() as db:
        _transition_in_session(
            db, accepted, "internal:venue-report:accepted", CommandState.ACCEPTED, Decimal(0), None, None
        )
        _transition_in_session(
            db, accepted, "internal:venue-report:filled", CommandState.FILLED, Decimal(1), None, None
        )
    with postgres_engine.connect() as db:
        assert _totals(db) == (1, 1, 1)


def test_retained_receipt_guards_and_transactional_downgrade(postgres_engine: Engine) -> None:
    _migrate(postgres_engine)
    with postgres_engine.begin() as db:
        db.exec_driver_sql("""
            INSERT INTO ai_paper_cycle_receipts
                (environment, account_ref, request_id, payload_digest, decision_id, fixture_digest)
            VALUES ('internal_paper', 'fixture', 'cycle', 'payload', 'decision', 'fixture')
        """)
        for statement in (
            "UPDATE ai_paper_cycle_receipts SET account_ref='rewritten'",
            "DELETE FROM ai_paper_cycle_receipts",
            "TRUNCATE ai_paper_cycle_receipts CASCADE",
        ):
            with pytest.raises(IntegrityError, match="cycle receipt headers are immutable"), db.begin_nested():
                db.exec_driver_sql(statement)
    with pytest.raises(RuntimeError, match="cycle receipt headers contain user data"):
        _migrate(postgres_engine, "base", downgrade=True)
    with postgres_engine.connect() as db:
        assert revision_is_at_least(db, _HEAD)
        assert db.scalar(text("SELECT account_ref FROM ai_paper_cycle_receipts")) == "fixture"
        assert inspect(db).has_table("runtime_order_totals")


def _record_authorization(db: Session, kind: str, request: str, approval: str | None = None) -> int:
    event = MainnetAuthorizationEvent(
        session_id="mainnet-fixture",
        generation=1,
        reconciliation_revision=1,
        kind=kind,
        request_digest=request,
        approval_digest=approval,
        occurred_at_ns=_EPOCH_NS,
    )
    db.add(event)
    db.flush()
    return event.sequence


def test_approval_fence_rejects_reuse_across_stale_snapshots(postgres_engine: Engine) -> None:
    _migrate(postgres_engine, "0018_mainnet_dispatch")
    sessions = sessionmaker(postgres_engine)
    with sessions.begin() as db:
        db.execute(
            text("""
            INSERT INTO account_sessions
                (id, environment, account_ref, expected_uid, category, generation, status, protected,
                 reconciliation_revision, config_fingerprint)
            VALUES ('mainnet-fixture', 'mainnet', 'fixture', '42', 'linear', 1, 'protected', 1, 1, 'config')
        """)
        )
        revoke = _record_authorization(db, "revoke", "fixture-revocation")
        _record_authorization(db, "grant", "historical-grant", "a" * 64)
    _migrate(postgres_engine)
    with sessions.begin() as db:
        db.execute(
            text("""
            INSERT INTO reconciliation_snapshots
                (session_id, generation, revision, evidence_digest, wallet_json, positions_json, orders_json,
                 executions_json, complete, observed_at_ns)
            VALUES ('mainnet-fixture', 1, 1, 'facts', '{}', '[]', '[]', '[]', 1, :now)
        """),
            {"now": _EPOCH_NS},
        )
        draft = db.scalar(
            text("""
            INSERT INTO mainnet_exit_drafts
                (session_id, request_id, generation, revision, control_sequence, native_cursor,
                 position_digest, policy_digest, command_json, prepared_at_ns)
            VALUES ('mainnet-fixture', 'exit', 1, 1, 1, 1, 'position', 'policy', '{}', :now) RETURNING id
        """),
            {"now": _EPOCH_NS},
        )
        assert draft is not None
        assert db.scalar(text(f"SELECT approval_digest FROM {APPROVAL_CLAIMS}")) == "a" * 64
    expiry = _EPOCH_NS + 100
    with postgres_engine.connect().execution_options(isolation_level="REPEATABLE READ") as stale:
        assert stale.scalar(text("SELECT COUNT(*) FROM mainnet_authorization_events")) == 2
        with sessions.begin() as db:
            _record_authorization(db, "grant", "later-grant", "b" * 64)
        with Session(stale) as db, pytest.raises(IntegrityError, match=f"{APPROVAL_CLAIMS}_pkey"):
            db.add(MainnetEmergencyApproval(revocation_sequence=revoke, approval_digest="b" * 64, expires_at_ns=expiry))
            db.flush()
    with postgres_engine.connect().execution_options(isolation_level="REPEATABLE READ") as stale:
        assert stale.scalar(text("SELECT COUNT(*) FROM mainnet_emergency_approvals")) == 0
        with sessions.begin() as db:
            db.add(MainnetEmergencyApproval(revocation_sequence=revoke, approval_digest="c" * 64, expires_at_ns=expiry))
        with Session(stale) as db, pytest.raises(IntegrityError, match=f"{APPROVAL_CLAIMS}_revocation_sequence_key"):
            db.add(
                MainnetExitApproval(
                    revocation_sequence=revoke, draft_id=draft, approval_digest="d" * 64, expires_at_ns=expiry
                )
            )
            db.flush()
    with postgres_engine.connect() as db:
        assert db.scalar(text("SELECT COUNT(*) FROM mainnet_exit_approvals")) == 0
        assert db.scalar(text(f"SELECT COUNT(*) FROM {APPROVAL_CLAIMS}")) == 3
