"""Offline Testnet session/admission contract; no provider or venue IO."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from time import time_ns
from typing import Literal, cast
from urllib.parse import parse_qs

import pytest
from alembic import command
from alembic.config import Config
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.identifiers import ClientOrderId, InstrumentId, StrategyId, TraderId
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.model.orders import LimitOrder
from quant_data.commands import (
    CommandRecord,
    CommandState,
    Environment,
    InvalidTransition,
    OrderCommand,
    OrderType,
    RiskCode,
    Side,
)
from quant_data.ledger import CommandLedger
from quant_data.models import ExecutionReservation
from quant_data.native_risk_book import NativeRiskBook
from quant_data.native_valuation import reservation_notional
from quant_data.reconciliation_store import ReconciliationEvidence
from quant_engine.admission import NativeAdmission, NativeDispatchClaim, NativeProposal, RiskContextSource
from quant_engine.bybit_profiles import TrustedBybitProfile
from quant_engine.bybit_risk_estimates import BybitRiskEstimates
from quant_engine.bybit_session import BybitSession, BybitSessionUnavailable
from quant_engine.native_handoff import NativeHandoff
from quant_execution.bybit_http_provider import TESTNET_ENDPOINT, BybitCredential, BybitReadOnlyProvider
from quant_execution.bybit_native_market import NativeMarketEvidence, NativeStressMarket
from quant_execution.bybit_native_node import NativeOrder
from quant_execution.bybit_preflight import ProfileBinding
from quant_execution.bybit_risk_reference import CrossRiskReference, RiskTier, SymbolRiskReference
from quant_risk.models import RiskContext, RiskPolicy
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[3] / "packages" / "quant-data"


def test_native_reservation_rounds_up_at_ledger_precision() -> None:
    assert reservation_notional(Decimal("1.000000000000000001"), Decimal("1.000000000000000001")) == (
        "1.000000000000000003"
    )


class _Provider:
    def get_api_key_evidence(self, profile: ProfileBinding, timeout_seconds: float) -> dict[str, object]:
        return {
            "user_id": profile.expected_uid,
            "parent_uid": None,
            "is_master": False,
            "read_only": False,
            "unified": True,
            "expires_at_ms": 200_000,
            "ip_bindings": ["192.0.2.1"],
            "permissions": ["read", "linear_trade"],
        }

    def get_wallet_evidence(
        self, profile: ProfileBinding, account_type: str, timeout_seconds: float
    ) -> dict[str, object]:
        return {
            "observed_at_ms": 99_999,
            "account_type": "UNIFIED",
            "total_equity_usdt": "1000",
            "available_margin_usdt": "900",
        }

    def get_linear_instrument_evidence(
        self, profile: ProfileBinding, symbol: str, timeout_seconds: float
    ) -> dict[str, object]:
        return {
            "symbol": symbol,
            "observed_at_ms": 99_999,
            "tick_size": "1",
            "quantity_step": "1",
            "minimum_quantity": "1",
            "minimum_notional_usdt": "5",
        }

    def get_initial_report_coverage(
        self, profile: ProfileBinding, symbol: str, timeout_seconds: float
    ) -> dict[str, object]:
        return {
            "symbol": symbol,
            "observed_at_ms": 99_999,
            "orders_complete": True,
            "positions_complete": True,
            "executions_complete": True,
            "pagination_complete": True,
            "skipped_symbols": [],
        }


def _policy() -> RiskPolicy:
    return RiskPolicy(
        "account-fixture",
        "testnet",
        Decimal(500),
        Decimal(1000),
        Decimal(5),
        Decimal(3000),
        Decimal("0.1"),
        Decimal("0.2"),
        10,
        Decimal("0.02"),
        Decimal("0.02"),
        Decimal("0.5"),
        Decimal("0.01"),
        Decimal("0.1"),
        Decimal(1),
        Decimal("0.8"),
        Decimal(2),
        Decimal("0.001"),
        0,
        5000,
    )


def test_ai_proposal_is_risk_checked_and_claimed_without_venue_io(tmp_path: Path) -> None:
    database = tmp_path / "native.sqlite"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "head")
    sessions = sessionmaker(create_engine(f"sqlite:///{database}"))
    account = BybitSession(
        sessions,
        session_id="native-session",
        account_ref="account-fixture",
        profile=TrustedBybitProfile("profile", "81234567"),
        config_fingerprint="a" * 64,
    )
    assert account.open().protected
    wallet = {
        "risk_equity_usdt": "1000",
        "risk_available_margin_usdt": "900",
        "observed_at_ns": 100_000_000_000,
        "performance_sample": {"observed_at_ms": 100_000, "cash_usdt": "1000", "equity_usdt": "1000"},
    }
    account.record_reconciliation(
        ReconciliationEvidence("native-session", 1, wallet, [], [], [], True, 100_000_000_000)
    )
    assert not account.activate(1, 100_000_000_001).ready
    assert account.preflight(_Provider(), "BTCUSDT", 100_000).order_submission_allowed is False

    class Market:
        def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket:
            quote = NativeMarketEvidence(
                symbol,
                100_000_000_000,
                100_000_000_000,
                200_000_000_000,
                Decimal(99),
                Decimal(100),
                Decimal(100),
                Decimal(100),
                Decimal("0.001"),
                Decimal("0.1"),
                Decimal(1),
                Decimal("0.1"),
                Decimal(100),
                Decimal(5),
            )
            return NativeStressMarket(quote, Decimal(100), 100_000_000_000)

    limits = (RiskTier(Decimal(5000), Decimal("0.01"), Decimal(5)),)
    symbol = SymbolRiskReference("BTCUSDT", Decimal(2), Decimal("0.00055"), limits, ())
    estimates = BybitRiskEstimates(account, CrossRiskReference(account.binding(), 100_000, (symbol,)), Market())

    admission = NativeAdmission(account, CommandLedger(sessions))
    receipt = admission.admit_proposal(
        NativeProposal("request-1", "BTCUSDT", "buy", Decimal(1), Decimal(101)),
        estimates,
        _policy(),
        now_ns=100_000_000_000,
    )
    assert receipt.claim is not None
    assert receipt.command.state is CommandState.DISPATCHING
    assert receipt.claim.native_client_order_id == receipt.command.native_client_order_id
    with sessions() as session:
        reservation = session.get(ExecutionReservation, receipt.command.id)
        assert reservation is not None and reservation.reserved_notional == "101"

    reserved = admission.admit_proposal(
        NativeProposal("second-request", "BTCUSDT", "buy", Decimal(1), Decimal(101)),
        estimates,
        replace(_policy(), max_account_exposure=Decimal(150)),
        now_ns=100_000_001_000,
    )
    assert reserved.claim is None and "max_account_exposure" in reserved.reasons
    leveraged = admission.admit_proposal(
        NativeProposal("leveraged-order", "BTCUSDT", "buy", Decimal(1), Decimal(101)),
        estimates,
        replace(_policy(), max_leverage=Decimal(1)),
        now_ns=100_000_001_000,
    )
    assert leveraged.claim is None and "max_leverage" in leveraged.reasons

    proposal = NativeProposal("bad-side", "BTCUSDT", cast(Literal["buy", "sell"], "hold"), Decimal(1), Decimal(101))
    with pytest.raises(ValueError, match="native_proposal_side_invalid"):
        admission.admit_proposal(proposal, estimates, _policy(), now_ns=100_000_000_000)
    expired = admission.admit_proposal(
        NativeProposal("stale-clock", "BTCUSDT", "buy", Decimal(1), Decimal(101)),
        estimates,
        _policy(),
        now_ns=106_000_000_000,
    )
    assert expired.claim is None and expired.reasons == ("stale_snapshot",)

    class AdvancingSource:
        def context_for(self, command: OrderCommand, book: NativeRiskBook, *, now_ns: int) -> RiskContext:
            context = estimates.context_for(command, book, now_ns=now_ns)
            account.record_reconciliation(
                ReconciliationEvidence("native-session", 2, {"equity": "1000"}, [], [], [], True, 100_000_000_001)
            )
            return context

    with pytest.raises(InvalidTransition, match="reconciliation revision is stale"):
        admission.admit_proposal(
            NativeProposal("stale-request", "BTCUSDT", "buy", Decimal(1), Decimal(101)),
            AdvancingSource(),
            _policy(),
            now_ns=100_000_000_002,
        )

    assert account.begin_generation().protected
    client_id = receipt.command.native_client_order_id
    calls: list[str] = []

    class Resolver:
        def resolve(self, profile_ref: str) -> BybitCredential:
            assert profile_ref == "profile"
            return BybitCredential("fixture-api-key", b"fixture-api-secret-is-never-real")

    class Transport:
        wrong_account = False

        def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
            assert url.startswith(TESTNET_ENDPOINT)
            calls.append(url.removeprefix(TESTNET_ENDPOINT))
            params = parse_qs(query)
            result: dict[str, object] = {"category": "linear", "list": []}
            if calls[-1] == "/v5/user/query-api":
                result = {"userID": "81234568" if self.wrong_account else "81234567"}
            elif calls[-1] == "/v5/account/wallet-balance":
                result = {"list": [{"accountType": "UNIFIED", "totalEquity": "1000", "totalAvailableBalance": "900"}]}
            elif calls[-1] == "/v5/order/history":
                assert params["orderLinkId"] == [client_id]
                result["list"] = [
                    {
                        "orderId": "fixture-venue-order",
                        "orderLinkId": client_id,
                        "symbol": "BTCUSDT",
                        "side": "Buy",
                        "qty": "1",
                        "cumExecQty": "0",
                        "orderStatus": "Rejected",
                        "updatedTime": "100000",
                    }
                ]
            elif calls[-1] == "/v5/execution/list":
                assert params["orderId"] == ["fixture-venue-order"]
            return json.dumps({"retCode": 0, "result": result}).encode()

    transport = Transport()
    provider = BybitReadOnlyProvider(Resolver(), transport, clock_ms=lambda: 100_000)
    ledger = CommandLedger(sessions)
    assert not account.reconcile_provider(provider, private_stream_healthy=False, now_ns=100_000_000_000).complete
    assert ledger.get(receipt.command.id).state is CommandState.RECONCILIATION_REQUIRED
    assert account.reconcile_provider(provider, private_stream_healthy=True, now_ns=100_000_000_000).complete
    assert ledger.get(receipt.command.id).state is CommandState.REJECTED
    assert account.status().protected
    assert not account.activate(4, 100_000_000_001).ready
    with pytest.raises(BybitSessionUnavailable, match="testnet_preflight_missing"):
        account.require_ready()

    class EmptyFunds(_Provider):
        def get_wallet_evidence(
            self, profile: ProfileBinding, account_type: str, timeout_seconds: float
        ) -> dict[str, object]:
            return {**super().get_wallet_evidence(profile, account_type, timeout_seconds), "available_margin_usdt": "0"}

    account.preflight(EmptyFunds(), "BTCUSDT", 100_000)
    assert not account.status().ready
    with pytest.raises(BybitSessionUnavailable, match="testnet_preflight_funds_unavailable"):
        account.require_ready("BTCUSDT")
    account.preflight(_Provider(), "BTCUSDT", 100_000)
    assert account.status().ready
    with pytest.raises(BybitSessionUnavailable, match="testnet_preflight_symbol_mismatch"):
        account.require_ready("ETHUSDT")
    transport.wrong_account = True
    with pytest.raises(BybitSessionUnavailable, match="testnet_reconciliation_read_failed"):
        account.reconcile_provider(provider, private_stream_healthy=True, now_ns=100_000_000_000)
    assert account.status().protected
    assert account.status().reconciliation_revision == 4


def test_environment_and_account_are_server_bound(tmp_path: Path) -> None:
    database = tmp_path / "native.sqlite"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "head")
    sessions = sessionmaker(create_engine(f"sqlite:///{database}"))
    account = BybitSession(
        sessions,
        session_id="native-session",
        account_ref="account-fixture",
        profile=TrustedBybitProfile("profile", "81234567"),
        config_fingerprint="a" * 64,
    )
    account.open()
    try:
        NativeAdmission(account, CommandLedger(sessions)).admit(
            OrderCommand(
                Environment.INTERNAL_PAPER,
                "account-fixture",
                "request",
                "BTCUSDT",
                Side.BUY,
                OrderType.LIMIT,
                Decimal(1),
                Decimal(100),
            ),
            cast(RiskContextSource, object()),
            _policy(),
            now_ns=1,
        )
    except BybitSessionUnavailable as error:
        assert "testnet_session_not_ready" in str(error)
    else:
        raise AssertionError("protected session accepted an AI proposal")


@pytest.mark.parametrize("scenario", ["success", "uncertain", "stale", "expired", "preparation"])
def test_native_handoff_revalidates_and_submits_once(tmp_path: Path, scenario: str) -> None:
    database = tmp_path / "handoff.sqlite"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    account = BybitSession(
        sessions,
        session_id="native-session",
        account_ref="account-fixture",
        profile=TrustedBybitProfile("profile", "81234567"),
        config_fingerprint="a" * 64,
    )
    try:
        created = time_ns()
        account.open()
        account.record_reconciliation(
            ReconciliationEvidence("native-session", 1, {"equity": "1000"}, [], [], [], True, created)
        )
        account.activate(1, created)
        account.preflight(_Provider(), "BTCUSDT", 100_000)
        ledger = CommandLedger(sessions)
        command_record = ledger.admit_native(
            OrderCommand(
                Environment.TESTNET,
                "account-fixture",
                "request",
                "BTCUSDT",
                Side.BUY,
                OrderType.LIMIT,
                Decimal(1),
                Decimal(101),
            ),
            "native-session",
            0,
            1,
            True,
            RiskCode.APPROVED,
            risk_book_version=ledger.native_risk_book("native-session", "account-fixture", 0, 1, created).version,
            policy_fingerprint="c" * 64,
            context_fingerprint="d" * 64,
            evaluated_at_ns=created,
            expires_at_ns=created + 10_000_000_000,
            reservation_price=Decimal(100),
        )
        won, dispatched = ledger.claim_native_dispatch(command_record.id, "native-session", 0, 1, time_ns())
        assert won
        claim = NativeDispatchClaim(
            dispatched.id, dispatched.native_client_order_id, 0, 1, created if scenario == "expired" else None
        )
        emitted: list[str] = []

        class Sink:
            def prepare(self, record: CommandRecord, now_ns: int) -> LimitOrder:
                if scenario == "preparation":
                    raise ValueError("fixture preparation failed")
                if scenario == "stale":
                    account.record_reconciliation(
                        ReconciliationEvidence("native-session", 2, {"equity": "1000"}, [], [], [], True, time_ns())
                    )
                return LimitOrder(
                    trader_id=TraderId("TEST-001"),
                    strategy_id=StrategyId("TEST-001"),
                    instrument_id=InstrumentId.from_str("BTCUSDT-LINEAR.BYBIT"),
                    client_order_id=ClientOrderId(record.native_client_order_id),
                    order_side=OrderSide.BUY,
                    quantity=Quantity.from_str("1"),
                    price=Price.from_str("101"),
                    init_id=UUID4(),
                    ts_init=now_ns,
                )

            def send(self, order: NativeOrder) -> None:
                assert ledger.events(claim.command_id)[-1].event_id == "internal:native-handoff"
                emitted.append(order.client_order_id.value)
                if scenario == "uncertain":
                    raise RuntimeError("synthetic-sensitive-transport-detail")

        handoff = NativeHandoff(account, ledger, Sink())
        if scenario == "preparation":
            with pytest.raises(BybitSessionUnavailable, match="native_order_preparation_failed"):
                handoff.submit(claim)
            account.protect("testnet_reconciliation_read_failed")
            first, second = account.protection_history()
            assert first.reason == "native_order_preparation_failed" and first.command_id == claim.command_id
            assert second.reason == "testnet_reconciliation_read_failed" and second.previous.reason == first.reason
            assert second.previous.command_id == claim.command_id
            assert not emitted
        elif scenario == "stale":
            with pytest.raises(BybitSessionUnavailable, match="native_handoff_unavailable"):
                handoff.submit(claim)
            assert not emitted
            assert all(event.event_id != "internal:native-handoff" for event in ledger.events(claim.command_id))
        elif scenario == "expired":
            with pytest.raises(BybitSessionUnavailable, match="native_handoff_expired"):
                handoff.submit(claim)
            assert not emitted
            assert account.status().protected
            assert account.protection_history()[-1].command_id == claim.command_id
        else:
            if scenario == "uncertain":
                with pytest.raises(BybitSessionUnavailable, match="^native_handoff_uncertain$"):
                    handoff.submit(claim)
                assert account.status().protected
                assert account.protection_history()[-1].command_id == claim.command_id
                account.begin_generation()
                assert ledger.get(claim.command_id).state is CommandState.RECONCILIATION_REQUIRED
            else:
                assert handoff.submit(claim).native_client_order_id == claim.native_client_order_id
                assert not account.status().protected
            with pytest.raises(BybitSessionUnavailable):
                handoff.submit(claim)
            assert emitted == [claim.native_client_order_id]
    finally:
        engine.dispose()
