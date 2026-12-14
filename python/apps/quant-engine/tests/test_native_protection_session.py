"""Normal account-session protection API, without exchange IO or credentials."""

from pathlib import Path

import pytest
from quant_data.commands import LedgerConflict
from quant_data.postgres_owner import OwnerUnavailable, PostgresOwner
from quant_data.reconciliation_store import ReconciliationEvidence
from quant_engine.bybit_profiles import TrustedBybitProfile
from quant_engine.bybit_session import BybitSession
from quant_engine.native_risk_observation import NativeRiskObservation, native_risk_view
from sqlalchemy import event, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker


def account(engine: Engine, owner: PostgresOwner | None = None) -> BybitSession:
    result = BybitSession(
        sessionmaker(engine),
        session_id="protection-session",
        account_ref="protection-account",
        profile=TrustedBybitProfile("protection-fixture", "81234567"),
        config_fingerprint="a" * 64,
        ownership=owner,
    )
    result.open()
    return result


def test_session_protection_history_is_available_to_installed_read_contract(
    venue_storage: tuple[Path | str, Engine],
) -> None:
    _, engine = venue_storage
    session = account(engine)
    session.record_reconciliation(
        ReconciliationEvidence(session.session_id, 1, {"equity": "1000"}, [], [], [], True, 1)
    )
    session.activate(1, 2)
    session.protect("native_order_preparation_failed")
    session.protect("testnet_reconciliation_read_failed")
    first, second = session.protection_history()
    assert not first.previous.protected and second.previous.reason == first.reason
    restarted = account(engine)
    assert restarted.protection_history() == (first, second)
    view = native_risk_view(restarted, restarted.snapshot(), None, protected=True, policy=None)
    assert [item.code for item in view.events] == [second.reason, first.reason]
    assert all(item.kind == "emergency" for item in view.events)
    assert NativeRiskObservation.model_validate_json(view.model_dump_json()) == view
    session.protect("x" * 128)
    view = native_risk_view(session, session.snapshot(), None, protected=True, policy=None)
    assert view.events[0].code == "native_protection" and view.protection_reason is None
    assert session.protection_history()[-1].reason == "x" * 128


def test_stale_session_cannot_write_after_refreshing_new_generation(venue_storage: tuple[Path | str, Engine]) -> None:
    _, engine = venue_storage
    old = account(engine)
    current = account(engine)
    current.begin_generation()
    assert old.snapshot().generation == 1
    before = current.snapshot()
    old.protect("stale_session_failure")
    assert current.snapshot() == before and len(current.protection_history()) == 1
    with pytest.raises(LedgerConflict, match="stale account generation"):
        old.begin_generation()
    with pytest.raises(LedgerConflict, match="generation mismatch"):
        old.record_reconciliation(ReconciliationEvidence(old.session_id, 1, {}, [], [], [], True, 1, generation=1))


def test_postgres_session_protection_rejects_lost_ownership(venue_storage: tuple[Path | str, Engine]) -> None:
    _, engine = venue_storage
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL physical ownership is not used by SQLite")
    owner = PostgresOwner.acquire(engine, (0x42595154, 1731))
    session = account(engine, owner)
    session.protect("owned_observation")
    history = session.protection_history()
    owner.close()
    replacement = PostgresOwner.acquire(engine, (0x42595154, 1731))
    try:
        with pytest.raises(OwnerUnavailable, match="ownership_lost"):
            session.protect("lost_owner_must_not_commit")
        assert session.protection_history() == history
    finally:
        replacement.close()


def test_postgres_backend_loss_before_audit_insert_rolls_back_whole_protection(
    venue_storage: tuple[Path | str, Engine],
) -> None:
    _, engine = venue_storage
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL physical ownership is not used by SQLite")
    owner = PostgresOwner.acquire(engine, (0x42595154, 1732))
    session = account(engine, owner)
    # A running state makes a partial protection write observable.
    session.record_reconciliation(
        ReconciliationEvidence(session.session_id, 1, {"equity": "1000"}, [], [], [], True, 1)
    )
    session.activate(1, 2)
    before = session.snapshot()
    backend: list[int] = []

    def lose_backend(
        connection: Connection,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        if statement.startswith("INSERT INTO native_protection_events"):
            pid = connection.scalar(text("SELECT pg_backend_pid()"))
            assert type(pid) is int
            backend.append(pid)
            with engine.begin() as db:
                assert db.scalar(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid}) is True

    event.listen(engine, "before_cursor_execute", lose_backend)
    try:
        with pytest.raises(DBAPIError):
            session.protect("backend_lost_before_commit")
    finally:
        event.remove(engine, "before_cursor_execute", lose_backend)
        owner.close()
    assert len(backend) == 1
    assert session.snapshot() == before and session.protection_history() == ()
    replacement = PostgresOwner.acquire(engine, (0x42595154, 1732))
    try:
        account(engine, replacement).protect("replacement_observation")
        assert len(session.protection_history()) == 1
    finally:
        replacement.close()
