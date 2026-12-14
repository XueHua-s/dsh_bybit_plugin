"""A real SQLite race for native orders evaluated against the same risk book."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from threading import Barrier

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from quant_data.commands import Environment, InvalidTransition, OrderCommand, OrderType, RiskCode, Side
from quant_data.ledger import CommandLedger
from quant_data.migrations import upgrade_sqlite
from quant_data.reconciliation_store import ReconciliationEvidence, ReconciliationStore


def test_concurrent_native_writers_share_one_account_risk_book(tmp_path: Path) -> None:
    database = tmp_path / "concurrent-risk.sqlite"
    with closing(sqlite3.connect(database)) as database_file:
        database_file.execute("PRAGMA user_version=0")
    upgrade_sqlite(database)
    url = f"sqlite:///{database}"
    engine = create_engine(url)
    sessions = sessionmaker(engine)
    store = ReconciliationStore(sessions)
    store.open_session("session", "account", "b" * 64, expected_uid="9001")
    store.record(ReconciliationEvidence("session", 1, {"equity": "150"}, [], [], [], True, 1_000_000_000))
    store.activate("session", 0, 1, 1_000_000_001)
    barrier = Barrier(2)

    def reserve(attempt: int) -> tuple[str, str]:
        connection_pool = create_engine(url)
        try:
            ledger = CommandLedger(sessionmaker(connection_pool))
            now = 1_000_000_010
            book = ledger.native_risk_book("session", "account", 0, 1, now)
            assert book.reservations == () and book.last_approved_at_ns == 0
            proposal = OrderCommand(
                Environment.TESTNET,
                "account",
                f"request-{attempt}",
                "BTCUSDT",
                Side.BUY,
                OrderType.LIMIT,
                Decimal(1),
                Decimal(100),
            )
            barrier.wait(timeout=8)
            try:
                result = ledger.admit_native(
                    proposal,
                    "session",
                    0,
                    1,
                    True,
                    RiskCode.APPROVED,
                    risk_book_version=book.version,
                    policy_fingerprint="c" * 64,
                    context_fingerprint="d" * 64,
                    evaluated_at_ns=now,
                    expires_at_ns=3_000_000_000,
                    reservation_price=Decimal(100),
                )
            except InvalidTransition as error:
                assert str(error) == "native risk book changed before reservation"
                return book.version, "stale"
            return book.version, result.id
        finally:
            connection_pool.dispose()

    try:
        with ThreadPoolExecutor(2) as pool:
            (version_a, outcome_a), (version_b, outcome_b) = pool.map(reserve, (1, 2))
        assert version_a == version_b
        assert (outcome_a == "stale") != (outcome_b == "stale")
        book = CommandLedger(sessions).native_risk_book("session", "account", 0, 1, 1_000_000_020)
        assert book.version != version_a and len(book.reservations) == 1
        assert book.reservations[0].command_id in (outcome_a, outcome_b)
        assert book.reservations[0].notional == Decimal(100)
        assert book.last_approved_at_ns == 1_000_000_010
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM execution_commands")).scalar_one() == 1
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM execution_reservations"))
        with pytest.raises(InvalidTransition, match="active native command is missing its reservation"):
            CommandLedger(sessions).native_risk_book("session", "account", 0, 1, 1_000_000_020)
    finally:
        engine.dispose()
