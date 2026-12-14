"""Drive the packaged operator path with a real Nautilus sandbox order."""

import json
import signal
import sqlite3
import subprocess
import sys
import time
from collections.abc import Mapping
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

import pytest
from alembic import command
from nautilus_trader.model.currencies import BTC, USDT
from nautilus_trader.model.data import FundingRateUpdate, MarkPriceUpdate, QuoteTick
from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.events import OrderEvent, OrderFilled
from nautilus_trader.model.identifiers import InstrumentId, Symbol
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.objects import Money, Price, Quantity
from quant_data.commands import CommandRecord
from quant_data.migrations import migration_config
from quant_data.postgres_owner import VENUE_ENTRY_LOCK, PostgresOwner
from quant_data.postgres_runtime import postgres_service_engine
from quant_data.reconciliation_store import ReconciliationStore
from quant_engine.bybit_owner_bootstrap import main
from quant_engine.bybit_private_stream import BybitPrivateStream
from quant_engine.bybit_session import BybitSession
from quant_engine.market_data import WebSocketConnection
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_native_market import NativeStressMarket
from quant_execution.bybit_native_node import NativeOrder, NativeTestnetRuntime, NativeTestnetStrategy
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from test_bybit_owner_process import (
    _COLD_START_TIMEOUT_SECONDS,
    _FIXTURE,
    _database,
    _native,
    _process,
    _Socket,
    _Transport,
    _until,
)
from test_venue_history import history_fixture_page

_INSTRUMENT_ID = InstrumentId.from_str("BTCUSDT-LINEAR.BYBIT")
_SETTLEMENT: tuple[dict[str, object], dict[str, object]] | None = None


class _OrderTransport(_Transport):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert headers["X-BAPI-API-KEY"] == _FIXTURE["api_key"]
        params = parse_qs(query)
        result: dict[str, object] = {"category": params.get("category", ["linear"])[0], "list": []}
        if url.endswith("/query-api"):
            result = {
                "userID": "81234567",
                "readOnly": 0,
                "unified": 1,
                "isMaster": False,
                "expiredAt": time.time_ns() // 1_000_000 + 600_000,
                "ips": ["192.0.2.1"],
                "permissions": {"ContractTrade": ["Order", "Position"]},
            }
        elif url.endswith("/instruments-info"):
            result["list"] = [
                {
                    "symbol": "BTCUSDT",
                    "priceFilter": {"tickSize": "0.1"},
                    "lotSizeFilter": {"qtyStep": "0.001", "minOrderQty": "0.001", "minNotionalValue": "5"},
                }
            ]
        elif url.endswith("/account/info"):
            result = {"marginMode": "REGULAR_MARGIN", "unifiedMarginStatus": 6, "spotHedgingStatus": "OFF"}
        elif url.endswith("/fee-rate"):
            result["list"] = [{"symbol": "BTCUSDT", "takerFeeRate": "0.0006"}]
        elif url.endswith("/position/list") and "symbol" in params:
            result["list"] = [{"symbol": "BTCUSDT", "leverage": "1", "positionIdx": 0}]
        elif url.endswith("/risk-limit"):
            result["list"] = [
                {
                    "symbol": "BTCUSDT",
                    "riskLimitValue": "1000",
                    "maintenanceMargin": "0.01",
                    "initialMargin": "0.025",
                    "maxLeverage": "40",
                }
            ]
        elif url.endswith("/wallet-balance"):
            return super().get(url, query, headers, timeout_seconds)
        elif "startTime" in params and url.endswith(("/order/history", "/execution/list")):
            result = history_fixture_page(url, params)
        elif _SETTLEMENT is not None:
            order, execution = _SETTLEMENT
            if url.endswith("/order/realtime") and params.get("orderLinkId") == [order["orderLinkId"]]:
                result["list"] = [order]
            elif url.endswith("/execution/list") and params.get("orderId") == [order["orderId"]]:
                result["list"] = [execution]
        return json.dumps({"retCode": 0, "result": result}).encode()


class _OrderStrategy(NativeTestnetStrategy):
    def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket:
        quote = QuoteTick(
            _INSTRUMENT_ID,
            Price.from_str("9999.9"),
            Price.from_str("10000.0"),
            Quantity.from_str("1.000"),
            Quantity.from_str("1.000"),
            now_ns,
            now_ns,
        )
        self.cache.add_quote_tick(quote)
        self.cache.add_funding_rate(
            FundingRateUpdate(_INSTRUMENT_ID, Decimal("0.0001"), now_ns, now_ns, next_funding_ns=now_ns + 10**10)
        )
        self.cache.add_mark_price(MarkPriceUpdate(_INSTRUMENT_ID, Price.from_str("10000.0"), now_ns, now_ns))
        self.msgbus.publish("data.quotes.BYBIT.BTCUSDT-LINEAR", quote)
        return super().stress_market(symbol, now_ns)

    def on_order_event(self, event: OrderEvent) -> None:
        global _SETTLEMENT
        super().on_order_event(event)
        if not isinstance(event, OrderFilled):
            return
        native = self.cache.order(event.client_order_id)
        assert native is not None and native.time_in_force == TimeInForce.IOC
        assert _SETTLEMENT is None
        ids = {
            "orderId": event.venue_order_id.value,
            "orderLinkId": event.client_order_id.value,
            "symbol": "BTCUSDT",
            "side": "Buy",
        }
        timestamp = str(event.ts_event // 1_000_000)
        _SETTLEMENT = (
            {
                **ids,
                "orderStatus": "Filled",
                "updatedTime": timestamp,
                "qty": str(native.quantity),
                "cumExecQty": str(native.filled_qty),
            },
            {
                **ids,
                "execType": "Trade",
                "execId": event.trade_id.value,
                "execTime": timestamp,
                "execQty": str(event.last_qty),
                "execPrice": str(event.last_px),
                "execFee": str(event.commission.as_decimal()),
                "feeCurrency": event.commission.currency.code,
            },
        )


def _instrument(max_quantity: str = "100") -> CryptoPerpetual:
    return CryptoPerpetual(
        instrument_id=_INSTRUMENT_ID,
        raw_symbol=Symbol("BTCUSDT"),
        base_currency=BTC,
        quote_currency=USDT,
        settlement_currency=USDT,
        is_inverse=False,
        price_precision=1,
        size_precision=3,
        price_increment=Price.from_str("0.1"),
        size_increment=Quantity.from_str("0.001"),
        min_quantity=Quantity.from_str("0.001"),
        max_quantity=Quantity.from_str(max_quantity),
        min_notional=Money.from_str("5 USDT"),
        margin_init=Decimal(1),
        margin_maint=Decimal("0.05"),
        maker_fee=Decimal("0.0002"),
        taker_fee=Decimal("0.0006"),
        ts_event=0,
        ts_init=0,
    )


def _create_runtime(
    binding: BybitAccountBinding, credential: BybitCredentialMaterial, symbols: tuple[str, ...]
) -> NativeTestnetRuntime:
    return _native(binding, credential, symbols, strategy_factory=_OrderStrategy, instrument=_instrument())


def _create_provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _OrderTransport())


def _create_stream(session: BybitSession, provider: BybitReadOnlyProvider) -> BybitPrivateStream:
    async def connect(_: str) -> WebSocketConnection:
        return _Socket(disconnect=False)

    return BybitPrivateStream(session, provider, connector=connect)


def _approval(*, limit: str = "10000", cap: str = "12") -> dict[str, object]:
    return {
        "environment": "testnet",
        "session_id": "owner-fixture-session",
        "account_ref": "fixture-account",
        "profile_ref": "fixture-profile",
        "request_id": "sandbox-ioc-1",
        "symbol": "BTCUSDT",
        "side": "buy",
        "quantity": "0.001",
        "limit_price": limit,
        "expires_at_ms": time.time_ns() // 1_000_000 + 10_000,
        "risk_policy": {
            "max_order_notional": cap,
            "max_position_notional": "12",
            "max_leverage": "1",
            "max_account_exposure": "12",
            "max_daily_loss_fraction": "0.05",
            "max_drawdown_fraction": "0.1",
            "max_concurrent_positions": 1,
            "max_slippage_fraction": "0.001",
            "max_spread_fraction": "0.001",
            "max_liquidity_participation": "0.1",
            "max_abs_funding_rate": "0.001",
            "min_liquidation_distance": "0.1",
            "max_concentration_fraction": "0.2",
            "correlation_threshold": "0.8",
            "max_correlated_exposure_fraction": "0.2",
            "fee_buffer_fraction": "0.001",
            "cooldown_ms": 1000,
            "snapshot_ttl_ms": 5000,
        },
    }


def _result(row: Mapping[str, object], field: str, expected: object) -> bool:
    receipt = row.get("operator_order")
    return isinstance(receipt, dict) and receipt.get(field) == expected


def _terminate_fixture_owner(engine: Engine, namespace: int) -> None:
    with engine.begin() as db:
        backend = db.scalar(
            text("""
                SELECT lock.pid FROM pg_catalog.pg_locks AS lock
                JOIN pg_catalog.pg_stat_activity AS activity ON activity.pid = lock.pid
                WHERE activity.application_name = current_schema() AND lock.granted AND lock.locktype = 'advisory'
                  AND lock.classid = CAST(:namespace AS oid)
            """),
            {"namespace": namespace},
        )
        assert type(backend) is int
        assert db.scalar(text("SELECT pg_catalog.pg_terminate_backend(:backend)"), {"backend": backend}) is True


def test_operator_order_fills_through_native_owner_and_cannot_replay(tmp_path: Path) -> None:
    db = _database(tmp_path)
    with _process(db, "--native-symbol", "BTCUSDT", order=_approval(), script=__file__) as owner:
        rows = _until(owner, lambda row: _result(row, "command_state", "filled"), timeout=_COLD_START_TIMEOUT_SECONDS)
        assert all(row["protected"] for row in rows)
        assert _result(rows[-1], "outcome", "handed_off")
        assert _result(rows[-1], "cumulative_filled", "0.001")
        assert isinstance(rows[-1]["native_acceptance_latency_ms"], float)
        owner.send_signal(signal.SIGTERM)
        _, errors = owner.communicate(timeout=8)
        assert owner.returncode == 0 and not errors

    for limit, result in (("10000", "existing"), ("10000.1", "refused")):
        approved = _approval(limit=limit)
        with _process(db, "--native-symbol", "BTCUSDT", order=approved, script=__file__) as owner:
            receipt = _until(
                owner,
                lambda row, expected=result: _result(row, "outcome", expected),
                timeout=_COLD_START_TIMEOUT_SECONDS,
            )[-1]
            assert receipt["protected"]
            owner.send_signal(signal.SIGTERM)
            _, errors = owner.communicate(timeout=8)
            assert owner.returncode == 0 and not errors
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute("SELECT state, cumulative_filled FROM execution_commands").fetchall() == [
            ("filled", "0.001")
        ]


def test_postgres_testnet_owner_freezes_and_recovers_original_native_fill(
    postgres_engine: Engine, postgres_service: str
) -> None:
    with postgres_engine.connect() as db:
        config = migration_config()
        config.attributes["connection"] = db
        command.upgrade(config, "head")
    alias = f"{postgres_service}-alias"
    with _process(postgres_service, "--native-symbol", "BTCUSDT", order=_approval(), script=__file__) as owner:
        filled = _until(owner, lambda row: _result(row, "command_state", "filled"))[-1]
        assert _result(filled, "outcome", "handed_off") and _result(filled, "cumulative_filled", "0.001")
        with _process(alias, script=__file__) as competitor:
            output, errors = competitor.communicate(timeout=8)
            assert competitor.returncode == 1 and not output
            assert errors.strip() == b"Testnet reconciliation worker failed"

        with closing(PostgresOwner.acquire(postgres_engine, VENUE_ENTRY_LOCK)):
            with postgres_engine.connect() as db:
                existing = (
                    db.execute(
                        text("""
                    SELECT pid FROM pg_catalog.pg_stat_activity WHERE application_name = current_schema()
                """)
                    )
                    .scalars()
                    .all()
                )
            argv = [
                str(Path(sys.executable).with_name("quant-engine-testnet-control")),
                "freeze",
                "--postgres-service",
                alias,
                "--session",
                "owner-fixture-session",
                "--account-ref",
                "fixture-account",
                "--request-id",
                "pg-freeze",
            ]
            controller = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + _COLD_START_TIMEOUT_SECONDS
                while True:
                    with postgres_engine.connect() as db:
                        waiting = set(
                            db.execute(
                                text("""
                                    SELECT lock.pid FROM pg_catalog.pg_locks AS lock
                                    JOIN pg_catalog.pg_stat_activity AS activity ON activity.pid = lock.pid
                                    WHERE activity.application_name = current_schema() AND NOT lock.granted
                                      AND lock.locktype = 'advisory' AND lock.classid = CAST(:namespace AS oid)
                                      AND lock.objid = CAST(:slot AS oid) AND lock.objsubid = 2
                                """),
                                {"namespace": VENUE_ENTRY_LOCK[0], "slot": VENUE_ENTRY_LOCK[1]},
                            ).scalars()
                        ) - set(existing)
                        if waiting:
                            assert db.scalar(text("SELECT COUNT(*) FROM emergency_events WHERE reason = 'freeze'")) == 0
                            break
                    assert controller.poll() is None and time.monotonic() < deadline
                    time.sleep(0.02)
            except BaseException:
                controller.kill()
                controller.communicate(timeout=8)
                raise
        output, errors = controller.communicate(timeout=8)
        assert controller.returncode == 0 and not errors and json.loads(output)["state"]["mode"] == "freeze"
        _terminate_fixture_owner(postgres_engine, 0x4259544F)
        output, errors = owner.communicate(timeout=8)
        assert owner.returncode == 1 and errors.strip() == b"Testnet reconciliation worker failed"
        events = [json.loads(line) for line in output.splitlines()]
        assert any(event.get("state") == "ownership_lost" for event in events)

    with _process(alias, "--native-symbol", "BTCUSDT", order=_approval(), script=__file__) as recovered:
        replay = _until(recovered, lambda row: _result(row, "outcome", "existing"))[-1]
        assert _result(replay, "command_state", "filled")
        recovered.send_signal(signal.SIGTERM)
        _, errors = recovered.communicate(timeout=8)
        assert recovered.returncode == 0 and not errors
    with postgres_engine.connect() as db:
        assert db.execute(text("SELECT state, cumulative_filled FROM execution_commands")).all() == [
            ("filled", "0.001")
        ]
    with pytest.raises(IntegrityError, match="uq_postgres_testnet_account_uid"):
        ReconciliationStore(sessionmaker(postgres_engine)).open_session(
            "alternate-session", "alternate-account", "d" * 64, expected_uid="81234567"
        )


def test_postgres_owner_loss_after_native_prepare_never_sends(postgres_engine: Engine, postgres_service: str) -> None:
    with postgres_engine.connect() as db:
        config = migration_config()
        config.attributes["connection"] = db
        command.upgrade(config, "head")
    with _process(
        postgres_service,
        "--native-symbol",
        "BTCUSDT",
        "--fixture-lose-owner-after-prepare",
        order=_approval(),
        script=__file__,
    ) as owner:
        output, errors = owner.communicate(timeout=12)
        assert owner.returncode == 1 and errors.strip() == b"Testnet reconciliation worker failed"
        assert any(json.loads(line).get("state") == "ownership_lost" for line in output.splitlines())
    with postgres_engine.connect() as db:
        identity, state, filled = db.execute(
            text("SELECT native_client_order_id, state, cumulative_filled FROM execution_commands")
        ).one()
        assert (state, filled) == ("dispatching", "0")
    with _process(postgres_service, "--native-symbol", "BTCUSDT", order=_approval(), script=__file__) as recovered:
        replay = _until(recovered, lambda row: _result(row, "outcome", "existing"))[-1]
        assert _result(replay, "command_state", "reconciliation_required")
        assert _result(replay, "client_order_id", identity)
        recovered.send_signal(signal.SIGTERM)
        recovered.communicate(timeout=8)
        assert recovered.returncode == 0


def test_operator_limit_veto_never_hands_off(tmp_path: Path) -> None:
    db = _database(tmp_path)
    with _process(db, "--native-symbol", "BTCUSDT", order=_approval(cap="5"), script=__file__) as owner:
        receipt = _until(owner, lambda row: _result(row, "outcome", "risk_rejected"))[-1]
        assert _result(receipt, "reasons", ["max_order_size"])
        assert receipt["native_acceptance_latency_ms"] is None
        assert receipt["protected"]
        owner.send_signal(signal.SIGTERM)
        _, errors = owner.communicate(timeout=8)
        assert owner.returncode == 0 and not errors


@pytest.mark.parametrize("fields", [{"environment": "mainnet"}, {"expires_at_ms": 1}, {"api_key": "invalid-input"}])
def test_worker_refuses_invalid_operator_frame_before_opening_account(
    tmp_path: Path, fields: dict[str, object]
) -> None:
    db = _database(tmp_path)
    with _process(db, "--native-symbol", "BTCUSDT", order=_approval() | fields, script=__file__) as owner:
        output, errors = owner.communicate(timeout=8)
        assert owner.returncode == 1 and errors == b"Testnet reconciliation worker failed\n" and not output
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM account_sessions").fetchone() == (0,)


if __name__ == "__main__":
    if "--fixture-lose-owner-after-prepare" not in sys.argv:
        main(provider_factory=_create_provider, stream_factory=_create_stream, native_factory=_create_runtime)
    else:
        sys.argv.remove("--fixture-lose-owner-after-prepare")
        service = sys.argv[sys.argv.index("--postgres-service") + 1]
        original_prepare = NativeTestnetRuntime.prepare

        def prepare_then_disconnect(native: NativeTestnetRuntime, record: CommandRecord, now_ns: int) -> NativeOrder:
            prepared = original_prepare(native, record, now_ns)
            engine = postgres_service_engine(service)
            try:
                _terminate_fixture_owner(engine, 0x4259544F)
            finally:
                engine.dispose()
            return prepared

        with (
            patch.object(NativeTestnetRuntime, "prepare", prepare_then_disconnect),
            patch.object(NativeTestnetRuntime, "send", side_effect=SystemExit(78)),
        ):
            main(provider_factory=_create_provider, stream_factory=_create_stream, native_factory=_create_runtime)
