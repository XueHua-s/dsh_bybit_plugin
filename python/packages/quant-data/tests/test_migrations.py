"""Exercise the published Alembic revision against an isolated temporary database."""

import hashlib
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from alembic import command
from quant_data.migrations import upgrade_sqlite
from quant_data.models import ExecutionCommand
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_store import ReconciliationStore

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_upgrade_preserves_strategy_trade_and_audit_rows_and_backups(tmp_path: Path) -> None:
    database = tmp_path / "migration-test.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")

    command.upgrade(config, "0001_initial")
    engine = create_engine(f"sqlite:///{database}")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO strategy_versions "
                "(id, strategy_id, version, validation_status, metadata_json, created_at) "
                "VALUES (1, 'mean-reversion', 'v1', 'validated', :metadata, '2026-01-01 00:00:00')"
            ),
            {"metadata": '{"window":20}'},
        )
        connection.execute(
            text(
                "INSERT INTO trade_events "
                "(id, event_type, environment, symbol, payload_json, created_at) "
                "VALUES (1, 'trade_filled', 'testnet', 'BTCUSDT', :payload, '2026-01-01 00:00:00')"
            ),
            {"payload": '{"qty":0.01}'},
        )
        connection.execute(
            text(
                "INSERT INTO trade_events "
                "(id, event_type, environment, symbol, payload_json, created_at) "
                "VALUES (2, 'risk_decision', 'testnet', 'BTCUSDT', :payload, '2026-01-01 00:00:00')"
            ),
            {"payload": '{"allowed":true}'},
        )
    engine.dispose()

    result = upgrade_sqlite(database)
    assert result.database == database.resolve()
    assert result.backup.is_file()
    assert hashlib.sha256(result.backup.read_bytes()).hexdigest() == result.backup_sha256
    backup_engine = create_engine(f"sqlite:///{result.backup}")
    with backup_engine.connect() as connection:
        assert connection.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
        assert connection.execute(text("SELECT count(*) FROM trade_events")).scalar_one() == 2
    backup_engine.dispose()

    # Recover under a new filename through the operator command, then rehearse
    # upgrading that copy without touching the original production path.
    recovered = tmp_path / "restore #1?.sqlite"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "quant_data.sqlite_recovery",
            str(result.backup),
            str(recovered),
            "--sha256",
            result.backup_sha256,
        ],
        check=True,
        capture_output=True,
        timeout=10,
    )
    assert recovered.read_bytes() == result.backup.read_bytes()
    with closing(sqlite3.connect(recovered)) as restored:
        assert restored.execute("SELECT version_num FROM alembic_version").fetchone() == ("0001_initial",)
        assert restored.execute("SELECT strategy_id, version, metadata_json FROM strategy_versions").fetchall() == [
            ("mean-reversion", "v1", '{"window":20}')
        ]
        assert restored.execute("SELECT id, event_type, payload_json FROM trade_events ORDER BY id").fetchall() == [
            (1, "trade_filled", '{"qty":0.01}'),
            (2, "risk_decision", '{"allowed":true}'),
        ]
    upgrade_sqlite(recovered)
    with closing(sqlite3.connect(recovered)) as restored:
        assert restored.execute("SELECT strategy_config_json FROM strategy_versions").fetchone() == ('{"window":20}',)
        assert restored.execute("SELECT id, event_type, payload_json FROM trade_events ORDER BY id").fetchall() == [
            (1, "trade_filled", '{"qty":0.01}'),
            (2, "risk_decision", '{"allowed":true}'),
        ]

    upgraded = create_engine(f"sqlite:///{database}")
    with upgraded.connect() as connection:
        assert (
            connection.execute(text("SELECT strategy_config_json FROM strategy_versions WHERE id=1")).scalar_one()
            == '{"window":20}'
        )
        assert (
            connection.execute(text("SELECT count(*) FROM trade_events WHERE event_type='trade_filled'")).scalar_one()
            == 1
        )
        assert (
            connection.execute(text("SELECT count(*) FROM trade_events WHERE event_type='risk_decision'")).scalar_one()
            == 1
        )
    inspector = inspect(upgraded)
    assert set(inspector.get_table_names()) == {
        "alembic_version",
        "strategy_versions",
        "trade_events",
        "execution_commands",
        "command_events",
        "paper_sessions",
        "paper_equity",
        "runtime_first_order_responses",
        "runtime_order_totals",
        "admission_decisions",
        "paper_reservations",
        "paper_positions",
        "paper_native_events",
        "paper_protection_events",
        "market_snapshot_projections",
        "ai_paper_decision_bindings",
        "ai_paper_cycle_receipts",
        "ai_paper_cycle_events",
        "account_sessions",
        "reconciliation_snapshots",
        "mainnet_reconciliation_facts",
        "mainnet_authorization_events",
        "mainnet_dispatch_bindings",
        "mainnet_emergency_approvals",
        "mainnet_exit_drafts",
        "mainnet_exit_approvals",
        "mainnet_exit_dispatches",
        "mainnet_strategy_abandonments",
        "native_execution_events",
        "native_admission_decisions",
        "native_strategy_requests",
        "native_strategy_reversals",
        "native_strategy_activations",
        "native_strategy_selections",
        "strategy_evaluations",
        "testnet_strategy_approvals",
        "research_paper_events",
        "research_model_versions",
        "research_model_evidence",
        "research_model_review_runs",
        "research_artifacts",
        "strategy_backtest_results",
        "market_instrument_versions",
        "execution_reservations",
        "emergency_states",
        "emergency_events",
        "native_protection_events",
    }
    assert {"event_type", "environment", "payload_json"} <= {
        column["name"] for column in inspector.get_columns("trade_events")
    }
    upgraded.dispose()
    downgrade_config = Config(str(PROJECT_ROOT / "alembic.ini"))
    downgrade_config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    with pytest.raises(RuntimeError, match="refusing downgrade: .* contains user data"):
        command.downgrade(downgrade_config, "base")
    with pytest.raises(ValueError, match="refusing non-forward Alembic target"):
        upgrade_sqlite(database, "0001_initial")
    preserved = create_engine(f"sqlite:///{database}")
    with preserved.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM trade_events")).scalar_one() == 2
        assert connection.execute(text("SELECT count(*) FROM strategy_versions")).scalar_one() == 1
        assert (
            connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0002_strategy_config"
        )
        assert "strategy_config_json" in {
            column["name"] for column in inspect(connection).get_columns("strategy_versions")
        }
    preserved.dispose()


def test_mainnet_strategy_audit_downgrade_preserves_existing_rows(tmp_path: Path) -> None:
    database = tmp_path / "mainnet-audit-downgrade.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database}")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO account_sessions "
                "(id, environment, account_ref, expected_uid, category, generation, status, protected, "
                "reconciliation_revision, config_fingerprint, created_at, updated_at) "
                "VALUES ('session', 'mainnet', 'account', 'uid', 'linear', 1, 'ready', 1, 0, :digest, "
                "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {"digest": "a" * 64},
        )
        connection.execute(
            text(
                "INSERT INTO native_strategy_requests "
                "(session_id, request_id, native_request_id, grant_id, grant_digest, generation, entry_revision, "
                "expires_at_ns, symbols_json, outcome, strategy_id, strategy_version, evidence_digest, "
                "target_exposure, cycle_id) VALUES "
                "('session', 'request', 'native-request', 'grant', :digest, 1, 0, 9999999999, '[\\\"BTCUSDT\\\"]', "
                "'handed_off', 'strategy', '1.0.0', :digest, '0', 'cycle')"
            ),
            {"digest": "a" * 64},
        )
    engine.dispose()

    with pytest.raises(RuntimeError, match="audit history contains user data"):
        command.downgrade(config, "0031_native_protection_history")

    with create_engine(f"sqlite:///{database}").connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
            "0032_mainnet_strategy_audit"
        )
        row = connection.execute(
            text(
                "SELECT strategy_id, strategy_version, evidence_digest, target_exposure, cycle_id "
                "FROM native_strategy_requests WHERE request_id='request'"
            )
        ).one()
    assert row == ("strategy", "1.0.0", "a" * 64, "0", "cycle")


def test_failed_migration_leaves_original_database_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database = tmp_path / "failed-migration.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "0001_initial")
    before = database.read_bytes()

    real_upgrade = command.upgrade

    def fail_after_upgrade(config: Config, revision: str) -> None:
        real_upgrade(config, revision)
        raise RuntimeError("simulated post-migration failure")

    monkeypatch.setattr("quant_data.migrations.command.upgrade", fail_after_upgrade)
    with pytest.raises(RuntimeError, match="simulated post-migration failure"):
        upgrade_sqlite(database)

    assert database.read_bytes() == before
    backups = list(tmp_path.glob("failed-migration.sqlite.pre-migration-*.sqlite"))
    assert len(backups) == 1
    backup_engine = create_engine(f"sqlite:///{backups[0]}")
    with backup_engine.connect() as connection:
        assert connection.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0001_initial"
    backup_engine.dispose()


@pytest.mark.parametrize("sidecar", ("-journal", "-wal", "-shm"))
def test_migration_refuses_sqlite_sidecars(tmp_path: Path, sidecar: str) -> None:
    database = tmp_path / "sidecar.sqlite"
    database.touch()
    Path(f"{database}{sidecar}").touch()

    with pytest.raises(RuntimeError, match="journal/WAL/SHM sidecars"):
        upgrade_sqlite(database)


def test_migration_refuses_active_sqlite_writer(tmp_path: Path) -> None:
    database = tmp_path / "locked.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "0001_initial")
    writer = sqlite3.connect(database)
    try:
        writer.execute("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="active SQLite client prevents migration"):
            upgrade_sqlite(database)
    finally:
        writer.rollback()
        writer.close()


def test_migration_refuses_wal_mode_without_mutating_it(tmp_path: Path) -> None:
    database = tmp_path / "wal.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE state (id INTEGER PRIMARY KEY)")
        assert connection.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"

    with pytest.raises(RuntimeError, match="requires SQLite DELETE journal mode"):
        upgrade_sqlite(database)

    with sqlite3.connect(database) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_migration_detects_source_change_before_replace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database = tmp_path / "raced.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "0001_initial")
    real_upgrade = command.upgrade

    def change_source_after_candidate_upgrade(config: Config, revision: str) -> None:
        real_upgrade(config, revision)
        with database.open("ab") as source:
            source.write(b"outside-lock-change")

    monkeypatch.setattr("quant_data.migrations.command.upgrade", change_source_after_candidate_upgrade)
    with pytest.raises(RuntimeError, match="database changed during migration"):
        upgrade_sqlite(database)
    assert database.read_bytes().endswith(b"outside-lock-change")
    assert len(list(tmp_path.glob("raced.sqlite.pre-migration-*.sqlite"))) == 1


def test_migration_preserves_special_characters_in_database_path(tmp_path: Path) -> None:
    ordinary = tmp_path / "initial.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", URL.create("sqlite", database=str(ordinary)).render_as_string())
    command.upgrade(config, "0001_initial")
    database = tmp_path / "db?name#with space.sqlite"
    ordinary.rename(database)

    result = upgrade_sqlite(database)

    assert result.database == database.resolve()
    engine = create_engine(URL.create("sqlite", database=str(database)))
    with engine.connect() as connection:
        assert (
            connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            == "0035_mainnet_proposal_timing"
        )
    engine.dispose()


def test_mainnet_proposal_timing_migration_preserves_receipts_and_guards_downgrade(tmp_path: Path) -> None:
    database = tmp_path / "mainnet-proposal-time.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "0034_mainnet_proposal_abandoned")
    engine = create_engine(f"sqlite:///{database}")
    reconciliation = ReconciliationStore(sessionmaker(engine), environment=ReconciliationEnvironment.MAINNET)
    account = reconciliation.open_session("proposal-time", "account", "a" * 64, expected_uid="fixture-uid")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO native_strategy_requests "
                "(session_id, request_id, native_request_id, grant_id, grant_digest, generation, entry_revision, "
                "expires_at_ns, symbols_json, outcome, strategy_id, strategy_version, evidence_digest, "
                "target_exposure, cycle_id, proposal_revision) "
                "VALUES (:session, 'proposal', 'native-proposal', 'grant', :digest, :generation, 0, 9000000000, "
                "'[\"BTCUSDT\"]', 'queued', 'sma_cross', '1.0.0', :digest, '0.1', 'cycle', 1)"
            ),
            {"session": account.session_id, "digest": "a" * 64, "generation": account.generation},
        )
    engine.dispose()

    upgraded = upgrade_sqlite(database)
    assert upgraded.backup.is_file()
    engine = create_engine(f"sqlite:///{database}")
    with engine.connect() as connection:
        receipt = connection.execute(
            text(
                "SELECT native_request_id, outcome, strategy_id, strategy_version, target_exposure, "
                "proposal_revision, received_at_ns FROM native_strategy_requests WHERE request_id='proposal'"
            )
        ).one()
        assert receipt == ("native-proposal", "queued", "sma_cross", "1.0.0", "0.1", 1, None)
        assert connection.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
    engine.dispose()

    command.downgrade(config, "0034_mainnet_proposal_abandoned")
    command.upgrade(config, "0035_mainnet_proposal_timing")

    engine = create_engine(f"sqlite:///{database}")
    with pytest.raises(IntegrityError, match="admission time is immutable"), engine.begin() as connection:
        connection.execute(text("UPDATE native_strategy_requests SET received_at_ns=1 WHERE request_id='proposal'"))
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO native_strategy_requests "
                "(session_id, request_id, native_request_id, grant_id, grant_digest, generation, entry_revision, "
                "expires_at_ns, symbols_json, outcome, strategy_id, strategy_version, evidence_digest, "
                "target_exposure, cycle_id, proposal_revision, received_at_ns) "
                "VALUES (:session, 'new-proposal', 'native-proposal-new', 'grant', :digest, :generation, 0, "
                "9000000000, '[\"BTCUSDT\"]', 'refused', 'sma_cross', '1.0.0', :digest, '0.1', 'new-cycle', 1, 2)"
            ),
            {"session": account.session_id, "digest": "a" * 64, "generation": account.generation},
        )
    engine.dispose()
    with pytest.raises(RuntimeError, match="proposal timestamps exist"):
        command.downgrade(config, "0034_mainnet_proposal_abandoned")


def test_current_head_metadata_matches_published_migrations(tmp_path: Path) -> None:
    """A real Alembic comparison must discover every model and no schema drift."""
    database = tmp_path / "metadata-consistency-test.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "head")
    command.check(config)
    engine = create_engine(f"sqlite:///{database}")
    try:
        inspector = inspect(engine)
        assert {
            "name": "ix_trade_events_created_at",
            "column_names": ["created_at"],
            "unique": 0,
            "dialect_options": {},
        } in inspector.get_indexes("trade_events")
        assert {"name": None, "column_names": ["strategy_id", "version"]} in inspector.get_unique_constraints(
            "strategy_versions"
        )
        assert {
            "name": "ix_ai_paper_binding_decision_id",
            "column_names": ["decision_id"],
            "unique": 0,
            "dialect_options": {},
        } in inspector.get_indexes("ai_paper_decision_bindings")
    finally:
        engine.dispose()


def test_new_binding_table_keeps_legacy_execution_command_orm_query_valid(tmp_path: Path) -> None:
    database = tmp_path / "legacy-orm-after-binding.sqlite"
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "0005_market_snapshot_projection")
    command.upgrade(config, "head")
    command.downgrade(config, "0005_market_snapshot_projection")

    engine = create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection:
            assert connection.execute(select(ExecutionCommand)).all() == []
            assert "ai_paper_decision_bindings" not in inspect(connection).get_table_names()
    finally:
        engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection:
            assert connection.execute(select(ExecutionCommand)).all() == []
            assert "ai_paper_decision_bindings" in inspect(connection).get_table_names()
    finally:
        engine.dispose()
