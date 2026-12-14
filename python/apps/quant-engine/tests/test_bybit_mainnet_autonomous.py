"""Durable autonomous Mainnet proposal invariants on isolated SQLite only."""

import json
import time
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from alembic import command
from alembic.config import Config
from quant_data.commands import Environment, InvalidTransition, LedgerConflict, OrderType, Side
from quant_data.mainnet_authorization import MainnetAuthorization
from quant_data.mainnet_authorization_contracts import (
    MainnetActivationLimits,
    MainnetActivationPreview,
    MainnetActivationReceipt,
)
from quant_data.mainnet_strategy_store import MainnetStrategyRequest, MainnetStrategyStore
from quant_data.models import NativeStrategyRequest
from quant_data.native_strategy_store import StrategyQueueUnavailable
from quant_data.reconciliation_contracts import ReconciliationEnvironment, ReconciliationEvidence, ReconciliationRecord
from quant_data.reconciliation_store import ReconciliationStore
from quant_data.runtime_order_metrics import RuntimeOrderTotals
from quant_engine import bybit_mainnet_target
from quant_engine.bybit_mainnet_control import MainnetOwnedRuntime, MainnetOwnerControl
from quant_engine.bybit_mainnet_policy import MainnetControlPolicy
from quant_engine.bybit_session import BybitAccountSession
from quant_execution.bybit_native_market import NativeMarketEvidence, NativeStressMarket
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from test_bybit_admission import _policy

ROOT = Path(__file__).resolve().parents[3] / "packages" / "quant-data"
SESSION = "mainnet-autonomous-fixture"
DIGEST = "a" * 64


@pytest.fixture
def store(tmp_path: Path) -> MainnetStrategyStore:
    database = tmp_path / "mainnet-autonomous.sqlite"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    reconciliation = ReconciliationStore(sessions, environment=ReconciliationEnvironment.MAINNET)
    reconciliation.open_session(SESSION, "fixture-account", DIGEST, expected_uid="fixture-uid")
    return MainnetStrategyStore(sessions, SESSION, "fixture-account")


def enqueue(store: MainnetStrategyStore, request_id: str, *, cycle_id: str = "cycle-1", generation: int = 1):
    return store.enqueue(
        request_id,
        symbol="BTCUSDT",
        strategy_id="sma_cross",
        strategy_version="1.0.0",
        evidence_digest=DIGEST,
        target_exposure=Decimal(0),
        cycle_id=cycle_id,
        grant_id="grant-1",
        grant_digest=DIGEST,
        generation=generation,
        reconciliation_revision=7,
        expires_at_ns=9_999_999_999,
    )


def test_request_id_is_idempotent_and_conflicts_are_rejected(store: MainnetStrategyStore) -> None:
    first = enqueue(store, "request-1")
    assert enqueue(store, "request-1") == first
    with pytest.raises(LedgerConflict, match="request_conflict"):
        enqueue(store, "request-1", cycle_id="different-cycle")


def test_activity_projects_proposal_queue_time_version_and_session_risk_vetoes(store: MainnetStrategyStore) -> None:
    row = enqueue(store, "observable-proposal")
    with store._sessions.begin() as session:
        totals = session.get(RuntimeOrderTotals, (Environment.MAINNET.value, SESSION))
        assert totals is not None
        totals.risk_rejections = 7

    activity = store.activity(row.generation)

    assert activity.queue_depth == 1
    assert activity.risk_vetoes == 7
    assert activity.latest is not None
    assert activity.latest.strategy_id == "sma_cross"
    assert activity.latest.strategy_version == "1.0.0"
    assert activity.latest.received_at_ns > 0
    assert activity.latest.recorded_outcome == "queued"
    assert activity.latest.command_state is None
    assert enqueue(store, row.request_id) == row
    assert store.activity(row.generation) == activity
    after_reconnect = store.activity(row.generation + 1)
    assert after_reconnect.queue_depth == 0
    assert after_reconnect.risk_vetoes == 7
    assert after_reconnect.latest == activity.latest


def test_legacy_mainnet_request_has_no_invented_proposal_time(store: MainnetStrategyStore) -> None:
    with store._sessions.begin() as session:
        session.add(
            NativeStrategyRequest(
                session_id=SESSION,
                request_id="legacy-proposal",
                native_request_id="mainnet-strategy-legacy-proposal",
                grant_id="grant-1",
                grant_digest=DIGEST,
                generation=1,
                entry_revision=7,
                expires_at_ns=9_999_999_999,
                symbols_json='["BTCUSDT"]',
                outcome="queued",
                reason=None,
                plan_json=None,
                strategy_id="sma_cross",
                strategy_version="1.0.0",
                evidence_digest=DIGEST,
                target_exposure="0",
                cycle_id="legacy-cycle",
                proposal_revision=7,
                dispatch_revision=None,
                received_at_ns=None,
            )
        )

    activity = store.activity(1)

    assert activity.queue_depth == 1
    assert activity.latest is None


def test_mainnet_proposal_binds_latest_complete_revision(tmp_path: Path) -> None:
    database = tmp_path / "mainnet-revision-bind.sqlite"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    reconciliation = ReconciliationStore(sessions, environment=ReconciliationEnvironment.MAINNET)
    account = reconciliation.open_session("revision-bind", "fixture-account", DIGEST, expected_uid="fixture-uid")
    account = reconciliation.begin_generation(account.session_id, account.generation)
    for revision in (1, 2):
        reconciliation.record(
            ReconciliationEvidence(
                session_id=account.session_id,
                revision=revision,
                generation=account.generation,
                wallet={"account_type": "UNIFIED", "total_equity": "1000"},
                positions=[],
                orders=[],
                executions=[],
                complete=True,
                observed_at_ns=revision,
                environment=ReconciliationEnvironment.MAINNET,
            )
        )
    store = MainnetStrategyStore(sessions, account.session_id, account.account_ref)
    bound = store.enqueue(
        "stale-plan",
        symbol="BTCUSDT",
        strategy_id="sma_cross",
        strategy_version="1.0.0",
        evidence_digest=DIGEST,
        target_exposure=Decimal("0.1"),
        cycle_id="cycle-stale-plan",
        grant_id="grant-1",
        grant_digest=DIGEST,
        generation=account.generation,
        reconciliation_revision=1,
        expires_at_ns=9_999_999_999,
        bind_latest_reconciliation=True,
    )
    assert bound.reconciliation_revision == 2
    assert bound.proposal_revision == 1
    assert bound.dispatch_revision is None
    retried = store.enqueue(
        "stale-plan",
        symbol="BTCUSDT",
        strategy_id="sma_cross",
        strategy_version="1.0.0",
        evidence_digest=DIGEST,
        target_exposure=Decimal("0.1"),
        cycle_id="cycle-stale-plan",
        grant_id="grant-1",
        grant_digest=DIGEST,
        generation=account.generation,
        reconciliation_revision=1,
        expires_at_ns=9_999_999_999,
        bind_latest_reconciliation=True,
    )
    assert retried == bound
    engine.dispose()


def test_one_active_request_per_generation_and_recovery_after_finish(store: MainnetStrategyStore) -> None:
    first = enqueue(store, "request-1")
    with pytest.raises(StrategyQueueUnavailable, match="queue_busy"):
        enqueue(store, "request-2")
    next_generation = enqueue(store, "request-generation-2", generation=2)
    assert next_generation.generation == 2
    claimed = store.claim(first.generation)
    assert claimed is not None and claimed.outcome == "evaluating"
    plan = '{"reduce_only":true,"quantity":"0.001"}'
    store.record_plan(first.request_id, plan)
    store.record_plan(first.request_id, plan)
    with pytest.raises(LedgerConflict, match="plan_changed"):
        store.record_plan(first.request_id, '{"quantity":"0.002"}')
    store.finish(first.request_id, "refused", "fixture")
    second = enqueue(store, "request-2")
    assert second.request_id == "request-2"


def test_invalid_exposure_and_digest_never_enter_queue(store: MainnetStrategyStore) -> None:
    with pytest.raises(ValueError, match="target_exposure_invalid"):
        store.enqueue(
            "invalid-exposure",
            symbol="BTCUSDT",
            strategy_id="sma_cross",
            strategy_version="1.0.0",
            evidence_digest=DIGEST,
            target_exposure=Decimal("1.1"),
            cycle_id="cycle-1",
            grant_id="grant-1",
            grant_digest=DIGEST,
            generation=1,
            reconciliation_revision=7,
            expires_at_ns=9_999_999_999,
        )
    with pytest.raises(ValueError, match="evidence_digest_invalid"):
        store.enqueue(
            "invalid-digest",
            symbol="BTCUSDT",
            strategy_id="sma_cross",
            strategy_version="1.0.0",
            evidence_digest="not-a-digest",
            target_exposure=Decimal(0),
            cycle_id="cycle-1",
            grant_id="grant-1",
            grant_digest=DIGEST,
            generation=1,
            reconciliation_revision=7,
            expires_at_ns=9_999_999_999,
        )


def test_plan_is_bounded_and_unknown_requests_cannot_be_claimed(store: MainnetStrategyStore) -> None:
    assert store.claim(1) is None
    row = enqueue(store, "request-1")
    with pytest.raises(ValueError, match="plan_size"):
        store.record_plan(row.request_id, "x" * 65_537)


class _Authority:
    def __init__(self, receipt: MainnetActivationReceipt) -> None:
        self.receipt = receipt

    def current(self) -> MainnetActivationReceipt:
        return self.receipt


class _Native:
    def __init__(self) -> None:
        self.quote = NativeMarketEvidence(
            "BTCUSDT",
            1,
            1,
            2,
            Decimal(9999),
            Decimal(10001),
            Decimal("0.5"),
            Decimal("0.5"),
            Decimal(0),
            Decimal("0.001"),
            Decimal("0.1"),
            Decimal("0.001"),
            Decimal(5),
            Decimal(5),
        )

    def stress_market(self, _symbol: str, _now_ns: int) -> NativeStressMarket:
        return NativeStressMarket(self.quote, Decimal(10000), 1)


def _strategy_request(target: str) -> MainnetStrategyRequest:
    return MainnetStrategyRequest(
        "request-1",
        "native-request-1",
        "grant-1",
        _grant_digest(),
        1,
        7,
        9_999_999_999,
        "BTCUSDT",
        "sma_cross",
        "1.0.0",
        DIGEST,
        Decimal(target),
        "cycle-1",
        "queued",
        None,
        None,
    )


def _grant_digest() -> str:
    limits = MainnetActivationLimits(("BTCUSDT",), DIGEST, Decimal(1), Decimal(30), Decimal(30), 60)
    preview = MainnetActivationPreview(DIGEST, SESSION, 1, 7, DIGEST, DIGEST, 0, limits, 60, 1)
    return preview.digest


def _strategy_owner() -> MainnetOwnerControl:
    limits = MainnetActivationLimits(("BTCUSDT",), DIGEST, Decimal(1), Decimal(30), Decimal(30), 60)
    preview = MainnetActivationPreview(DIGEST, SESSION, 1, 7, DIGEST, DIGEST, 0, limits, 60, 1)
    receipt = MainnetActivationReceipt(1, preview, 1, 1)
    owner = object.__new__(MainnetOwnerControl)
    owner._session = cast(BybitAccountSession, SimpleNamespace(session_id=SESSION, account_ref="fixture-account"))
    owner._authority = cast(MainnetAuthorization, _Authority(receipt))
    owner._native = cast(MainnetOwnedRuntime, _Native())
    owner._policy = cast(
        MainnetControlPolicy,
        SimpleNamespace(limits=limits, risk=SimpleNamespace(max_liquidity_participation=Decimal("0.1"))),
    )
    return owner


@pytest.mark.parametrize("target", ["0.05", "0"])
def test_same_direction_lower_target_uses_position_bounded_reduce_only_ioc(
    monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    owner = _strategy_owner()
    evidence = ReconciliationRecord(
        SESSION, 1, 7, DIGEST, {}, [], [], [], True, None, 1, ReconciliationEnvironment.MAINNET
    )
    position = SimpleNamespace(symbol="BTCUSDT", side="BUY", quantity=Decimal("0.01"), mark=Decimal(10000))
    monkeypatch.setattr(bybit_mainnet_target, "portfolio_basis", lambda _evidence, _now: (Decimal(1000), (position,)))

    command = owner._strategy_command(_strategy_request(target), evidence)

    assert command.environment is Environment.MAINNET
    assert command.side is Side.SELL
    assert command.order_type is OrderType.LIMIT
    assert command.reduce_only and command.immediate_or_cancel
    assert command.quantity <= position.quantity
    assert command.limit_price is not None
    assert command.quantity * command.limit_price <= owner._policy.limits.max_order_notional_usdt
    assert command.expected_position_quantity == position.quantity


def test_opposite_side_target_requires_a_separate_cycle(monkeypatch: pytest.MonkeyPatch) -> None:
    owner = _strategy_owner()
    evidence = ReconciliationRecord(
        SESSION, 1, 7, DIGEST, {}, [], [], [], True, None, 1, ReconciliationEnvironment.MAINNET
    )
    position = SimpleNamespace(symbol="BTCUSDT", side="BUY", quantity=Decimal("0.01"), mark=Decimal(10000))
    monkeypatch.setattr(bybit_mainnet_target, "portfolio_basis", lambda _evidence, _now: (Decimal(1000), (position,)))

    with pytest.raises(InvalidTransition, match="reversal_requires_separate_cycle"):
        owner._strategy_command(_strategy_request("-0.05"), evidence)


def test_strategy_roster_uses_named_fields_and_rejects_invalid_references() -> None:
    risk_policy = {
        key: str(value) if isinstance(value, Decimal) else value
        for key, value in asdict(_policy()).items()
        if key not in {"environment", "account_id"}
    }
    frame = {
        "environment": "mainnet",
        "session_id": SESSION,
        "account_ref": "fixture-account",
        "profile_ref": "fixture-profile",
        "symbols": ["BTCUSDT"],
        "expires_at_ms": time.time_ns() // 1_000_000 + 60_000,
        "max_duration_seconds": 30,
        "minimum_available_margin_usdt": "1",
        "max_order_notional_usdt": "20",
        "max_total_notional_usdt": "20",
        "risk_policy": risk_policy,
        "strategy_roster": [
            {"evidence_digest": DIGEST, "version": "1.0.0", "strategy_id": "sma_cross", "symbol": "BTCUSDT"}
        ],
    }

    policy = MainnetControlPolicy.parse(
        json.dumps(frame).encode(),
        session_id=SESSION,
        account_ref="fixture-account",
        profile_ref="fixture-profile",
        symbols=("BTCUSDT",),
    )
    assert MainnetActivationLimits.parse(json.loads(json.dumps(policy.limits.fields()))) == policy.limits
    assert policy.limits.strategy_roster == (("BTCUSDT", "sma_cross", "1.0.0", DIGEST),)

    frame["strategy_roster"] = [
        {"symbol": "BTCUSDT", "strategy_id": "SMA CROSS", "version": "1.0.0", "evidence_digest": DIGEST}
    ]
    with pytest.raises(ValueError, match="mainnet_strategy_roster_invalid"):
        MainnetControlPolicy.parse(
            json.dumps(frame).encode(),
            session_id=SESSION,
            account_ref="fixture-account",
            profile_ref="fixture-profile",
            symbols=("BTCUSDT",),
        )


print("ok Mainnet autonomous store: idempotency, one-active-generation fence, immutable plans and validation")
