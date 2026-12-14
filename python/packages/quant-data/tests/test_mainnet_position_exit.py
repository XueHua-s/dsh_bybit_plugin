"""Fence one independently approved position reduction in temporary SQLite."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest
import test_mainnet_authorization as fixtures
from test_mainnet_authorization import _ACCOUNT, _SESSION, Account

from alembic import command
from quant_data.commands import CommandState, InvalidTransition, LedgerConflict, OrderType, RiskCode, Side
from quant_data.mainnet_authorization_contracts import NANOSECONDS
from quant_data.mainnet_position_exit import MainnetExitPermit, MainnetPositionExit
from quant_data.native_admission_record import NativeRiskRecord
from quant_data.reconciliation_events import NativeEventEvidence

account = fixtures.account
_POLICY = "e" * 64
_QUANTITY = Decimal("0.001")
_LIMIT = Decimal("9999.9")


def _signed_position(account: Account, quantity: str = "0.002", side: str = "BUY", **evidence: object) -> None:
    account.record(
        positions=[
            {
                "symbol": "BTCUSDT",
                "side": side,
                "quantity": quantity,
                "average_entry_price": "10000",
                "leverage": "1",
                "position_index": 0,
                "position_observed_at_ns": account.clock.read(),
            }
        ],
        **evidence,
    )


def _store(account: Account) -> MainnetPositionExit:
    _signed_position(account)
    return MainnetPositionExit(account.sessions, _SESSION, _ACCOUNT, ("BTCUSDT",), _POLICY, clock_ns=account.clock.read)


def _claim(exits: MainnetPositionExit, permit: MainnetExitPermit) -> str:
    risk = exits.risk_input(permit)
    decision = NativeRiskRecord(
        True,
        RiskCode.APPROVED,
        risk.book.version,
        _POLICY,
        "c" * 64,
        risk.observed_at_ns,
        risk.observed_at_ns + 2 * NANOSECONDS,
        _LIMIT,
    )
    return exits.claim(permit, risk, decision).id


@pytest.mark.parametrize("interruption", ["position", "incomplete", "native-event", "expired"])
@pytest.mark.parametrize("conditional", [False, True])
def test_authorization_cannot_reuse_a_preview_after_interrupted_evidence(
    account: Account, interruption: str, conditional: bool
) -> None:
    exits = _store(account)
    preview = exits.prepare(
        "prior-preview",
        "BTCUSDT",
        _QUANTITY,
        _LIMIT,
        order_type=OrderType.STOP_LIMIT if conditional else OrderType.LIMIT,
        trigger_price=Decimal(10000) if conditional else None,
    )
    assert exits.current() is None
    if interruption == "position":
        _signed_position(account, "0.001")
    elif interruption == "incomplete":
        _signed_position(account, complete=False, protected_reason="private_stream_unhealthy")
    elif interruption == "native-event":
        update = NativeEventEvidence("intervening-order", "order", "NEW", account.clock.read(), {})
        _signed_position(account, native_events=(update,))
    else:
        account.clock.advance(600)
    _signed_position(account)
    with pytest.raises(InvalidTransition, match="changed|superseded"):
        exits.confirm("prior-preview", preview.digest, "separate-proof", account.clock.read() + 600 * NANOSECONDS)
    assert exits.current() is None
    assert exits.existing(MainnetExitPermit(0, preview, account.clock.read())) is None


def test_conditional_preview_binds_basis_price_direction_and_action(account: Account) -> None:
    exits = _store(account)
    args = ("conditional-exit", "BTCUSDT", _QUANTITY, _LIMIT)
    trigger = Decimal(10000)
    preview = exits.prepare(*args, order_type=OrderType.STOP_LIMIT, trigger_price=trigger)
    assert preview.command.trigger_direction == "fall" and not preview.command.immediate_or_cancel
    assert '"trigger_basis":"LastPrice"' in preview.command.canonical()
    assert exits.prepare(*args, order_type=OrderType.STOP_LIMIT, trigger_price=trigger) == preview
    with pytest.raises(LedgerConflict, match="different terms"):
        exits.prepare(*args, order_type=OrderType.STOP_LIMIT, trigger_price=trigger + 1)
    with pytest.raises(LedgerConflict, match="different terms"):
        exits.prepare(*args, order_type=OrderType.LIMIT_IF_TOUCHED, trigger_price=trigger)


def test_reduce_short_uses_separate_proof_and_ends_at_launcher_cutoff(account: Account) -> None:
    exits = _store(account)
    _signed_position(account, side="SELL")
    entry = account.authorization.prepare("entry-proof", 45)
    account.authorization.confirm("entry-proof", entry.digest, approved_once_ref="entry-proof-ref")
    exit_preview = exits.prepare("exit-proof", "BTCUSDT", _QUANTITY, _LIMIT)
    assert exit_preview.command.side is Side.BUY and exit_preview.command.reduce_only
    cutoff = account.clock.read() + 10 * NANOSECONDS
    with pytest.raises(LedgerConflict, match="already"):
        exits.confirm("exit-proof", exit_preview.digest, "entry-proof-ref", cutoff)
    assert account.authorization.current() is not None
    _signed_position(account, side="SELL")
    permit = exits.confirm("exit-proof", exit_preview.digest, "exit-proof-ref", cutoff)
    assert permit.expires_at_ns == cutoff and exits.current() == permit
    assert account.authorization.current() is None
    assert exits.confirm("exit-proof", exit_preview.digest, "exit-proof-ref", cutoff) == permit
    with pytest.raises(LedgerConflict, match="already"):
        exits.confirm("exit-proof", exit_preview.digest, "replacement-proof", cutoff)
    account.clock.advance(10)
    assert exits.current() is None
    with pytest.raises(InvalidTransition, match="authority changed"):
        exits.risk_input(permit)
    with pytest.raises(RuntimeError, match="history must be preserved"):
        command.downgrade(account.config, "0019_mainnet_emergency")


@pytest.mark.parametrize("uncertain", [False, True])
def test_simultaneous_exit_handoffs_enqueue_at_most_one_native_command(account: Account, uncertain: bool) -> None:
    exits = _store(account)
    preview = exits.prepare("close-once", "BTCUSDT", _QUANTITY, _LIMIT)
    permit = exits.confirm("close-once", preview.digest, "one-exit-proof", account.clock.read() + 60 * NANOSECONDS)
    record_id = _claim(exits, permit)
    contenders = Barrier(2)
    sends: list[str] = []

    def send() -> None:
        sends.append(record_id)
        if uncertain:
            raise OSError("fixture transport could have accepted the command")

    def attempt() -> CommandState | None:
        contenders.wait(timeout=5)
        try:
            return exits.handoff(permit, record_id, lambda *_: True, send).state
        except (InvalidTransition, LedgerConflict):
            return None

    with ThreadPoolExecutor(max_workers=2) as threads:
        outcomes = [threads.submit(attempt) for _ in range(2)]
        states = [outcome.result(timeout=5) for outcome in outcomes]
    expected = CommandState.RECONCILIATION_REQUIRED if uncertain else CommandState.DISPATCHING
    assert sends == [record_id] and states.count(expected) == 1 and states.count(None) == 1
    assert exits.discard_unsent(record_id).state is expected


def test_new_stop_blocks_claimed_exit_and_discards_only_unsent_order(account: Account) -> None:
    exits = _store(account)
    preview = exits.prepare("close-before-stop", "BTCUSDT", _QUANTITY, _LIMIT)
    permit = exits.confirm(
        "close-before-stop", preview.digest, "one-exit-proof", account.clock.read() + 60 * NANOSECONDS
    )
    record_id = _claim(exits, permit)
    assert account.authorization.revoke("operator-revokes-everything") > permit.sequence
    with pytest.raises(InvalidTransition, match="authority changed"):
        exits.handoff(permit, record_id, lambda *_: True, lambda: pytest.fail("revoked order was sent"))
    assert exits.discard_unsent(record_id).state is CommandState.CANCELLED
