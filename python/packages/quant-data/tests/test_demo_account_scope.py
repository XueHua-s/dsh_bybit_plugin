"""Exercise the new Demo ledger scope through the backed-up migration path."""

from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from test_runtime_order_metrics import _database

from quant_data.commands import InvalidTransition, LedgerConflict
from quant_data.migrations import upgrade_sqlite
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_store import ReconciliationStore
from quant_data.sqlite_recovery import restore_sqlite


def test_demo_upgrade_preserves_older_accounts_and_fences_binding(tmp_path: Path) -> None:
    database = _database(tmp_path, "0022_runtime_order_metrics")
    engine = create_engine(f"sqlite:///{database}")
    for environment in (ReconciliationEnvironment.TESTNET, ReconciliationEnvironment.MAINNET):
        store = ReconciliationStore(sessionmaker(engine), environment=environment)
        store.open_session(environment.value, "same-alias", "a" * 64, expected_uid="987654")
    engine.dispose()
    result = upgrade_sqlite(database)
    restored = restore_sqlite(result.backup, tmp_path / "restored.sqlite", result.backup_sha256)

    engine = create_engine(f"sqlite:///{database}")
    backup = create_engine(f"sqlite:///{restored}")
    try:
        with engine.connect() as active, backup.connect() as previous:
            account_query = text("SELECT * FROM account_sessions ORDER BY id")
            assert active.execute(account_query).all() == previous.execute(account_query).all()
            assert previous.scalar(text("SELECT version_num FROM alembic_version")) == "0022_runtime_order_metrics"
        demo = ReconciliationStore(sessionmaker(engine), environment=ReconciliationEnvironment.DEMO)
        with pytest.raises(LedgerConflict):
            demo.open_session("testnet", "same-alias", "a" * 64, expected_uid="987654")
        account = demo.open_session("demo-session", "same-alias", "a" * 64, expected_uid="987654")
        assert account.protected and account.environment == "demo"
        with pytest.raises(LedgerConflict):
            demo.open_session("second-demo", "different-alias", "a" * 64, expected_uid="987654")
        with pytest.raises(InvalidTransition, match="Demo activation is unavailable"):
            demo.activate(account.session_id, account.generation, 1, 0)
    finally:
        engine.dispose()
        backup.dispose()
