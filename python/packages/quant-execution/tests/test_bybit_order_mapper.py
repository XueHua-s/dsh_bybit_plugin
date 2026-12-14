"""Offline tests for the server-owned Testnet order mapping boundary."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
from time import time_ns
from typing import Literal

import pytest
from nautilus_trader.adapters.sandbox.config import SandboxExecutionClientConfig
from nautilus_trader.adapters.sandbox.factory import SandboxLiveExecClientFactory
from nautilus_trader.config import LiveExecEngineConfig, LoggingConfig, TradingNodeConfig
from nautilus_trader.core import nautilus_pyo3 as pyo3
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.execution.reports import OrderStatusReport
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.currencies import USDT
from nautilus_trader.model.data import FundingRateUpdate, MarkPriceUpdate, QuoteTick
from nautilus_trader.model.enums import OrderSide, OrderStatus, TimeInForce
from nautilus_trader.model.enums import OrderType as NativeOrderType
from nautilus_trader.model.identifiers import (
    AccountId,
    ClientOrderId,
    InstrumentId,
    StrategyId,
    Symbol,
    TraderId,
    Venue,
    VenueOrderId,
)
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.objects import Currency, Money, Price, Quantity
from nautilus_trader.model.orders import LimitIfTouchedOrder, StopLimitOrder
from quant_data.commands import (
    CommandRecord,
    CommandState,
    Environment,
    OrderCommand,
    OrderType,
    Side,
    canonical,
    fingerprint,
)
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_native_market import project_market
from quant_execution.bybit_native_node import (
    NativeBybitRuntime,
    NativeTestnetRuntime,
    NativeTestnetStrategy,
    build_mainnet_node,
    build_testnet_node,
)
from quant_execution.bybit_order_mapper import map_bybit_order, map_testnet_order
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding


def _instrument(symbol: str = "BTCUSDT", *, qualified: bool = False) -> CryptoPerpetual:
    return CryptoPerpetual(
        instrument_id=InstrumentId(Symbol(f"{symbol}-LINEAR" if qualified else symbol), Venue("BYBIT")),
        raw_symbol=Symbol(symbol),
        base_currency=Currency.from_str("BTC"),
        quote_currency=USDT,
        settlement_currency=USDT,
        is_inverse=False,
        price_precision=1,
        size_precision=3,
        price_increment=Price.from_str("0.1"),
        size_increment=Quantity.from_str("0.001"),
        min_quantity=Quantity.from_str("0.001"),
        max_quantity=Quantity.from_str("100"),
        min_notional=Money.from_str("5 USDT"),
        margin_init=Decimal(1),
        margin_maint=Decimal("0.5"),
        maker_fee=Decimal("0.0002"),
        taker_fee=Decimal("0.0006"),
        ts_event=0,
        ts_init=0,
    )


def _command(
    order_type: OrderType = OrderType.LIMIT,
    environment: Environment = Environment.TESTNET,
    quantity: Decimal = Decimal("0.010"),
    limit_price: Decimal | None = None,
    reduce_only: bool = False,
) -> OrderCommand:
    return OrderCommand(
        environment=environment,
        account_ref="account-fixture",
        request_id="request-fixture",
        symbol="BTCUSDT",
        side=Side.BUY,
        order_type=order_type,
        quantity=quantity,
        limit_price=(Decimal("60000.0") if limit_price is None else limit_price)
        if order_type is OrderType.LIMIT
        else None,
        reduce_only=reduce_only,
    )


def _record(command: OrderCommand, client_id: str | None = None) -> CommandRecord:
    scope = canonical(
        {
            "environment": command.environment.value,
            "account_ref": command.account_ref,
            "request_id": command.request_id,
        }
    )
    allocated_id = "q" + fingerprint(scope)[:32] if client_id is None else client_id
    return CommandRecord(
        "command-fixture",
        command,
        fingerprint(command.canonical()),
        allocated_id,
        CommandState.READY,
        Decimal(0),
        0,
    )


def test_maps_limit_with_stable_id_and_reduce_only() -> None:
    record = _record(_command(reduce_only=True))
    order = map_testnet_order(
        record,
        _instrument(),
        TraderId("TRADER-001"),
        StrategyId("STRATEGY-001"),
        init_id=UUID4.from_str("00000000-0000-4000-8000-000000000001"),
        ts_init_ns=123,
    )
    assert order.client_order_id.value == record.native_client_order_id
    assert order.instrument_id.value == "BTCUSDT.BYBIT"
    assert order.side is OrderSide.BUY
    assert order.quantity.as_decimal() == Decimal("0.010")
    assert order.price.as_decimal() == Decimal("60000.0")
    assert order.is_reduce_only
    assert order.ts_init == 123


def test_maps_market_without_price() -> None:
    record = _record(_command(OrderType.MARKET))
    order = map_testnet_order(
        record,
        _instrument(),
        TraderId("TRADER-001"),
        StrategyId("STRATEGY-001"),
        ts_init_ns=1,
    )
    assert order.order_type.name == "MARKET"
    assert not order.has_price


def test_rejects_non_ready_command_record() -> None:
    command = _command()
    record = CommandRecord(
        "command-fixture",
        command,
        fingerprint(command.canonical()),
        _record(command).native_client_order_id,
        CommandState.ADMITTED,
        Decimal(0),
        0,
    )
    with pytest.raises(ValueError, match="risk-approved"):
        map_testnet_order(record, _instrument(), TraderId("TRADER-001"), StrategyId("STRATEGY-001"), ts_init_ns=1)


@pytest.mark.parametrize(
    "record, instrument, message",
    (
        (_record(_command(environment=Environment.DEMO)), _instrument(), "Testnet"),
        (_record(_command()), _instrument("ETHUSDT"), "catalog"),
        (_record(_command(), "not-ledger-id"), _instrument(), "client order ID"),
        (
            _record(_command(quantity=Decimal("0.0105"))),
            _instrument(),
            "increment",
        ),
        (
            _record(_command(limit_price=Decimal("60000.05"))),
            _instrument(),
            "increment",
        ),
    ),
)
def test_rejects_untrusted_or_inexact_inputs(
    record: CommandRecord,
    instrument: CryptoPerpetual,
    message: str,
) -> None:
    with pytest.raises((ValueError, TypeError), match=message):
        map_testnet_order(
            record,
            instrument,
            TraderId("TRADER-001"),
            StrategyId("STRATEGY-001"),
            ts_init_ns=1,
        )


def test_rejects_tampered_command_fingerprint() -> None:
    command = _command()
    record = CommandRecord(
        "command-fixture", command, "0" * 64, _record(command).native_client_order_id, CommandState.READY, Decimal(0), 0
    )
    with pytest.raises(ValueError, match="fingerprint"):
        map_testnet_order(record, _instrument(), TraderId("TRADER-001"), StrategyId("STRATEGY-001"), ts_init_ns=1)


def test_rejects_non_bybit_catalog_instrument() -> None:
    instrument = _instrument()
    sim = CryptoPerpetual(
        instrument_id=InstrumentId(Symbol("BTCUSDT"), Venue("SIM")),
        raw_symbol=instrument.raw_symbol,
        base_currency=instrument.base_currency,
        quote_currency=instrument.quote_currency,
        settlement_currency=instrument.settlement_currency,
        is_inverse=instrument.is_inverse,
        price_precision=instrument.price_precision,
        size_precision=instrument.size_precision,
        price_increment=instrument.price_increment,
        size_increment=instrument.size_increment,
        min_quantity=instrument.min_quantity,
        max_quantity=instrument.max_quantity,
        min_notional=instrument.min_notional,
        margin_init=instrument.margin_init,
        margin_maint=instrument.margin_maint,
        maker_fee=instrument.maker_fee,
        taker_fee=instrument.taker_fee,
        ts_event=0,
        ts_init=0,
    )
    with pytest.raises(ValueError, match="Bybit"):
        map_testnet_order(_record(_command()), sim, TraderId("TRADER-001"), StrategyId("STRATEGY-001"), ts_init_ns=1)


def _dispose_node(node: TradingNode | None, loop: asyncio.AbstractEventLoop) -> None:
    try:
        if node is not None:
            # The pinned node closes an idle loop without draining actor tasks.
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            node.dispose()
    finally:
        if not loop.is_closed():
            loop.close()


@pytest.mark.parametrize(
    ("quote_offset", "funding_offset", "next_offset", "reason"),
    [
        (-3_000_000_001, 0, 1, "native_quote_stale_or_future"),
        (1, 0, 1, "native_quote_stale_or_future"),
        (0, -90_000_000_001, 1, "native_funding_stale_or_future"),
        (0, 1, 2, "native_funding_stale_or_future"),
        (0, 0, 0, "native_funding_stale_or_future"),
    ],
)
def test_native_market_checks_source_timestamps_and_funding_period(
    quote_offset: int, funding_offset: int, next_offset: int, reason: str
) -> None:
    now = 100_000_000_000
    instrument = _instrument(qualified=True)
    quote = QuoteTick(
        instrument.id,
        Price.from_str("9.0"),
        Price.from_str("10.0"),
        Quantity.from_str("1.000"),
        Quantity.from_str("2.000"),
        now + quote_offset,
        now,
    )
    funding = FundingRateUpdate(
        instrument.id, Decimal("0.0001"), now + funding_offset, now, next_funding_ns=now + next_offset
    )
    with pytest.raises(ValueError, match=reason):
        project_market(instrument, quote, funding, now)


def test_native_market_uses_side_specific_depth_and_minimum_notional() -> None:
    now = 100_000_000_000
    instrument = _instrument(qualified=True)
    quote = QuoteTick(
        instrument.id,
        Price.from_str("9.0"),
        Price.from_str("10.0"),
        Quantity.from_str("1.000"),
        Quantity.from_str("2.000"),
        now,
        now,
    )
    funding = FundingRateUpdate(instrument.id, Decimal("-0.0002"), now, now, next_funding_ns=now + 6_000_000_000)
    market = project_market(instrument, quote, funding, now)
    assert market.funding_rate == Decimal("-0.0002")
    assert market.min_notional == Decimal(5)
    buy = _command(quantity=Decimal("2.000"), limit_price=Decimal("10.0"))
    market.require_executable(buy)
    with pytest.raises(ValueError, match="native_quote_depth_insufficient"):
        market.require_executable(replace(buy, side=Side.SELL, limit_price=Decimal("9.0")))
    with pytest.raises(ValueError, match="native_minimum_notional"):
        market.require_executable(replace(buy, quantity=Decimal("0.100")))
    with pytest.raises(ValueError, match="native_limit_outside_quote"):
        market.require_executable(replace(buy, limit_price=Decimal("9.9")))


def test_pinned_nautilus_bybit_node_builds_without_starting_network() -> None:
    loop = asyncio.new_event_loop()
    node = None
    try:
        node, strategy = build_testnet_node(
            BybitAccountBinding("fixture", "1234"),
            BybitCredentialMaterial("synthetic-native-key", "synthetic-native-secret"),
            ("BTCUSDT",),
            loop=loop,
        )
        assert node.is_built()
        assert not strategy.is_running
        assert strategy.acceptance_latency_ms is None
        sockets = NativeTestnetRuntime(node, strategy)._bybit_sockets()
        assert len(sockets) == 3 and all(socket.is_closed() for socket in sockets)
        with pytest.raises(RuntimeError, match="native_strategy_unavailable"):
            strategy.prepare(_record(_command()), 1)
        instrument = _instrument(qualified=True)
        node.cache.add_instrument(instrument)
        client_id = ClientOrderId(_record(_command()).native_client_order_id)
        venue_id = VenueOrderId("fixture-open-order")
        report = OrderStatusReport(
            account_id=AccountId("BYBIT-001"),
            instrument_id=instrument.id,
            client_order_id=client_id,
            venue_order_id=venue_id,
            order_side=OrderSide.BUY,
            order_type=NativeOrderType.LIMIT,
            time_in_force=TimeInForce.GTC,
            order_status=OrderStatus.ACCEPTED,
            price=Price.from_str("60000.0"),
            quantity=Quantity.from_str("0.010"),
            filled_qty=Quantity.from_str("0.000"),
            report_id=UUID4(),
            ts_accepted=1,
            ts_last=1,
            ts_init=1,
        )
        assert node.kernel.exec_engine.reconcile_execution_report(report)
        recovered = node.cache.order(client_id)
        assert recovered is not None
        assert recovered.strategy_id == strategy.id and recovered.venue_order_id == venue_id
        assert recovered.status == OrderStatus.ACCEPTED
    finally:
        _dispose_node(node, loop)


def test_native_mainnet_factory_requires_its_own_environment_and_builds_without_connections() -> None:
    loop = asyncio.new_event_loop()
    node = None
    try:
        profile = ProfileBinding("fixture", "1234", None, "mainnet", "linear", BybitRestEndpoint.MAINNET.value)
        material = BybitCredentialMaterial("synthetic-native-key", "synthetic-native-secret")
        with pytest.raises(ValueError, match="Mainnet account binding"):
            build_mainnet_node(replace(profile, environment="testnet"), material, ("BTCUSDT",), loop=loop)
        node, strategy = build_mainnet_node(profile, material, ("BTCUSDT",), loop=loop)
        runtime = NativeBybitRuntime(node, strategy)
        sockets = runtime._bybit_sockets()
        assert runtime.environment is Environment.MAINNET
        assert node.is_built() and not strategy.is_running
        assert len(sockets) == 3 and all(socket.is_closed() for socket in sockets)
    finally:
        _dispose_node(node, loop)


def test_native_testnet_strategy_routes_order_and_measures_native_acceptance_in_sandbox() -> None:
    loop = asyncio.new_event_loop()
    instrument = _instrument(qualified=True)
    strategy = NativeTestnetStrategy(loop)
    node = TradingNode(
        TradingNodeConfig(
            trader_id=TraderId("TESTNET-001"),
            logging=LoggingConfig(log_level="OFF"),
            exec_engine=LiveExecEngineConfig(reconciliation=False, inflight_check_interval_ms=0),
            exec_clients={
                "BYBIT": SandboxExecutionClientConfig(
                    venue="BYBIT", starting_balances=["100000 USDT"], base_currency="USDT", book_type="L1_MBP"
                )
            },
            timeout_post_stop=0.01,
        ),
        loop=loop,
    )

    async def scenario() -> None:
        running = asyncio.create_task(node.run_async())
        try:
            async with asyncio.timeout(5):
                while not strategy.is_running:
                    await asyncio.sleep(0.01)
                now = time_ns()
                command = _command(limit_price=Decimal("60001.0"))
                record = replace(_record(command), state=CommandState.DISPATCHING)
                with pytest.raises(ValueError, match="native_quote_unavailable"):
                    strategy.prepare(record, now)
                quote = QuoteTick(
                    instrument.id,
                    Price.from_str("59999.0"),
                    Price.from_str("60001.0"),
                    Quantity.from_str("1.000"),
                    Quantity.from_str("1.000"),
                    now,
                    now,
                )
                node.cache.add_quote_tick(quote)
                with pytest.raises(ValueError, match="native_funding_unavailable"):
                    strategy.prepare(record, now)
                node.cache.add_funding_rate(
                    FundingRateUpdate(instrument.id, Decimal("0.0001"), now, now, next_funding_ns=now + 10_000_000_000)
                )
                with pytest.raises(ValueError, match="native_mark_unavailable"):
                    strategy.stress_market("BTCUSDT", now)
                node.cache.add_mark_price(MarkPriceUpdate(instrument.id, Price.from_str("60000.0"), now, now))
                marked = strategy.stress_market("BTCUSDT", now)
                assert marked.mark == Decimal("60000.0") and marked.mark_observed_at_ns == now
                node.kernel.msgbus.publish(f"data.quotes.{instrument.id.venue}.{instrument.id.symbol}", quote)
                await asyncio.sleep(0)
                native = strategy.prepare(record, now)
                assert native.client_order_id.value == record.native_client_order_id
                assert strategy.acceptance_latency_ms is None
                strategy.send(native)
                while strategy.acceptance_latency_ms is None:
                    await asyncio.sleep(0.01)
                assert strategy.acceptance_latency_ms > 0
                known = node.cache.order(native.client_order_id)
                assert known is not None and known.venue_order_id is not None
        finally:
            await node.stop_async()
            await asyncio.wait_for(running, 5)

    try:
        node.cache.add_instrument(instrument)
        node.trader.add_strategy(strategy)
        node.add_exec_client_factory("BYBIT", SandboxLiveExecClientFactory)
        node.build()
        loop.run_until_complete(scenario())
    finally:
        _dispose_node(node, loop)


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("kind", [OrderType.STOP_LIMIT, OrderType.LIMIT_IF_TOUCHED])
@pytest.mark.parametrize("environment", [Environment.TESTNET, Environment.MAINNET])
def test_pinned_bybit_conditional_wire_uses_reviewed_last_price(
    side: Side, kind: OrderType, environment: Literal[Environment.TESTNET, Environment.MAINNET]
) -> None:
    command = replace(
        _command(),
        environment=environment,
        side=side,
        order_type=kind,
        reduce_only=True,
        expected_position_quantity=Decimal("0.020"),
        trigger_price=Decimal(60001),
    )
    order = map_bybit_order(
        _record(command),
        _instrument(qualified=True),
        TraderId("TEST-001"),
        StrategyId("Strategy-001"),
        environment=environment,
        ts_init_ns=1,
    )
    assert isinstance(order, (StopLimitOrder, LimitIfTouchedOrder))
    native = pyo3.BybitEnvironment.TESTNET if environment is Environment.TESTNET else pyo3.BybitEnvironment.MAINNET
    client = pyo3.BybitWebSocketClient.new_public(pyo3.BybitProductType.LINEAR, native)
    # The pinned Python bridge omits trigger_type in the single-order request.
    params = client.build_place_order_params(
        pyo3.BybitProductType.LINEAR,
        pyo3.InstrumentId.from_str(order.instrument_id.value),
        pyo3.ClientOrderId(order.client_order_id.value),
        pyo3.OrderSide.BUY if side is Side.BUY else pyo3.OrderSide.SELL,
        pyo3.OrderType.STOP_LIMIT if isinstance(order, StopLimitOrder) else pyo3.OrderType.LIMIT_IF_TOUCHED,
        pyo3.Quantity.from_str(str(order.quantity)),
        time_in_force=pyo3.TimeInForce.GTC,
        price=pyo3.Price.from_str(str(order.price)),
        trigger_price=pyo3.Price.from_str(str(order.trigger_price)),
        reduce_only=order.is_reduce_only,
        position_idx=pyo3.BybitPositionIdx.ONE_WAY,
    )
    assert params.order_link_id == order.client_order_id.value
    assert params.reduce_only is True and params.trigger_price is not None
    assert Decimal(params.trigger_price) == command.trigger_price
    assert str(params.trigger_by) == "LastPrice"
    assert params.trigger_direction == (1 if command.trigger_direction == "rise" else 2)
