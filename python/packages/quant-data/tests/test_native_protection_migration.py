"""0030 migration rehearsals use disposable databases, never a user database."""

from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from test_reconciliation_store import evidence

from alembic import command
from quant_data.migrations import migration_config, upgrade_sqlite
from quant_data.native_entry_control import NativeEntryControl
from quant_data.reconciliation_store import ReconciliationStore
from quant_data.sqlite_recovery import restore_sqlite

PRIOR = "0030_strategy_selection"
HEAD = "0031_native_protection_history"


def test_0030_upgrade_preserves_original_state_and_verified_backup(tmp_path: Path) -> None:
    path = tmp_path / "legacy.sqlite"
    config = migration_config()
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path}")
    command.upgrade(config, PRIOR)
    engine = create_engine(f"sqlite:///{path}")
    store = ReconciliationStore(sessionmaker(engine))
    store.open_session("test-session", "account-alias", "a" * 64, expected_uid="uid-42")
    store.record(evidence(1))
    store.activate("test-session", 0, 1, 2)
    control = NativeEntryControl(sessionmaker(engine), "test-session", "account-alias")
    control.change("freeze", "legacy-freeze", 3)
    # Reproduce the exact old mutable-only state, whose lost prior reasons are unknowable.
    with engine.begin() as db:
        db.exec_driver_sql(
            "UPDATE account_sessions SET protected=1, status='protected', protection_reason='legacy_current'"
        )
        db.exec_driver_sql("UPDATE emergency_states SET state='protected', reason='legacy_current', updated_at_ns=2")
    original = store.account_session("test-session")
    old_control = control.state()
    with engine.connect() as db:
        old_events = db.execute(text("SELECT * FROM emergency_events")).all()
    engine.dispose()
    receipt = upgrade_sqlite(path, HEAD)
    recovered = restore_sqlite(receipt.backup, tmp_path / "recovered.sqlite", receipt.backup_sha256)
    assert recovered.read_bytes() == receipt.backup.read_bytes()
    restored = create_engine(f"sqlite:///{recovered}")
    with restored.connect() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == PRIOR
    restored.dispose()
    engine = create_engine(f"sqlite:///{path}")
    store = ReconciliationStore(sessionmaker(engine), clock_ns=lambda: 10)
    try:
        assert receipt.revision == HEAD and store.account_session("test-session") == original
        assert store.protection_history("test-session") == ()
        assert NativeEntryControl(sessionmaker(engine), "test-session", "account-alias").state() == old_control
        with engine.connect() as db:
            assert db.execute(text("SELECT * FROM emergency_events")).all() == old_events
        store.protect("test-session", "new_observed_failure")
        (event,) = store.protection_history("test-session")
        assert event.previous.reason == "legacy_current" and event.previous.updated_at_ns == 2
        assert event.previous.emergency_reason == "legacy_current" and event.previous.emergency_generation == 0
        assert event.previous.protected and event.previous.state == "protected"
        with pytest.raises(RuntimeError, match="restore a verified backup"):
            command.downgrade(config, PRIOR)
        assert store.protection_history("test-session") == (event,)
    finally:
        engine.dispose()


def test_empty_0031_downgrade_and_upgrade_is_reversible(tmp_path: Path) -> None:
    path = tmp_path / "empty.sqlite"
    config = migration_config()
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path}")
    command.upgrade(config, HEAD)
    command.downgrade(config, PRIOR)
    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == PRIOR
    engine.dispose()
    command.upgrade(config, HEAD)


def test_postgres_0030_upgrade_preserves_state_without_inventing_events(postgres_engine: Engine) -> None:
    def migrate(revision: str, *, downgrade: bool = False) -> None:
        with postgres_engine.connect() as db:
            config = migration_config()
            config.attributes["connection"] = db
            (command.downgrade if downgrade else command.upgrade)(config, revision)

    migrate(PRIOR)
    store = ReconciliationStore(sessionmaker(postgres_engine))
    store.open_session("test-session", "account-alias", "a" * 64, expected_uid="uid-42")
    store.record(evidence(1))
    store.activate("test-session", 0, 1, 2)
    control = NativeEntryControl(sessionmaker(postgres_engine), "test-session", "account-alias")
    control.change("freeze", "legacy-freeze", 3)
    before = store.account_session("test-session")
    entry = control.state()
    with postgres_engine.connect() as db:
        events = db.execute(text("SELECT * FROM emergency_events")).all()
    migrate(HEAD)
    assert store.account_session("test-session") == before and control.state() == entry
    assert store.protection_history("test-session") == ()
    with postgres_engine.connect() as db:
        assert db.execute(text("SELECT * FROM emergency_events")).all() == events
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == HEAD
    migrate(PRIOR, downgrade=True)
    migrate(HEAD)
    store.protect("test-session", "new_observation")
    (event,) = store.protection_history("test-session")
    with pytest.raises(RuntimeError, match="restore a verified backup"):
        migrate(PRIOR, downgrade=True)
    assert store.protection_history("test-session") == (event,)
