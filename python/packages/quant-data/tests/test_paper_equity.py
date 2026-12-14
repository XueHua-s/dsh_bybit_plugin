"""Exercise UTC rollover, ownership, and migration on disposable SQLite accounts."""

import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from quant_data.admission_store import AdmissionStore
from quant_data.commands import Environment, InvalidTransition
from quant_data.migrations import upgrade_sqlite
from quant_data.paper_equity import UTC_DAY_MS
from quant_data.sqlite_recovery import restore_sqlite


def test_paper_equity_references_roll_utc_and_survive_protected_restart(tmp_path: Path) -> None:
    database = tmp_path / "test.sqlite"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(database)
    engine = create_engine(URL.create("sqlite", database=str(database)))
    store = AdmissionStore(sessionmaker(engine))
    midnight = UTC_DAY_MS * 20_000
    old = store.open_session(
        Environment.INTERNAL_PAPER,
        "paper",
        "paper",
        "owner",
        "a" * 64,
        Decimal(100),
        equity_opened_at_ms=midnight - 2,
    )
    assert store.observe_equity(old, Decimal(120), midnight - 1) is not None
    first = store.observe_equity(old, Decimal(112), midnight)
    assert first is not None
    assert (first.daily_reference, first.peak_equity, first.daily_loss, first.drawdown) == (120, 120, 8, 8)
    assert store.observe_equity(old, Decimal(999), midnight - 1) is None
    assert store.observe_equity(old, Decimal(112), midnight + 1) == first
    high = store.observe_equity(old, Decimal(125), midnight + 2)
    assert high is not None
    assert (high.daily_reference, high.peak_equity, high.daily_loss, high.drawdown) == (120, 125, 0, 0)
    next_day = store.observe_equity(old, Decimal(115), midnight + UTC_DAY_MS)
    assert next_day is not None
    assert (next_day.daily_reference, next_day.peak_equity, next_day.daily_loss, next_day.drawdown) == (
        125,
        125,
        10,
        10,
    )
    engine.dispose()

    after_restart = create_engine(URL.create("sqlite", database=str(database)))
    store = AdmissionStore(sessionmaker(after_restart))
    current = store.open_session(
        Environment.INTERNAL_PAPER,
        "paper",
        "paper",
        "new-owner",
        "a" * 64,
        Decimal(100),
        equity_opened_at_ms=midnight + UTC_DAY_MS + 1,
    )
    assert current.protected
    reference, events = store.risk_evidence(current)
    assert reference == next_day
    assert events[0].code == "restart_requires_reconciliation"
    assert store.observe_equity(current, Decimal(900), midnight + UTC_DAY_MS + 2) is None
    with pytest.raises(InvalidTransition, match="owner lost"):
        store.risk_evidence(old)
    after_restart.dispose()


def test_upgrade_preserves_legacy_history_without_inventing_an_equity_reference(tmp_path: Path) -> None:
    database = tmp_path / "legacy.sqlite"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA user_version=0")
    previous = "0020_mainnet_position_exit"
    upgrade_sqlite(database, previous)
    engine = create_engine(URL.create("sqlite", database=str(database)))
    store = AdmissionStore(sessionmaker(engine))
    store.open_session(Environment.INTERNAL_PAPER, "old", "old", "old-owner", "a" * 64, Decimal(135))
    store.protect("old", "old-owner", "prior_protection")
    engine.dispose()

    upgraded = upgrade_sqlite(database, "0021_paper_equity")
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0021_paper_equity",)
        assert connection.execute("SELECT COUNT(*) FROM paper_equity").fetchone() == (0,)
        columns = connection.execute("PRAGMA index_info('ix_paper_rejection_history')").fetchall()
        assert [column[2] for column in columns] == ["session_id", "allowed", "context_generation"]
    restored = restore_sqlite(upgraded.backup, tmp_path / "restored.sqlite", upgraded.backup_sha256)
    with closing(sqlite3.connect(restored)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (previous,)
        assert connection.execute("SELECT balance FROM paper_sessions").fetchone() == ("135",)
        assert connection.execute("SELECT reason FROM paper_protection_events").fetchone() == ("prior_protection",)

    engine = create_engine(URL.create("sqlite", database=str(database)))
    store = AdmissionStore(sessionmaker(engine))
    current = store.open_session(
        Environment.INTERNAL_PAPER,
        "old",
        "old",
        "new-owner",
        "a" * 64,
        Decimal(100),
        equity_opened_at_ms=UTC_DAY_MS,
    )
    reference, events = store.risk_evidence(current)
    assert current.protected and current.balance == 135
    assert reference is None
    assert [item.code for item in events] == ["restart_requires_reconciliation", "prior_protection"]
    assert events[-1].occurred_at_ns is None
    engine.dispose()
