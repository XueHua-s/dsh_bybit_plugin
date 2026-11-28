"""Operator cancellation from the CLI through the pinned Nautilus sandbox."""

import asyncio
import hashlib
import json
import signal
import time
from collections.abc import Mapping
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.events import OrderAccepted, OrderCanceled, OrderEvent
from nautilus_trader.model.identifiers import ClientOrderId
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.model.orders import LimitOrder
from quant_data.commands import (
    CommandRecord,
    Environment,
    InvalidTransition,
    LedgerConflict,
    OrderCommand,
    OrderType,
    RiskCode,
    Side,
    canonical,
    fingerprint,
)
from quant_data.ledger import CommandLedger
from quant_data.native_cancel import NativeCancelStore
from quant_data.reconciliation_store import ReconciliationEvidence
from quant_engine.bybit_owner_bootstrap import main
from quant_engine.bybit_private_stream import BybitPrivateStream
from quant_engine.bybit_profiles import TrustedBybitProfile
from quant_engine.bybit_session import BybitSession
from quant_engine.market_data import WebSocketConnection
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_native_node import NativeTestnetRuntime
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from test_bybit_operator_order import _INSTRUMENT_ID, _instrument, _OrderStrategy, _OrderTransport
from test_bybit_owner_process import _database, _native, _process, _Socket, _until

_ACCOUNT = "fixture-account"
_SESSION = "owner-fixture-session"
_REQUEST = "previous-resting-order"
_FIXTURE_PROFILE = TrustedBybitProfile("fixture-profile", "81234567")
_CLIENT_ID = (
    "q" + fingerprint(canonical({"environment": "testnet", "account_ref": _ACCOUNT, "request_id": _REQUEST}))[:32]
)
_REPORT: dict[str, object] | None = None
_WIRE: _Socket | None = None


class _CancelTransport(_OrderTransport):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        report = _REPORT
        if report is not None and url.endswith("/order/realtime"):
            params = parse_qs(query)
            if params.get("orderLinkId") == [_CLIENT_ID] or ("settleCoin" in params and report["orderStatus"] == "New"):
                return json.dumps({"retCode": 0, "result": {"category": "linear", "list": [report]}}).encode()
        return super().get(url, query, headers, timeout_seconds)


class _RestingStrategy(_OrderStrategy):
    def on_start(self) -> None:
        asyncio.get_running_loop().call_soon(self._seed_native_order)

    def _seed_native_order(self) -> None:
        now = time.time_ns()
        self.stress_market("BTCUSDT", now)
        self.submit_order(
            LimitOrder(
                trader_id=self.trader_id,
                strategy_id=self.id,
                instrument_id=_INSTRUMENT_ID,
                client_order_id=ClientOrderId(_CLIENT_ID),
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str("0.001"),
                price=Price.from_str("9990.0"),
                time_in_force=TimeInForce.GTC,
                init_id=UUID4(),
                ts_init=now,
            )
        )

    def on_order_event(self, event: OrderEvent) -> None:
        global _REPORT
        super().on_order_event(event)
        if isinstance(event, (OrderAccepted, OrderCanceled)):
            assert event.client_order_id.value == _CLIENT_ID
            _REPORT = {
                "orderId": event.venue_order_id.value,
                "orderLinkId": event.client_order_id.value,
                "symbol": "BTCUSDT",
                "side": "Buy",
                "orderStatus": "New" if isinstance(event, OrderAccepted) else "Cancelled",
                "updatedTime": str(event.ts_event // 1_000_000),
                "qty": "0.001",
                "cumExecQty": "0",
            }
            if isinstance(event, OrderCanceled):
                assert _WIRE is not None
                _WIRE.queue.put_nowait(
                    json.dumps({"topic": "order.linear", "data": [{**_REPORT, "category": "linear"}]})
                )


def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _CancelTransport())


def _stream(session: BybitSession, provider: BybitReadOnlyProvider) -> BybitPrivateStream:
    async def connect(_: str) -> WebSocketConnection:
        global _WIRE
        _WIRE = _Socket(disconnect=False)
        return _WIRE

    return BybitPrivateStream(session, provider, connector=connect)


def _runtime(
    binding: BybitAccountBinding, credential: BybitCredentialMaterial, symbols: tuple[str, ...]
) -> NativeTestnetRuntime:
    return _native(binding, credential, symbols, strategy_factory=_RestingStrategy, instrument=_instrument())


def _account(sessions: sessionmaker[Session]) -> BybitSession:
    profile_fingerprint = hashlib.sha256(json.dumps(asdict(_FIXTURE_PROFILE), sort_keys=True).encode()).hexdigest()
    return BybitSession(
        sessions,
        session_id=_SESSION,
        account_ref=_ACCOUNT,
        profile=_FIXTURE_PROFILE,
        config_fingerprint=profile_fingerprint,
    )


def _admit_resting(sessions: sessionmaker[Session], account: BybitSession) -> CommandRecord:
    now = time.time_ns()
    account.open()
    account.record_reconciliation(ReconciliationEvidence(_SESSION, 1, {}, [], [], [], True, now))
    account.activate(1, now)
    ledger = CommandLedger(sessions)
    original = ledger.admit_native(
        OrderCommand(
            Environment.TESTNET,
            _ACCOUNT,
            _REQUEST,
            "BTCUSDT",
            Side.BUY,
            OrderType.LIMIT,
            Decimal("0.001"),
            Decimal("9990.0"),
        ),
        _SESSION,
        0,
        1,
        True,
        RiskCode.APPROVED,
        risk_book_version=ledger.native_risk_book(_SESSION, _ACCOUNT, 0, 1, now).version,
        policy_fingerprint="c" * 64,
        context_fingerprint="d" * 64,
        evaluated_at_ns=now,
        expires_at_ns=now + 10**9,
        reservation_price=Decimal(9990),
    )
    assert original.native_client_order_id == _CLIENT_ID
    assert ledger.claim_native_dispatch(original.id, _SESSION, 0, 1, now)[0]
    assert ledger.claim_native_dispatch(original.id, _SESSION, 0, 1, now, handoff=True)[0]
    account.protect("fixture_owner_stopped")
    return original


def _approval(command_id: str) -> dict[str, object]:
    return {
        "environment": "testnet",
        "session_id": _SESSION,
        "account_ref": _ACCOUNT,
        "profile_ref": _FIXTURE_PROFILE.profile_ref,
        "request_id": "fixture-cancel-1",
        "command_id": command_id,
        "expires_at_ms": time.time_ns() // 1_000_000 + 10_000,
    }


def _cancel_status(row: Mapping[str, object], field: str, expected: object) -> bool:
    receipt = row.get("operator_cancel")
    return isinstance(receipt, dict) and receipt.get(field) == expected


def test_cancel_worker_hands_off_through_nautilus_and_reconciles_terminal_order(
    venue_storage: tuple[Path | str, Engine],
) -> None:
    target, engine = venue_storage
    sessions = sessionmaker(engine)
    original = _admit_resting(sessions, _account(sessions))
    with _process(
        target,
        "--native-symbol",
        "BTCUSDT",
        order=_approval(original.id),
        script=__file__,
        action_flag="--approved-cancel-fd",
    ) as owner:
        rows = _until(owner, lambda row: _cancel_status(row, "command_state", "cancelled"))
        assert all(row["protected"] for row in rows)
        assert _cancel_status(rows[-1], "outcome", "handed_off")
        assert _cancel_status(rows[-1], "client_order_id", original.native_client_order_id)
        owner.send_signal(signal.SIGTERM)
        _, errors = owner.communicate(timeout=8)
        assert owner.returncode == 0 and not errors
    with _process(
        target, "--native-symbol", "BTCUSDT", order=_approval(original.id), action_flag="--approved-cancel-fd"
    ) as replacement:
        row = _until(replacement, lambda row: _cancel_status(row, "outcome", "existing"))[-1]
        assert _cancel_status(row, "command_state", "cancelled")
        replacement.send_signal(signal.SIGTERM)
        _, errors = replacement.communicate(timeout=8)
        assert replacement.returncode == 0 and not errors
    with engine.connect() as db:
        assert db.execute(text("SELECT state, command_id FROM emergency_events ORDER BY sequence")).all() == [
            ("freeze_new", original.id),
            ("cancel_open", original.id),
        ]
        assert db.scalar(text("SELECT count(*) FROM execution_reservations")) == 0
        assert db.scalar(text("SELECT count(*) FROM native_execution_events WHERE state = 'Cancelled'")) == 1


def test_pending_cancel_holds_activation_until_reconciled_with_original_fill(tmp_path: Path) -> None:
    path = _database(tmp_path)
    engine = create_engine(f"sqlite:///{path}")
    try:
        sessions = sessionmaker(engine)
        account = _account(sessions)
        original = _admit_resting(sessions, account)
        store = NativeCancelStore(sessions, _SESSION)
        now = time.time_ns()
        rows = {
            "client_order_id": _CLIENT_ID,
            "venue_order_id": "fixture-venue",
            "symbol": "BTCUSDT",
            "side": "BUY",
        }
        order = {
            **rows,
            "status": "PARTIALLY_FILLED",
            "quantity": "0.001",
            "filled_quantity": "0.0005",
            "timestamp_ns": now,
        }
        execution = {**rows, "trade_id": "fixture-trade", "quantity": "0.0005"}
        account.record_reconciliation(ReconciliationEvidence(_SESSION, 2, {}, [], [order], [execution], True, now))
        target = store.target(original.id, 0, 2, now)
        assert store.claim("cancel-partial", target, 0, 2, now)
        assert not store.claim("cancel-partial", target, 0, 2, now)
        with pytest.raises(LedgerConflict, match="different order"):
            store.lookup("cancel-partial", "another-command")
        assert target.command.cumulative_filled == Decimal("0.0005")
        generation = account.begin_generation().generation
        account.record_reconciliation(
            ReconciliationEvidence(_SESSION, 3, {}, [], [order], [execution], True, now, generation=generation)
        )
        with pytest.raises(InvalidTransition, match="cancellation outcome remains unresolved"):
            account.activate(3, now)
        account.record_reconciliation(
            ReconciliationEvidence(
                _SESSION,
                4,
                {},
                [],
                [{**order, "status": "CANCELLED", "timestamp_ns": now + 1}],
                [execution],
                True,
                now + 1,
                generation=generation,
            )
        )
        settled = store.lookup("cancel-partial", original.id)
        assert settled is not None and settled.state.value == "cancelled"
        assert settled.cumulative_filled == Decimal("0.0005")
        assert not account.activate(4, now + 1).protected
    finally:
        engine.dispose()


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_stream, native_factory=_runtime)
