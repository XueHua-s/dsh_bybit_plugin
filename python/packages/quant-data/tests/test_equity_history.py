"""Transfer-adjusted loss history over disposable, migrated SQLite state."""

import hashlib
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from quant_data.equity_history import EquityAnchor, EquityCheckpoint, EquityFlow, EquitySample
from quant_data.migrations import upgrade_sqlite
from quant_data.reconciliation_store import ReconciliationEvidence, ReconciliationRecord, ReconciliationStore
from quant_data.sqlite_recovery import restore_sqlite

_UTC_BOUNDARY = 20_000 * 86_400_000


def _evidence(
    revision: int, sample: EquitySample, *, flow: EquityFlow | None = None, generation: int = 0
) -> ReconciliationEvidence:
    wallet: dict[str, object] = {
        "observed_at_ns": sample.observed_at_ms * 1_000_000,
        "performance_sample": sample.fields(),
    }
    if flow is not None:
        wallet["performance_flow"] = flow.fields()
    return ReconciliationEvidence(
        "equity", revision, wallet, [], [], [], True, sample.observed_at_ms * 1_000_000, generation
    )


def _checkpoint(row: ReconciliationRecord) -> EquityCheckpoint:
    assert isinstance(row.wallet, dict)
    return EquityCheckpoint.parse(row.wallet["performance_checkpoint"])


def _flow(
    previous: EquitySample, sample: EquitySample, transfers: int, trading: int, *, reverified: bool = False
) -> EquityFlow:
    return EquityFlow(
        previous.observed_at_ms,
        sample.observed_at_ms,
        Decimal(transfers),
        Decimal(trading),
        "b" * 64,
        reverified_digest="b" * 64 if reverified else None,
    )


@pytest.fixture
def book(tmp_path: Path) -> Iterator[tuple[Path, ReconciliationStore]]:
    database = tmp_path / "equity.sqlite"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(database)
    pool = create_engine(f"sqlite:///{database}")
    store = ReconciliationStore(sessionmaker(pool))
    store.open_session("equity", "account", "c" * 64, expected_uid="1234")
    try:
        yield database, store
    finally:
        pool.dispose()


def test_transfers_and_fees_affect_distinct_balances_across_restore(
    book: tuple[Path, ReconciliationStore], tmp_path: Path
) -> None:
    database, store = book
    start = EquitySample(_UTC_BOUNDARY - 6000, Decimal(100), Decimal(100))
    assert _checkpoint(store.record(_evidence(1, start))).index == 100

    deposit = EquitySample(_UTC_BOUNDARY - 3000, Decimal(178), Decimal(173))
    deposit_receipt = _evidence(2, deposit, flow=_flow(start, deposit, 80, -2))
    assert _checkpoint(store.record(deposit_receipt)) == EquityCheckpoint(
        Decimal(93), Decimal(100), Decimal(100), Decimal(100)
    )
    assert store.record(deposit_receipt) == store.latest("equity")

    withdrawal = EquitySample(_UTC_BOUNDARY + 1000, Decimal(158), Decimal(150))
    withdrawal_flow = _flow(deposit, withdrawal, -20, 0, reverified=True)
    mark = _checkpoint(store.record(_evidence(3, withdrawal, flow=withdrawal_flow)))
    assert mark == EquityCheckpoint(Decimal(90), Decimal(100), Decimal(93), Decimal(173))

    backup = tmp_path / "snapshot.sqlite"
    with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(backup)) as target:
        source.backup(target)
    restored = restore_sqlite(backup, tmp_path / "restored.sqlite", hashlib.sha256(backup.read_bytes()).hexdigest())
    pool = create_engine(f"sqlite:///{restored}")
    try:
        recovered = ReconciliationStore(sessionmaker(pool))
        recovered.begin_generation("equity", 0)
        assert recovered.equity_anchor("equity") == EquityAnchor(withdrawal, withdrawal_flow)
        gain = EquitySample(_UTC_BOUNDARY + 3000, Decimal(158), Decimal(161))
        after = _checkpoint(
            recovered.record(_evidence(4, gain, flow=_flow(withdrawal, gain, 0, 0, reverified=True), generation=1))
        )
        assert after == EquityCheckpoint(Decimal(101), Decimal(101), Decimal(93), Decimal(173))
    finally:
        pool.dispose()


def test_missing_or_mismatched_history_does_not_reset_risk_anchor(book: tuple[Path, ReconciliationStore]) -> None:
    _, store = book
    start = EquitySample(_UTC_BOUNDARY - 10_000, Decimal(100), Decimal(100))
    store.record(_evidence(1, start))
    missing = EquitySample(_UTC_BOUNDARY + 65_000, Decimal(110), Decimal(90))
    first = store.record(_evidence(2, missing))
    assert first.complete and isinstance(first.wallet, dict) and "performance_checkpoint" not in first.wallet
    assert store.equity_anchor("equity") == EquityAnchor(start)

    now = EquitySample(_UTC_BOUNDARY + 70_000, Decimal(110), Decimal(89))
    misbound = store.record(_evidence(3, now, flow=_flow(missing, now, 0, 0)))
    assert isinstance(misbound.wallet, dict) and "performance_checkpoint" not in misbound.wallet
    assert store.equity_anchor("equity") == EquityAnchor(start)

    wrong_balance = store.record(_evidence(4, now, flow=_flow(start, now, 9, 0)))
    assert isinstance(wrong_balance.wallet, dict) and "performance_checkpoint" not in wrong_balance.wallet
    assert store.equity_anchor("equity") == EquityAnchor(start)

    recovered = store.record(_evidence(5, now, flow=_flow(start, now, 10, 0)))
    assert _checkpoint(recovered) == EquityCheckpoint(Decimal(79), Decimal(100), Decimal(100), Decimal(100))
    later = EquitySample(_UTC_BOUNDARY + 71_000, Decimal(110), Decimal(89))
    missing_overlap = store.record(_evidence(6, later, flow=_flow(now, later, 0, 0)))
    assert isinstance(missing_overlap.wallet, dict) and "performance_checkpoint" not in missing_overlap.wallet


def test_caller_cannot_insert_a_derived_checkpoint() -> None:
    with pytest.raises(ValueError, match="must be derived"):
        ReconciliationEvidence("equity", 1, {"performance_checkpoint": {}}, [], [], [], True, 1)
