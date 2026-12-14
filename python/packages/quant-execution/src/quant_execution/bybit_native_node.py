"""Native Bybit node construction and owner-loop order submission."""

from __future__ import annotations

import asyncio
import re
from concurrent.futures import Executor
from dataclasses import dataclass
from time import monotonic_ns
from types import CoroutineType
from typing import Literal

from msgspec.structs import replace
from nautilus_trader.adapters.bybit.data import BybitDataClient
from nautilus_trader.adapters.bybit.execution import BybitExecutionClient
from nautilus_trader.adapters.bybit.factories import BybitLiveDataClientFactory, BybitLiveExecClientFactory
from nautilus_trader.common.executor import ActorExecutor
from nautilus_trader.config import (
    InstrumentProviderConfig,
    LiveExecEngineConfig,
    LoggingConfig,
    StrategyConfig,
    TradingNodeConfig,
)
from nautilus_trader.core.nautilus_pyo3 import BybitWebSocketClient
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.enums import OrderSide, OrderStatus, TriggerType
from nautilus_trader.model.events import OrderAccepted, OrderEvent
from nautilus_trader.model.identifiers import ClientId, ClientOrderId, InstrumentId, TraderId
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.orders import LimitIfTouchedOrder, LimitOrder, Order, StopLimitOrder
from nautilus_trader.trading.strategy import Strategy
from quant_data.commands import CommandRecord, Environment, OrderCommand, OrderType, Side
from quant_data.native_cancel import NativeCancelTarget

from .bybit_account import (
    BybitAccountBinding,
    BybitCredentialMaterial,
    NativeBybitConfigs,
    build_demo_linear_configs,
    build_mainnet_linear_configs,
    build_testnet_linear_configs,
)
from .bybit_demo_execution import DemoExecutionClientFactory
from .bybit_native_market import NativeMarketEvidence, NativeStressMarket, project_market, project_stress_market
from .bybit_order_mapper import NativeOrder, map_bybit_order
from .bybit_preflight import ProfileBinding
from .bybit_testnet_execution import TestnetExecutionClientFactory

_BYBIT = ClientId("BYBIT")


def _instrument_id(symbol: str) -> InstrumentId:
    if re.fullmatch(r"[A-Z0-9]{1,24}USDT", symbol) is None:
        raise ValueError("invalid Bybit linear symbol")
    return InstrumentId.from_str(f"{symbol}-LINEAR.BYBIT")


class NativeBybitStrategy(Strategy):
    """Owner-loop submission and one local-to-native acceptance measurement."""

    def __init__(self, loop: asyncio.AbstractEventLoop, instruments: frozenset[InstrumentId] = frozenset()) -> None:
        super().__init__(
            StrategyConfig(use_uuid_client_order_ids=True, external_order_claims=sorted(instruments, key=str))
        )
        self._owner_loop = loop
        self._instruments = instruments
        self._awaiting: dict[str, int] = {}
        self.acceptance_latency_ms: float | None = None

    environment: Literal[Environment.DEMO, Environment.TESTNET, Environment.MAINNET]

    def on_start(self) -> None:
        for instrument in sorted(self._instruments, key=str):
            if not isinstance(self.cache.instrument(instrument), CryptoPerpetual):
                raise TypeError("native_instrument_unavailable")
            self.subscribe_quote_ticks(instrument)
            self.subscribe_funding_rates(instrument)
            self.subscribe_mark_prices(instrument)
            self.subscribe_trade_ticks(instrument)

    def prepare(self, record: CommandRecord, now_ns: int) -> NativeOrder:
        self._require_owner()
        instrument = self._instrument(record.command.symbol)
        if record.command.exit_mode is not None:
            self.require_exit_position(record.command)
        if record.command.trigger_price is None:
            self._market(instrument, now_ns).require_executable(record.command)
        else:
            self.stress_market(record.command.symbol, now_ns).require_exit_executable(record.command)
        return map_bybit_order(
            record, instrument, self.trader_id, self.id, environment=self.environment, ts_init_ns=now_ns
        )

    def require_exit_position(self, command: OrderCommand) -> None:
        self._require_owner()
        instrument = self._instrument(command.symbol)
        positions = self.cache.positions_open(instrument_id=instrument.id)
        expected = command.expected_position_quantity
        if expected is None or len(positions) != 1:
            raise RuntimeError("native_exit_position_unavailable")
        position = positions[0]
        direction_matches = position.is_long if command.side is Side.SELL else position.is_short
        if not direction_matches or position.quantity.as_decimal() != expected:
            raise RuntimeError("native_exit_position_mismatch")

    def require_flat(self, symbol: str) -> None:
        self._require_owner()
        if self.cache.positions_open(instrument_id=self._instrument(symbol).id):
            raise RuntimeError("native_reversal_position_not_flat")

    def market(self, symbol: str, now_ns: int) -> NativeMarketEvidence:
        self._require_owner()
        return self._market(self._instrument(symbol), now_ns)

    def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket:
        self._require_owner()
        instrument = self._instrument(symbol)
        return project_stress_market(
            self._market(instrument, now_ns),
            instrument.id,
            self.cache.mark_price(instrument.id),
            now_ns,
            last_trade=self.cache.trade_tick(instrument.id),
        )

    def _instrument(self, symbol: str) -> CryptoPerpetual:
        instrument_id = _instrument_id(symbol)
        if self._instruments and instrument_id not in self._instruments:
            raise ValueError("native_instrument_outside_scope")
        instrument = self.cache.instrument(instrument_id)
        if not isinstance(instrument, CryptoPerpetual):
            raise TypeError("native_instrument_unavailable")
        return instrument

    def _market(self, instrument: CryptoPerpetual, now_ns: int) -> NativeMarketEvidence:
        return project_market(
            instrument, self.cache.quote_tick(instrument.id), self.cache.funding_rate(instrument.id), now_ns
        )

    def send(self, order: NativeOrder) -> None:
        self._require_owner()
        if len(self._awaiting) >= 1024:
            raise RuntimeError("native_strategy_unavailable")
        client_id = order.client_order_id.value
        self._awaiting[client_id] = monotonic_ns()
        try:
            self.submit_order(order)
        except BaseException:
            self._awaiting.pop(client_id, None)
            raise

    def verify_cancel(self, target: NativeCancelTarget) -> Order:
        self._require_owner()
        record = target.command
        instrument = self._instrument(record.command.symbol)
        order = self.cache.order(ClientOrderId(record.native_client_order_id))
        side = OrderSide.BUY if record.command.side is Side.BUY else OrderSide.SELL
        statuses = (OrderStatus.ACCEPTED, OrderStatus.PARTIALLY_FILLED)
        if record.command.trigger_price is not None:
            statuses = (*statuses, OrderStatus.TRIGGERED)
        if (
            order is None
            or order.strategy_id != self.id
            or order.instrument_id != instrument.id
            or order.venue_order_id is None
            or order.venue_order_id.value != target.venue_order_id
            or order.status not in statuses
            or order.side != side
            or order.quantity.as_decimal() != record.command.quantity
            or order.filled_qty.as_decimal() != record.cumulative_filled
        ):
            raise RuntimeError("native_cancel_cache_mismatch")
        trigger = record.command.trigger_price
        if trigger is not None:
            expected = StopLimitOrder if record.command.order_type is OrderType.STOP_LIMIT else LimitIfTouchedOrder
            if (
                not order.is_reduce_only
                or not isinstance(order, (StopLimitOrder, LimitIfTouchedOrder, LimitOrder))
                or order.price.as_decimal() != record.command.limit_price
            ):
                raise RuntimeError("native_cancel_cache_mismatch")
            if isinstance(order, (StopLimitOrder, LimitIfTouchedOrder)):
                if (
                    not isinstance(order, expected)
                    or order.trigger_type != TriggerType.LAST_PRICE
                    or order.trigger_price.as_decimal() != trigger
                ):
                    raise RuntimeError("native_cancel_cache_mismatch")
            elif target.awaiting_trigger:
                raise RuntimeError("native_cancel_cache_mismatch")
        return order

    def cancel(self, target: NativeCancelTarget) -> None:
        self.cancel_order(self.verify_cancel(target), client_id=_BYBIT)

    def _require_owner(self) -> None:
        if not self.is_running or asyncio.get_running_loop() is not self._owner_loop:
            raise RuntimeError("native_strategy_unavailable")

    def on_order_event(self, event: OrderEvent) -> None:
        client_id = event.client_order_id.value
        if isinstance(event, OrderAccepted) and event.venue_order_id is not None:
            started = self._awaiting.pop(client_id, None)
            if started is not None:
                self.acceptance_latency_ms = (monotonic_ns() - started) / 1_000_000
        elif type(event).__name__ in {"OrderDenied", "OrderRejected", "OrderCanceled", "OrderExpired", "OrderFilled"}:
            self._awaiting.pop(client_id, None)


class NativeTestnetStrategy(NativeBybitStrategy):
    environment = Environment.TESTNET


class NativeMainnetStrategy(NativeBybitStrategy):
    environment = Environment.MAINNET


class NativeDemoStrategy(NativeBybitStrategy):
    environment = Environment.DEMO


def build_demo_node(
    binding: ProfileBinding,
    credentials: BybitCredentialMaterial,
    symbols: tuple[str, ...],
    *,
    loop: asyncio.AbstractEventLoop,
) -> tuple[TradingNode, NativeDemoStrategy]:
    instruments = _native_instruments(symbols)
    strategy = NativeDemoStrategy(loop, instruments)
    return _build_node(build_demo_linear_configs(binding, credentials), strategy, instruments, loop), strategy


def build_testnet_node(
    binding: BybitAccountBinding,
    credentials: BybitCredentialMaterial,
    symbols: tuple[str, ...],
    *,
    loop: asyncio.AbstractEventLoop,
) -> tuple[TradingNode, NativeTestnetStrategy]:
    """Build without connecting; the dedicated owner manages the loop and its tasks."""
    instruments = _native_instruments(symbols)
    strategy = NativeTestnetStrategy(loop, instruments)
    node = _build_node(build_testnet_linear_configs(binding, credentials), strategy, instruments, loop)
    return node, strategy


def build_mainnet_node(
    binding: ProfileBinding,
    credentials: BybitCredentialMaterial,
    symbols: tuple[str, ...],
    *,
    loop: asyncio.AbstractEventLoop,
    proxy_url: str | None = None,
) -> tuple[TradingNode, NativeMainnetStrategy]:
    """Construct an inert, explicit Mainnet node for the protected owner."""
    instruments = _native_instruments(symbols)
    strategy = NativeMainnetStrategy(loop, instruments)
    configs = build_mainnet_linear_configs(binding, credentials, proxy_url=proxy_url)
    node = _build_node(configs, strategy, instruments, loop)
    return node, strategy


def _native_instruments(symbols: tuple[str, ...]) -> frozenset[InstrumentId]:
    instruments = frozenset(_instrument_id(symbol) for symbol in symbols)
    if not instruments or len(instruments) > 32 or len(instruments) != len(symbols):
        raise ValueError("invalid Bybit instrument scope")
    return instruments


def _build_node(
    configs: NativeBybitConfigs,
    strategy: NativeBybitStrategy,
    instruments: frozenset[InstrumentId],
    loop: asyncio.AbstractEventLoop,
) -> TradingNode:
    catalog = InstrumentProviderConfig(load_ids=instruments)
    node = TradingNode(
        TradingNodeConfig(
            trader_id=TraderId(f"{strategy.environment.value.upper()}-001"),
            logging=LoggingConfig(log_level="OFF", log_components_only=True),
            timeout_connection=35.0,
            timeout_reconciliation=15.0,
            timeout_disconnection=5.0,
            timeout_post_stop=0.5,
            exec_engine=LiveExecEngineConfig(
                generate_missing_orders=False,
                reconciliation_instrument_ids=sorted(instruments, key=str),
            ),
            data_clients={"BYBIT": replace(configs.data, instrument_provider=catalog)},
            exec_clients={
                "BYBIT": replace(
                    configs.execution,
                    instrument_provider=catalog,
                    max_retries=0,
                    auto_repay_spot_borrows=False,
                )
            },
        ),
        loop=loop,
    )
    node.trader.add_strategy(strategy)
    node.add_data_client_factory("BYBIT", BybitLiveDataClientFactory)
    factory = {
        Environment.DEMO: DemoExecutionClientFactory,
        Environment.MAINNET: BybitLiveExecClientFactory,
        Environment.TESTNET: TestnetExecutionClientFactory,
    }[strategy.environment]
    node.add_exec_client_factory("BYBIT", factory)
    node.build()
    return node


@dataclass(frozen=True)
class NativeNodeHealth:
    state: Literal["connecting", "connected", "failed"]
    reason: str | None
    market_queue: int
    execution_event_queue: int
    acceptance_latency_ms: float | None


async def _stop_kernel_actor_workers(executor: Executor | None) -> None:
    if executor is None:
        return
    workers = []
    for task in asyncio.all_tasks():
        coroutine = task.get_coro()
        if isinstance(coroutine, CoroutineType) and coroutine.cr_code is ActorExecutor._worker.__code__:
            frame = coroutine.cr_frame
            actor = None if frame is None else frame.f_locals.get("self")
            if isinstance(actor, ActorExecutor) and actor._executor is executor:
                workers.append(task)
                task.cancel()
    await asyncio.gather(*workers, return_exceptions=True)


class NativeBybitRuntime:
    """Manage a TradingNode on the dedicated process's existing event loop."""

    def __init__(self, node: TradingNode, strategy: NativeBybitStrategy, *, startup_timeout: float = 65.0) -> None:
        self._node = node
        self._strategy = strategy
        self._startup_timeout = startup_timeout
        self._started = 0.0
        self._task: asyncio.Task[None] | None = None
        self._connected = False
        self._failure: str | None = None

    @property
    def environment(self) -> Literal[Environment.DEMO, Environment.TESTNET, Environment.MAINNET]:
        return self._strategy.environment

    def start(self) -> None:
        if self._task is not None:
            raise RuntimeError("native_node_already_started")
        self._started = asyncio.get_running_loop().time()
        self._task = asyncio.create_task(
            self._node.run_async(), name=f"bybit-{self._strategy.environment.value}-native-node"
        )

    def health(self) -> NativeNodeHealth:
        task = self._task
        connected = task is not None and not task.done() and self._transport_connected()
        if self._failure is None:
            if task is not None and task.done():
                self._failure = "native_node_exited"
            elif not connected and self._connected:
                self._failure = "native_transport_lost"
            elif (
                not connected
                and task is not None
                and asyncio.get_running_loop().time() - self._started >= self._startup_timeout
            ):
                self._failure = "native_startup_timeout"
        self._connected |= connected
        return NativeNodeHealth(
            "failed" if self._failure else ("connected" if connected else "connecting"),
            self._failure,
            self._node.kernel.data_engine.data_qsize(),
            self._node.kernel.exec_engine.evt_qsize(),
            self._strategy.acceptance_latency_ms,
        )

    def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket:
        if self.health().state != "connected":
            raise RuntimeError("native_market_transport_unavailable")
        return self._strategy.stress_market(symbol, now_ns)

    def prepare(self, record: CommandRecord, now_ns: int) -> NativeOrder:
        if self.health().state != "connected":
            raise RuntimeError("native_order_transport_unavailable")
        return self._strategy.prepare(record, now_ns)

    def require_exit_position(self, command: OrderCommand) -> None:
        if self.health().state != "connected":
            raise RuntimeError("native_order_transport_unavailable")
        self._strategy.require_exit_position(command)

    def require_flat(self, symbol: str) -> None:
        if self.health().state != "connected":
            raise RuntimeError("native_order_transport_unavailable")
        self._strategy.require_flat(symbol)

    def send(self, order: NativeOrder) -> None:
        if self.health().state != "connected":
            raise RuntimeError("native_order_transport_unavailable")
        self._strategy.send(order)

    def verify_cancel(self, target: NativeCancelTarget) -> None:
        if self.health().state != "connected":
            raise RuntimeError("native_order_transport_unavailable")
        self._strategy.verify_cancel(target)

    def cancel(self, target: NativeCancelTarget) -> None:
        if self.health().state != "connected":
            raise RuntimeError("native_order_transport_unavailable")
        self._strategy.cancel(target)

    def _transport_connected(self) -> bool:
        # The pinned adapter's engine flags report initial connection. A socket
        # can be inactive during reconnect while those flags are still true.
        sockets = self._bybit_sockets()
        return self._strategy.is_running and bool(sockets) and all(socket.is_active() for socket in sockets)

    def _bybit_sockets(self) -> tuple[BybitWebSocketClient, ...]:
        data, execution = self._bybit_clients()
        if data is None or execution is None or not data._ws_clients:
            return ()
        sockets = (*data._ws_clients.values(), execution._ws_private_client)
        return sockets if self.environment is Environment.DEMO else (*sockets, execution._ws_trade_client)

    def _bybit_clients(self) -> tuple[BybitDataClient | None, BybitExecutionClient | None]:
        kernel = self._node.kernel
        data = kernel.data_engine._clients.get(_BYBIT)
        execution = kernel.exec_engine._clients.get(_BYBIT)
        return (
            data if isinstance(data, BybitDataClient) else None,
            execution if isinstance(execution, BybitExecutionClient) else None,
        )

    async def close(self) -> None:
        task = self._task
        try:
            async with asyncio.timeout(12):
                if task is not None and not self._strategy.is_running:
                    # Do not let delayed startup advance once teardown begins.
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    await asyncio.gather(
                        *(client.cancel_pending_tasks() for client in self._bybit_clients() if client is not None)
                    )
                if self._node.is_running():
                    await self._node.stop_async()
                if task is not None:
                    await asyncio.gather(task, return_exceptions=True)
                sockets = self._bybit_sockets()
                while any(not socket.is_closed() for socket in sockets):
                    await asyncio.sleep(0.05)
                kernel = self._node.kernel
                if not kernel.data_engine.check_disconnected() or not kernel.exec_engine.check_disconnected():
                    raise RuntimeError("native_disconnect_incomplete")
        finally:
            # TradingNode.dispose() owns and stops the event loop. The process
            # owns this loop and must finish the other resources on it first.
            kernel = self._node.kernel
            try:
                async with asyncio.timeout(2):
                    # Nautilus recreates its actor workers while stopping the trader.
                    await _stop_kernel_actor_workers(kernel.executor)
            finally:
                try:
                    kernel.dispose()
                finally:
                    if kernel.executor is not None:
                        kernel.executor.shutdown(wait=False, cancel_futures=True)


class NativeTestnetRuntime(NativeBybitRuntime):
    """The Testnet owner's compatibility boundary."""


def create_native_runtime(
    binding: BybitAccountBinding, credentials: BybitCredentialMaterial, symbols: tuple[str, ...]
) -> NativeTestnetRuntime:
    node, strategy = build_testnet_node(binding, credentials, symbols, loop=asyncio.get_running_loop())
    return NativeTestnetRuntime(node, strategy)


def create_demo_runtime(
    binding: ProfileBinding,
    credentials: BybitCredentialMaterial,
    symbols: tuple[str, ...],
) -> NativeBybitRuntime:
    node, strategy = build_demo_node(binding, credentials, symbols, loop=asyncio.get_running_loop())
    return NativeBybitRuntime(node, strategy)
