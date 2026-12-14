"""Drive protected Mainnet admission through the actual Nautilus sandbox in a child process."""

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from time import time_ns

import pytest
import test_bybit_operator_order as testnet_fixture
from nautilus_trader.adapters.sandbox.config import SandboxExecutionClientConfig
from nautilus_trader.adapters.sandbox.factory import SandboxLiveExecClientFactory
from nautilus_trader.config import LiveExecEngineConfig, LoggingConfig, TradingNodeConfig
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.identifiers import TraderId
from quant_data.commands import CommandRecord, CommandState, Environment, OrderCommand, OrderType, Side
from quant_data.ledger import CommandLedger
from quant_data.mainnet_authorization import MainnetAuthorization
from quant_data.mainnet_authorization_contracts import MainnetActivationLimits
from quant_data.mainnet_dispatch_ledger import MainnetDispatchLedger
from quant_engine.admission import _fingerprint_policy
from quant_engine.bybit_mainnet_execution import MainnetNativeExecution
from quant_engine.bybit_mainnet_owner import _MainnetAccountSession
from quant_engine.bybit_private_frame import ProfileCredential
from quant_engine.bybit_private_stream import BybitPrivateStream
from quant_engine.market_data import WebSocketConnection
from quant_execution.bybit_mainnet_preflight import BybitMainnetReconciliationReader
from quant_execution.bybit_native_node import NativeBybitRuntime, NativeOrder
from quant_execution.bybit_read_transport import BybitCredential
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from test_bybit_admission import _policy
from test_bybit_mainnet_owner import _database, _PrivateSocket, _Rest
from test_bybit_mainnet_preflight import _KEY, _PROFILE, _SECRET

_SESSION = "mainnet-sandbox-owner"
_ACCOUNT = "mainnet-sandbox-account"
_SYMBOLS = ("BTCUSDT",)


class _ExecutionReports(_Rest):
    def _result(self, path: str, params: Mapping[str, list[str]]) -> dict[str, object]:
        category = params.get("category", ["linear"])[0]
        if path == "/v5/position/list" and params.get("symbol") == ["BTCUSDT"]:
            return {"category": category, "list": [{"symbol": "BTCUSDT", "leverage": "1", "positionIdx": 0}]}
        if path == "/v5/account/fee-rate":
            return {"category": category, "list": [{"symbol": "BTCUSDT", "takerFeeRate": "0.0006"}]}
        if path == "/v5/market/risk-limit":
            return {
                "category": category,
                "list": [
                    {
                        "symbol": "BTCUSDT",
                        "riskLimitValue": "1000",
                        "maintenanceMargin": "0.01",
                        "initialMargin": "0.025",
                        "maxLeverage": "40",
                    }
                ],
            }
        if path in {"/v5/order/realtime", "/v5/order/history", "/v5/execution/list"}:
            settlement = testnet_fixture._SETTLEMENT
            rows: list[dict[str, object]] = []
            if settlement is not None:
                order, fill = settlement
                if path == "/v5/execution/list" and params.get("orderId") == [order["orderId"]]:
                    rows.append(fill)
                if path != "/v5/execution/list" and params.get("orderLinkId") == [order["orderLinkId"]]:
                    rows.append(order)
            return {"category": category, "list": rows, "nextPageCursor": ""}
        return super()._result(path, params)


class _MainnetSandboxStrategy(testnet_fixture._OrderStrategy):
    environment = Environment.MAINNET


class _Sandbox(NativeBybitRuntime):
    def __init__(
        self, after_prepare: Callable[[], None], *, uncertain: bool, strategy: _MainnetSandboxStrategy | None = None
    ) -> None:
        loop = asyncio.get_running_loop()
        if strategy is None:
            strategy = _MainnetSandboxStrategy(loop)
        node = TradingNode(
            TradingNodeConfig(
                trader_id=TraderId("MAINNET-001"),
                logging=LoggingConfig(log_level="OFF"),
                exec_engine=LiveExecEngineConfig(reconciliation=False, inflight_check_interval_ms=0),
                exec_clients={
                    "BYBIT": SandboxExecutionClientConfig(
                        venue="BYBIT", starting_balances=["100 USDT"], base_currency="USDT", book_type="L1_MBP"
                    )
                },
                timeout_post_stop=0.01,
            ),
            loop=loop,
        )
        node.cache.add_instrument(testnet_fixture._instrument("5"))
        node.trader.add_strategy(strategy)
        node.add_exec_client_factory("BYBIT", SandboxLiveExecClientFactory)
        node.build()
        super().__init__(node, strategy, startup_timeout=5)
        self.sent: list[str] = []
        self._after_prepare = after_prepare
        self._uncertain = uncertain

    def _transport_connected(self) -> bool:
        return self._strategy.is_running

    def prepare(self, record: CommandRecord, now_ns: int) -> NativeOrder:
        order = super().prepare(record, now_ns)
        assert order.time_in_force is (TimeInForce.IOC if record.command.trigger_price is None else TimeInForce.GTC)
        self._after_prepare()
        return order

    def send(self, order: NativeOrder) -> None:
        self.sent.append(order.client_order_id.value)
        super().send(order)
        if self._uncertain:
            raise RuntimeError("mock_uncertain_enqueue")


async def _until(predicate: Callable[[], bool]) -> None:
    async with asyncio.timeout(10):
        while not predicate():
            await asyncio.sleep(0.01)


async def _run(database: Path, case: str) -> dict[str, object]:
    _database(database)
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    account = _MainnetAccountSession(sessions, _PROFILE, _SESSION, _ACCOUNT, _SYMBOLS)
    account.open()
    reader = BybitMainnetReconciliationReader(
        ProfileCredential(_PROFILE.profile_ref, BybitCredential(_KEY, _SECRET)), _ExecutionReports()
    )
    early = reader.preflight(_PROFILE, _SYMBOLS)
    assert early.instrument_rules

    async def connect(endpoint: str) -> WebSocketConnection:
        assert endpoint == "wss://stream.bybit.com/v5/private"
        return _PrivateSocket(database.parent, first=False)

    stream = BybitPrivateStream(account, reader, connector=connect)
    policy = replace(
        _policy(), account_id=_ACCOUNT, environment="mainnet", max_order_notional=Decimal(6 if case == "risk" else 15)
    )
    offset = 0

    def clock() -> int:
        return time_ns() + offset

    limits = MainnetActivationLimits(_SYMBOLS, _fingerprint_policy(policy), Decimal(2), Decimal(15), Decimal(20), 60)
    authority = MainnetAuthorization(sessions, _SESSION, _ACCOUNT, limits, clock_ns=clock)
    ledger = MainnetDispatchLedger(sessions, authority)
    ordinary = CommandLedger(sessions)

    def after_prepare() -> None:
        nonlocal offset
        if case == "revoke":
            authority.revoke("between-native-prepare-and-enqueue")
        elif case == "expired":
            offset = 31_000_000_000
        elif case == "generation":
            account.begin_generation()

    await stream.start()
    try:
        await _until(lambda: stream.health().healthy)
        assert (await stream.reconcile()).complete
        if case != "without-grant":
            preview = authority.prepare("fixture-enable", 25)
            authority.confirm("fixture-enable", preview.digest, approved_once_ref="isolated-fixture-approval")
        native = _Sandbox(after_prepare, uncertain=case == "uncertain")
        native.start()
        try:
            await _until(lambda: native.health().state == "connected")
            execution = MainnetNativeExecution(
                account, ledger, policy, _SYMBOLS, native, stream.health, lambda: False, clock_ns=clock
            )
            order = OrderCommand(
                Environment.MAINNET,
                _ACCOUNT,
                "first-fixture-order",
                "BTCUSDT",
                Side.BUY,
                OrderType.LIMIT,
                Decimal("0.001"),
                Decimal(10000),
                immediate_or_cancel=True,
            )
            receipt = await execution.submit(order, reader)
            reported = receipt.command
            if reported is not None:
                assert not ordinary.claim_dispatch(reported.id)[0]
                with pytest.raises(ValueError, match="native admission ledger"):
                    ordinary.admit(order)
                replay = await execution.submit(order, reader)
                assert replay.outcome == "existing"
                assert replay.command is not None and replay.command.id == reported.id
            if case in {"fill", "uncertain"}:
                assert reported is not None and native.sent == [reported.native_client_order_id]
                await _until(lambda: testnet_fixture._SETTLEMENT is not None)
                if case == "uncertain":
                    await stream.close()
                    stream = BybitPrivateStream(account, reader, connector=connect)
                    await stream.start()
                    await _until(lambda: stream.health().healthy)
                assert (await stream.reconcile()).complete
                assert ordinary.get(reported.id).state is CommandState.FILLED
                assert ordinary.get(reported.id).cumulative_filled == Decimal("0.001")
            return {
                "outcome": receipt.outcome,
                "count": len(native.sent),
                "state": None if reported is None else reported.state.value,
                "reasons": receipt.reasons,
            }
        finally:
            await native.close()
    finally:
        await stream.close()
        engine.dispose()


@pytest.mark.parametrize(
    ("case", "outcome", "count", "state"),
    [
        ("without-grant", "refused", 0, None),
        ("risk", "refused", 0, "risk_rejected"),
        ("revoke", "refused", 0, "cancelled"),
        ("expired", "refused", 0, "cancelled"),
        ("generation", "refused", 0, "cancelled"),
        ("fill", "handed_off", 1, "dispatching"),
        ("uncertain", "uncertain", 1, "reconciliation_required"),
    ],
)
def test_mainnet_sandbox_native_authority(
    tmp_path: Path, case: str, outcome: str, count: int, state: str | None
) -> None:
    database = tmp_path / "mainnet-dispatch.sqlite"
    result = subprocess.run(
        [sys.executable, __file__, str(database), case],
        env={"PATH": os.environ["PATH"]},
        timeout=40,
        capture_output=True,
        check=False,
    )
    if (
        _KEY.encode() in result.stdout
        or _SECRET in result.stdout
        or _KEY.encode() in result.stderr
        or _SECRET in result.stderr
    ):
        raise AssertionError("sandbox exposed synthetic credential material")
    assert result.returncode == 0, result.stderr.decode()
    observed = json.loads(result.stdout.decode().splitlines()[-1])
    assert (observed["outcome"], observed["count"], observed["state"]) == (outcome, count, state)
    if case == "risk":
        assert "max_order_size" in observed["reasons"]
    with closing(sqlite3.connect(database)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM mainnet_dispatch_bindings").fetchone() == (int(state is not None),)
        assert conn.execute("SELECT COUNT(*) FROM execution_commands WHERE environment='mainnet'").fetchone() == (
            int(state is not None),
        )
        final = conn.execute("SELECT state FROM execution_commands").fetchone()
        if state is not None:
            assert conn.execute(
                "SELECT event.kind FROM mainnet_dispatch_bindings AS binding "
                "JOIN mainnet_authorization_events AS event ON event.sequence=binding.grant_sequence"
            ).fetchall() == [("grant",)]
            with pytest.raises(sqlite3.IntegrityError, match="binding is retained"):
                conn.execute("UPDATE mainnet_dispatch_bindings SET grant_sequence=grant_sequence")
        if count:
            assert final == ("filled",)
            assert conn.execute("SELECT COUNT(*) FROM execution_reservations").fetchone() == (0,)


if __name__ == "__main__":
    print(json.dumps(asyncio.run(_run(Path(sys.argv[1]), sys.argv[2]))))
