"""Exercise Mainnet approval durability and isolation with temporary SQLite only."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from threading import Barrier

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from quant_data.commands import InvalidTransition, LedgerConflict
from quant_data.mainnet_authorization import MainnetAuthorization
from quant_data.mainnet_authorization_contracts import NANOSECONDS, MainnetActivationLimits
from quant_data.mainnet_emergency import MainnetEmergencyStore
from quant_data.migrations import upgrade_sqlite
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_events import NativeEventEvidence
from quant_data.reconciliation_store import ReconciliationEvidence, ReconciliationStore

_ROOT = Path(__file__).resolve().parents[1]
_SESSION = "mock-mainnet"
_ACCOUNT = "isolated-account"
_TIME = 1_790_000_000 * NANOSECONDS
_CONFIG = "a" * 64
_LIMITS = MainnetActivationLimits(("BTCUSDT",), "b" * 64, Decimal(2), Decimal(5), Decimal(15), 600)


@dataclass
class Clock:
    now: int = _TIME

    def read(self) -> int:
        return self.now

    def advance(self, seconds: int) -> None:
        self.now += seconds * NANOSECONDS


@dataclass(frozen=True)
class Account:
    engine: Engine
    config: Config
    sessions: sessionmaker[Session]
    clock: Clock
    reconciliations: ReconciliationStore
    authorization: MainnetAuthorization

    def record(self, **options: object) -> None:
        current = self.reconciliations.account_session(_SESSION)
        report = _evidence(current.generation, current.reconciliation_revision + 1, self.clock.read())
        self.reconciliations.record(replace(report, **options))


def _evidence(
    generation: int, revision: int, now: int, *, cash: str = "20", margin: str = "18"
) -> ReconciliationEvidence:
    return ReconciliationEvidence(
        session_id=_SESSION,
        revision=revision,
        wallet=_wallet(now, cash=cash, margin=margin),
        positions=[],
        orders=[],
        executions=[],
        complete=True,
        observed_at_ns=now,
        generation=generation,
        environment=ReconciliationEnvironment.MAINNET,
    )


def _wallet(now: int, *, cash: str = "20", margin: str = "18", equity: str = "20") -> dict[str, object]:
    return {
        "account_type": "UNIFIED",
        "risk_equity_usdt": equity,
        "risk_available_margin_usdt": margin,
        "performance_sample": {"cash_usdt": cash, "equity_usdt": equity, "observed_at_ms": now // 1_000_000},
    }


def _config(database: Path) -> Config:
    config = Config(str(_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    return config


@pytest.fixture
def account(tmp_path: Path):
    database = tmp_path / "mainnet-authority.sqlite"
    config = _config(database)
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    clock = Clock()
    reconciliations = ReconciliationStore(sessions, environment=ReconciliationEnvironment.MAINNET)
    reconciliations.open_session(_SESSION, _ACCOUNT, _CONFIG, expected_uid="fixture-uid")
    reconciliations.begin_generation(_SESSION, 0)
    authorization = MainnetAuthorization(sessions, _SESSION, _ACCOUNT, _LIMITS, clock_ns=clock.read)
    try:
        result = Account(engine, config, sessions, clock, reconciliations, authorization)
        result.record()
        yield result
    finally:
        engine.dispose()


def test_prepare_is_not_permission_and_confirm_survives_unchanged_heartbeat(account: Account) -> None:
    authority = account.authorization
    assert authority.current() is None
    with pytest.raises(InvalidTransition, match="not prepared"):
        authority.confirm("enable", "c" * 64, approved_once_ref="unmatched")
    preview = authority.prepare("enable", 45)
    assert authority.prepare("enable", 45) == preview
    assert authority.current() is None
    assert authority.revoke("prior-unapproved-request") > 0
    with pytest.raises(InvalidTransition, match="scope changed"):
        authority.confirm("enable", preview.digest, approved_once_ref="confirmed-too-late")

    preview = authority.prepare("retry-with-consent", 45)
    with pytest.raises(LedgerConflict, match="different limits"):
        authority.prepare("retry-with-consent", 46)
    with pytest.raises(LedgerConflict, match="digest mismatch"):
        authority.confirm("retry-with-consent", "c" * 64, approved_once_ref="one-time-ref")
    account.clock.advance(3)
    account.record(wallet=_wallet(account.clock.read(), equity="21"))
    receipt = authority.confirm("retry-with-consent", preview.digest, approved_once_ref="one-time-ref")
    assert receipt.preview.reconciliation_revision == 1
    assert receipt.confirmed_revision == 2
    assert receipt.expires_at_ns == account.clock.read() + 45 * NANOSECONDS
    assert authority.current() == receipt
    assert authority.confirm("retry-with-consent", preview.digest, approved_once_ref="one-time-ref") == receipt
    with pytest.raises(LedgerConflict, match="already consumed"):
        authority.confirm("retry-with-consent", preview.digest, approved_once_ref="other-ref")
    # Only a separately composed native executor can change account protection.
    assert account.reconciliations.account_session(_SESSION).protected
    with account.engine.connect() as connection:
        journal = str(connection.execute(text("SELECT * FROM mainnet_authorization_events")).fetchall())
        assert "retry-with-consent" not in journal and "one-time-ref" not in journal


@pytest.mark.parametrize("change", ["cash", "position", "working-order", "private-event", "incomplete", "protect"])
def test_changed_or_interrupted_evidence_cannot_be_restored_by_next_heartbeat(account: Account, change: str) -> None:
    authority = account.authorization
    preview = authority.prepare("before-change", 60)
    account.clock.advance(1)
    if change == "cash":
        account.record(wallet=_wallet(account.clock.read(), cash="21"))
    elif change == "position":
        account.record(positions=[{"symbol": "BTCUSDT", "side": "BUY", "quantity": "1", "average_entry_price": "20"}])
    elif change == "working-order":
        account.record(orders=[{"event_id": "amended", "symbol": "BTCUSDT", "status": "NEW"}])
    elif change == "private-event":
        account.record(native_events=(NativeEventEvidence("private-update", "order", "NEW", account.clock.read(), {}),))
    elif change == "incomplete":
        account.record(complete=False, protected_reason="private_stream_unhealthy")
    else:
        account.reconciliations.protect(_SESSION, "private_reconciliation_failed")
        with pytest.raises(InvalidTransition, match="post-protection"):
            authority.prepare("too-early", 60)
    account.clock.advance(1)
    account.record()
    with pytest.raises(InvalidTransition, match="changed"):
        authority.confirm("before-change", preview.digest, approved_once_ref="stale-consent")
    fresh = authority.prepare("after-change", 60)
    assert authority.confirm("after-change", fresh.digest, approved_once_ref="fresh-consent")


def test_freshness_gap_restart_expiry_and_policy_are_independent_fences(account: Account) -> None:
    authority = account.authorization
    preview = authority.prepare("initial", 60)
    receipt = authority.confirm("initial", preview.digest, approved_once_ref="first-decision")
    assert authority.current() == receipt
    account.clock.advance(31)
    assert authority.current() is None
    account.record()
    assert authority.current() is None
    expired_preview = authority.prepare("old-preview", 120)
    for _ in range(12):
        account.clock.advance(10)
        account.record()
    with pytest.raises(InvalidTransition, match="window expired"):
        authority.confirm("old-preview", expired_preview.digest, approved_once_ref="expired-consent")
    limited = authority.prepare("last-in-generation", 2)
    authority.confirm("last-in-generation", limited.digest, approved_once_ref="second-decision")
    different = MainnetAuthorization(
        account.sessions, _SESSION, _ACCOUNT, replace(_LIMITS, risk_policy_digest="d" * 64), clock_ns=account.clock.read
    )
    assert different.current() is None
    account.clock.advance(2)
    assert authority.current() is None
    pending = authority.prepare("pre-restart", 60)
    account.reconciliations.begin_generation(_SESSION, 1)
    with pytest.raises(InvalidTransition, match="complete"):
        authority.prepare("blocked-at-boot", 60)
    account.clock.advance(1)
    account.record()
    with pytest.raises(InvalidTransition, match="scope changed"):
        authority.confirm("pre-restart", pending.digest, approved_once_ref="previous-generation-consent")
    assert authority.current() is None
    assert authority.confirm("initial", preview.digest, approved_once_ref="first-decision") == receipt


def test_latest_collateral_and_policy_scope_are_required_at_consumption(account: Account) -> None:
    authority = account.authorization
    preview = authority.prepare("enable", 60)
    changed_policy = MainnetAuthorization(
        account.sessions,
        _SESSION,
        _ACCOUNT,
        replace(_LIMITS, max_order_notional_usdt=Decimal(4)),
        clock_ns=account.clock.read,
    )
    with pytest.raises(InvalidTransition, match="scope changed"):
        changed_policy.confirm("enable", preview.digest, approved_once_ref="old-scope")
    account.clock.advance(1)
    account.record(wallet=_wallet(account.clock.read(), margin="1"))
    with pytest.raises(InvalidTransition, match="risk evidence"):
        authority.confirm("enable", preview.digest, approved_once_ref="low-margin")
    with pytest.raises(InvalidTransition, match="risk evidence"):
        authority.prepare("insufficient-margin", 60)
    account.clock.advance(1)
    account.record(positions=[{"symbol": "ETHUSDT", "side": "BUY", "quantity": "1", "average_entry_price": "20"}])
    with pytest.raises(InvalidTransition, match="risk evidence"):
        authority.prepare("foreign-exposure", 60)


def test_confirm_and_revoke_serialize_and_replay_cannot_reenable(account: Account) -> None:
    authority = account.authorization
    preview = authority.prepare("enable", 60)
    start = Barrier(2)

    def confirm():
        start.wait(timeout=5)
        try:
            return authority.confirm("enable", preview.digest, approved_once_ref="concurrent-consent")
        except InvalidTransition:
            return None

    def revoke() -> int:
        start.wait(timeout=5)
        return authority.revoke("stop")

    with ThreadPoolExecutor(max_workers=2) as pool:
        confirmed = pool.submit(confirm)
        revoked = pool.submit(revoke)
        result, stopped = confirmed.result(timeout=10), revoked.result(timeout=10)
    assert authority.revoke("stop") == stopped
    assert authority.current() is None
    if result is None:
        with pytest.raises(InvalidTransition, match="scope changed"):
            authority.confirm("enable", preview.digest, approved_once_ref="concurrent-consent")
    else:
        assert result.sequence < stopped
        assert authority.confirm("enable", preview.digest, approved_once_ref="concurrent-consent") == result
    assert authority.current() is None


def test_only_one_account_can_consume_approval_id_and_testnet_is_rejected(account: Account) -> None:
    authority = account.authorization
    approved = authority.prepare("first", 60)
    authority.confirm("first", approved.digest, approved_once_ref="same-consent")
    alias, other = "second-account", "other-mainnet"
    account.reconciliations.open_session(other, alias, _CONFIG, expected_uid="fixture-uid-2")
    account.reconciliations.begin_generation(other, 0)
    account.reconciliations.record(replace(_evidence(1, 1, account.clock.read()), session_id=other))
    other_authority = MainnetAuthorization(account.sessions, other, alias, _LIMITS, clock_ns=account.clock.read)
    other_preview = other_authority.prepare("second", 60)
    with pytest.raises(LedgerConflict, match="operator approval was already consumed"):
        other_authority.confirm("second", other_preview.digest, approved_once_ref="same-consent")
    assert other_authority.current() is None

    testnet = ReconciliationStore(account.sessions)
    testnet.open_session("mock-testnet", _ACCOUNT, _CONFIG, expected_uid="fixture-uid")
    foreign = MainnetAuthorization(account.sessions, "mock-testnet", _ACCOUNT, _LIMITS, clock_ns=account.clock.read)
    with pytest.raises(InvalidTransition, match="account unavailable"):
        foreign.prepare("wrong-environment", 60)
    with pytest.raises(InvalidTransition, match="account unavailable"):
        MainnetAuthorization(account.sessions, _SESSION, "wrong-alias", _LIMITS).revoke("wrong-account")


def test_audit_is_immutable_and_downgrade_refuses_history(account: Account) -> None:
    preview = account.authorization.prepare("retain", 60)
    account.authorization.confirm("retain", preview.digest, approved_once_ref="retained-consent")
    for statement in (
        "UPDATE mainnet_authorization_events SET occurred_at_ns=0",
        "DELETE FROM mainnet_authorization_events",
        "INSERT OR REPLACE INTO mainnet_authorization_events SELECT * FROM mainnet_authorization_events",
        "INSERT OR REPLACE INTO mainnet_reconciliation_facts SELECT * FROM mainnet_reconciliation_facts",
    ):
        with account.engine.begin() as connection, pytest.raises(IntegrityError):
            connection.execute(text(statement))
    with pytest.raises(RuntimeError, match="history must be preserved"):
        command.downgrade(account.config, "0016_mainnet_account_scope")
    # SQLite can complete empty, newer revision downgrades before refusing the historical one.
    command.upgrade(account.config, "head")
    assert account.authorization.current() is not None


def test_emergency_latches_and_needs_fresh_generation_for_cancel_authority(account: Account) -> None:
    journal = MainnetEmergencyStore(account.sessions, _SESSION, _ACCOUNT, clock_ns=account.clock.read)
    authority = account.authorization
    grant = authority.prepare("enable-first", 60)
    authority.confirm("enable-first", grant.digest, approved_once_ref="entry-proof")
    cutoff = account.clock.read() + 20 * NANOSECONDS
    with pytest.raises(LedgerConflict, match="already consumed"):
        journal.arm("duplicate-proof", "entry-proof", cutoff)
    assert authority.current() is not None
    account.clock.advance(1)
    stopped = journal.arm("approved-stop", "emergency-proof", cutoff)
    assert journal.arm("approved-stop", "emergency-proof", cutoff) == stopped
    armed = journal.progress()
    assert armed is not None and armed.permit_active
    assert authority.current() is None
    with pytest.raises(InvalidTransition, match="emergency orders"):
        authority.prepare("before-post-stop-evidence", 60)
    account.reconciliations.begin_generation(_SESSION, 1)
    reopened = journal.progress()
    assert reopened is not None and not reopened.permit_active
    assert journal.arm("approved-stop", "emergency-proof", cutoff) == stopped
    assert journal.current() is None
    account.clock.advance(1)
    account.record()
    preview = authority.prepare("new-activation", 60)
    with pytest.raises(LedgerConflict, match="already consumed"):
        authority.confirm("new-activation", preview.digest, approved_once_ref="emergency-proof")
    assert authority.confirm("new-activation", preview.digest, approved_once_ref="new-activation-proof")
    assert journal.progress() is None
    for statement in (
        "DELETE FROM mainnet_emergency_approvals",
        "UPDATE mainnet_emergency_approvals SET expires_at_ns=0",
    ):
        with account.engine.begin() as connection, pytest.raises(IntegrityError):
            connection.execute(text(statement))
    with pytest.raises(RuntimeError, match="approvals must be preserved"):
        command.downgrade(account.config, "0018_mainnet_dispatch")


@pytest.mark.parametrize("status", ["NEW", "UNTRIGGERED", "TRIGGERED"])
def test_unmanaged_working_order_revokes_entry_even_after_disappearing(account: Account, status: str) -> None:
    authority = account.authorization
    preview = authority.prepare("enable-before-external", 60)
    authority.confirm("enable-before-external", preview.digest, approved_once_ref="earlier-entry-proof")
    account.clock.advance(1)
    account.record(
        orders=[
            {
                "client_order_id": None,
                "venue_order_id": "unmanaged-at-venue",
                "status": status,
                "symbol": "BTCUSDT",
            }
        ]
    )
    assert account.reconciliations.latest(_SESSION).complete
    assert authority.current() is None
    with pytest.raises(InvalidTransition):
        authority.prepare("while-external-order-open", 60)
    account.clock.advance(1)
    account.record()
    assert authority.current() is None
    replacement = authority.prepare("explicit-resume", 60)
    assert authority.confirm("explicit-resume", replacement.digest, approved_once_ref="reviewed-after-external")


def test_migration_keeps_previous_mainnet_book_and_empty_authority_can_downgrade(tmp_path: Path) -> None:
    database = tmp_path / "legacy.sqlite"
    config = _config(database)
    command.upgrade(config, "0016_mainnet_account_scope")
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    store = ReconciliationStore(sessions, environment=ReconciliationEnvironment.MAINNET)
    try:
        store.open_session(_SESSION, _ACCOUNT, _CONFIG, expected_uid="fixture-uid")
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE account_sessions SET generation=1, reconciliation_revision=1 WHERE id=:session"),
                {"session": _SESSION},
            )
            connection.execute(
                text("""
                    INSERT INTO reconciliation_snapshots
                    (session_id, generation, revision, evidence_digest, wallet_json, positions_json, orders_json,
                     executions_json, complete, observed_at_ns)
                    VALUES (:session, 1, 1, :digest, '{}', '[]', '[]', '[]', 1, :now)
                """),
                {"session": _SESSION, "digest": _CONFIG, "now": _TIME},
            )
        previous = store.latest(_SESSION)
    finally:
        engine.dispose()
    receipt = upgrade_sqlite(database)
    assert receipt.backup.is_file()
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    store = ReconciliationStore(sessions, environment=ReconciliationEnvironment.MAINNET)
    try:
        assert store.latest(_SESSION) == previous
        authority = MainnetAuthorization(sessions, _SESSION, _ACCOUNT, _LIMITS, clock_ns=Clock().read)
        with pytest.raises(InvalidTransition, match="complete"):
            authority.prepare("no-new-observation", 60)
        command.downgrade(config, "0016_mainnet_account_scope")
        assert store.latest(_SESSION) == previous
    finally:
        engine.dispose()
