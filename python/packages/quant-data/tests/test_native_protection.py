"""Native protection observations: shared SQLite and opt-in PostgreSQL invariants."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker
from test_reconciliation_store import evidence

from alembic import command
from quant_data.commands import LedgerConflict
from quant_data.migrations import migration_config
from quant_data.models import EmergencyEvent
from quant_data.models import EmergencyState as EmergencyStateRow
from quant_data.native_entry_control import read_entry_control
from quant_data.native_protection import NativeProtectionEvent
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_store import ReconciliationStore

SESSION = "test-session"


@pytest.fixture(params=["sqlite", "postgres"])
def protection_storage(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[tuple[ReconciliationStore, Engine]]:
    engine = (
        request.getfixturevalue("postgres_engine")
        if request.param == "postgres"
        else create_engine(f"sqlite:///{tmp_path / 'protection.sqlite'}")
    )
    with engine.connect() as db:
        config = migration_config()
        config.attributes["connection"] = db
        command.upgrade(config, "head")
    store = ReconciliationStore(sessionmaker(engine), clock_ns=lambda: 100)
    store.open_session(SESSION, "account-alias", "a" * 64, expected_uid="uid-42")
    store.record(evidence(1))
    store.activate(SESSION, 0, 1, 2)
    yield store, engine
    if request.param == "sqlite":
        engine.dispose()


def test_two_causes_survive_restart_without_operator_authority(
    protection_storage: tuple[ReconciliationStore, Engine],
) -> None:
    store, engine = protection_storage
    store.protect(SESSION, "native_order_preparation_failed", expected_generation=0)
    store.protect(SESSION, "testnet_reconciliation_read_failed", expected_generation=0)
    restarted = ReconciliationStore(sessionmaker(engine))
    first, second = restarted.protection_history(SESSION)
    assert (first.reason, second.reason) == ("native_order_preparation_failed", "testnet_reconciliation_read_failed")
    assert first.source == second.source == "runtime"
    assert first.previous.state == "running" and not first.previous.protected and first.previous.reason is None
    assert first.previous.updated_at_ns == 2
    assert first.previous.emergency_generation == 0 and first.previous.emergency_reason is None
    assert second.previous.reason == first.reason and second.previous.updated_at_ns == first.occurred_at_ns
    assert second.previous.emergency_reason == first.reason
    assert second.occurred_at_ns > first.occurred_at_ns == first.observed_at_ns == second.observed_at_ns
    with sessionmaker(engine)() as db:
        current = db.get(EmergencyStateRow, SESSION)
        assert current and current.reason == second.reason and current.updated_at_ns == second.occurred_at_ns
        assert db.scalar(select(func.count()).select_from(EmergencyEvent)) == 0
        assert read_entry_control(db, SESSION).revision == 0
    events, _ = restarted.risk_activity(SESSION, None)
    assert [(item.kind, item.code) for item in events] == [("emergency", second.reason), ("emergency", first.reason)]
    restarted.open_session("other-session", "other-account", "b" * 64, expected_uid="other-uid")
    assert restarted.protection_history("other-session") == ()
    wrong = ReconciliationStore(sessionmaker(engine), environment=ReconciliationEnvironment.MAINNET)
    with pytest.raises(KeyError):
        wrong.protection_history(SESSION)


def test_repeated_observations_and_explicit_retry_identity(
    protection_storage: tuple[ReconciliationStore, Engine],
) -> None:
    store, _ = protection_storage
    store.protect(SESSION, "same_reason")
    store.protect(SESSION, "same_reason")
    store.protect(SESSION, "first_occurrence", event_id="stable-observation")
    store.protect(SESSION, "later_cause")
    before = store.account_session(SESSION)
    store.protect(SESSION, "first_occurrence", event_id="stable-observation")
    history = store.protection_history(SESSION)
    assert len(history) == 4 and len({row.event_id for row in history}) == 4
    assert store.account_session(SESSION) == before and before.protection_reason == "later_cause"
    assert history[1].previous.reason == "same_reason"
    with pytest.raises(LedgerConflict, match="different context"):
        store.protect(SESSION, "changed_cause", event_id="stable-observation")
    assert store.protection_history(SESSION) == history


def test_generation_fences_stale_protection_and_keeps_original_context(
    protection_storage: tuple[ReconciliationStore, Engine],
) -> None:
    store, _ = protection_storage
    store.protect(SESSION, "old_cause", expected_generation=0)
    store.begin_generation(SESSION, 0)
    before = store.account_session(SESSION)
    store.protect(SESSION, "stale_owner", expected_generation=0)
    assert store.account_session(SESSION) == before
    first, restart = store.protection_history(SESSION)
    assert restart.source == "generation" and restart.generation == 1
    assert restart.previous.generation == 0 and restart.previous.reason == first.reason
    with pytest.raises(LedgerConflict, match="stale reconciliation generation"):
        store.record(evidence(2, complete=False, reason="stale_evidence"))
    assert len(store.protection_history(SESSION)) == 2


def test_incomplete_reconciliation_is_audited_once_with_revision(
    protection_storage: tuple[ReconciliationStore, Engine],
) -> None:
    store, _ = protection_storage
    failed = evidence(2, complete=False, reason="private_stream_failed", observed_at_ns=1)
    stored = store.record(failed)
    assert stored == store.record(failed)
    (event,) = store.protection_history(SESSION)
    assert event.source == "reconciliation" and event.reconciliation_revision == 2
    assert event.previous.revision == 1 and event.previous.state == "running"
    assert event.observed_at_ns == 1 and event.occurred_at_ns == 3
    assert store.account_session(SESSION).protection_reason == event.reason


def test_event_insert_failure_rolls_back_state(protection_storage: tuple[ReconciliationStore, Engine]) -> None:
    store, engine = protection_storage
    before = store.account_session(SESSION)
    with engine.begin() as db:
        if engine.dialect.name == "sqlite":
            db.exec_driver_sql(
                "CREATE TRIGGER refuse_protection BEFORE INSERT ON native_protection_events "
                "BEGIN SELECT RAISE(ABORT, 'fixture refusal'); END"
            )
        else:
            db.exec_driver_sql(
                "CREATE FUNCTION refuse_protection() RETURNS trigger LANGUAGE plpgsql AS $$ "
                "BEGIN RAISE EXCEPTION 'fixture refusal'; END $$"
            )
            db.exec_driver_sql(
                "CREATE TRIGGER refuse_protection BEFORE INSERT ON native_protection_events "
                "FOR EACH ROW EXECUTE FUNCTION refuse_protection()"
            )
    with pytest.raises(DBAPIError):
        store.protect(SESSION, "must_rollback")
    assert store.account_session(SESSION) == before and store.protection_history(SESSION) == ()
    with sessionmaker(engine)() as db:
        row = db.get(EmergencyStateRow, SESSION)
        assert row and row.state == "running" and row.updated_at_ns == 2


def test_concurrent_causes_are_serialized_with_matching_previous_state(
    protection_storage: tuple[ReconciliationStore, Engine],
) -> None:
    store, _ = protection_storage
    barrier = Barrier(2, timeout=5)

    def protect(reason: str) -> None:
        barrier.wait()
        store.protect(SESSION, reason, expected_generation=0)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(protect, ("concurrent_one", "concurrent_two")))
    first, second = store.protection_history(SESSION)
    assert {first.reason, second.reason} == {"concurrent_one", "concurrent_two"}
    assert second.previous.reason == first.reason
    assert second.previous.updated_at_ns == first.occurred_at_ns
    assert store.account_session(SESSION).protection_reason == second.reason


def test_generation_race_never_applies_old_cause_to_new_generation(
    protection_storage: tuple[ReconciliationStore, Engine],
) -> None:
    store, _ = protection_storage
    barrier = Barrier(2, timeout=5)

    def protect() -> None:
        barrier.wait()
        store.protect(SESSION, "old_generation", expected_generation=0)

    def restart() -> None:
        barrier.wait()
        store.begin_generation(SESSION, 0)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(protect), pool.submit(restart)]
        for future in futures:
            future.result(timeout=10)
    history = store.protection_history(SESSION)
    assert history[-1].source == "generation" and history[-1].generation == 1
    assert all(row.generation == 0 for row in history[:-1])
    assert store.account_session(SESSION).protection_reason == "generation_requires_reconciliation"


def test_bounded_risk_projection_retains_full_history(protection_storage: tuple[ReconciliationStore, Engine]) -> None:
    store, _ = protection_storage
    for index in range(23):
        store.protect(SESSION, f"cause_{index}")
    store.protect(SESSION, "x" * 128)
    first = store.protection_history(SESSION, limit=10)
    rest = store.protection_history(SESSION, after=first[-1].sequence)
    assert len(first) == 10 and len(rest) == 14 and rest[-1].reason == "x" * 128
    events, _ = store.risk_activity(SESSION, None)
    assert len(events) == 20 and events[0].code == "native_protection"
    for after, limit in [(-1, 10), (True, 10), (0, 0), (0, 1001)]:
        with pytest.raises(ValueError):
            store.protection_history(SESSION, after=after, limit=limit)


def test_history_update_delete_and_replace_are_rejected(protection_storage: tuple[ReconciliationStore, Engine]) -> None:
    store, engine = protection_storage
    store.protect(SESSION, "retained")
    for sql in ["UPDATE native_protection_events SET reason='changed'", "DELETE FROM native_protection_events"]:
        with pytest.raises(DBAPIError), engine.begin() as db:
            db.exec_driver_sql(sql)
    if engine.dialect.name == "sqlite":
        with pytest.raises(DBAPIError), engine.begin() as db:
            db.exec_driver_sql("INSERT OR REPLACE INTO native_protection_events SELECT * FROM native_protection_events")
    else:
        with pytest.raises(DBAPIError), engine.begin() as db:
            db.exec_driver_sql("TRUNCATE native_protection_events CASCADE")
    with sessionmaker(engine)() as db:
        assert db.scalar(select(func.count()).select_from(NativeProtectionEvent)) == 1
    assert store.protection_history(SESSION)[0].reason == "retained"


def test_command_correlation_cannot_reference_an_unscoped_command(
    protection_storage: tuple[ReconciliationStore, Engine],
) -> None:
    store, _ = protection_storage
    before = store.account_session(SESSION)
    with pytest.raises(LedgerConflict, match="outside account session"):
        store.protect(SESSION, "unscoped_failure", command_id="00000000-0000-0000-0000-000000000001")
    assert store.account_session(SESSION) == before and store.protection_history(SESSION) == ()


def test_concurrent_same_occurrence_is_idempotent(protection_storage: tuple[ReconciliationStore, Engine]) -> None:
    store, _ = protection_storage
    barrier = Barrier(2, timeout=5)

    def retry(_: int) -> None:
        barrier.wait()
        store.protect(SESSION, "one_observation", event_id="same-occurrence")

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(retry, (1, 2)))
    (event,) = store.protection_history(SESSION)
    assert event.reason == "one_observation" and not event.previous.protected


@pytest.mark.parametrize("environment", [ReconciliationEnvironment.DEMO, ReconciliationEnvironment.MAINNET])
def test_first_protection_creates_state_and_retains_initial_context(
    protection_storage: tuple[ReconciliationStore, Engine],
    environment: ReconciliationEnvironment,
) -> None:
    _, engine = protection_storage
    store = ReconciliationStore(sessionmaker(engine), environment=environment, clock_ns=lambda: 10)
    opened = store.open_session("other-environment", "other-account", "b" * 64, expected_uid="other-uid")
    assert opened.protected
    store.protect(opened.session_id, "first_native_failure", expected_generation=0)
    (event,) = store.protection_history(opened.session_id)
    assert event.previous.reason == "initial_reconciliation_required" and event.previous.protected
    assert event.previous.emergency_state is None and event.previous.updated_at_ns is None
    with sessionmaker(engine)() as db:
        current = db.get(EmergencyStateRow, opened.session_id)
        assert current and current.reason == event.reason and current.updated_at_ns == event.occurred_at_ns
