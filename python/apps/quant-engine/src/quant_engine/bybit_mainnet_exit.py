"""Run one approved Mainnet position exit while the account remains protected."""

import asyncio
from collections.abc import Callable
from dataclasses import asdict
from time import time_ns
from typing import Protocol

from nautilus_trader.model.enums import OrderSide, TimeInForce, TriggerType
from nautilus_trader.model.orders import LimitIfTouchedOrder, LimitOrder, StopLimitOrder
from quant_data.commands import CommandRecord, InvalidTransition, OrderCommand, OrderType, RiskCode, Side, fingerprint
from quant_data.mainnet_position_exit import MainnetExitPermit, MainnetPositionExit
from quant_data.native_admission_record import NativeRiskRecord
from quant_data.reconciliation_contracts import encode_reconciliation_json
from quant_execution.bybit_mainnet_preflight import BybitMainnetReconciliationReader
from quant_execution.bybit_order_mapper import NativeOrder
from quant_risk.position_exit import PositionExitLimits, evaluate_position_exit
from sqlalchemy.exc import SQLAlchemyError

from .bybit_mainnet_execution import MainnetNativeSink, _require_preflight
from .bybit_mainnet_policy import MainnetControlPolicy
from .bybit_position_exit_risk import ExitVenueInputs, exit_prices
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitAccountSession, order_intent


class MainnetExitRuntime(MainnetNativeSink, Protocol):
    def require_exit_position(self, command: OrderCommand) -> None: ...


def mainnet_exit_limits(policy: MainnetControlPolicy) -> PositionExitLimits:
    return PositionExitLimits(
        policy.limits.max_order_notional_usdt,
        policy.risk.max_slippage_fraction,
        policy.risk.max_spread_fraction,
        policy.risk.max_liquidity_participation,
    )


def exit_policy_digest(limits: PositionExitLimits) -> str:
    return fingerprint(
        encode_reconciliation_json(
            {name: str(value) for name, value in asdict(limits).items()}, "Mainnet exit risk policy"
        )
    )


class MainnetExitExecution:
    def __init__(
        self,
        session: BybitAccountSession,
        reader: BybitMainnetReconciliationReader,
        stream: BybitPrivateStream,
        store: MainnetPositionExit,
        limits: PositionExitLimits,
        symbols: tuple[str, ...],
    ) -> None:
        self._session = session
        self._reader = reader
        self._stream = stream
        self._store = store
        self._limits = limits
        self._symbols = symbols

    async def run(self, permit: MainnetExitPermit, native: MainnetExitRuntime, stopping: Callable[[], bool]) -> None:
        command = permit.preview.command
        if stopping() or self._store.existing(permit) is not None:
            return
        record_id: str | None = None
        attempted = False
        try:
            profile = self._session.binding()
            preflight = await asyncio.to_thread(self._reader.preflight, profile, self._symbols)
            _require_preflight(preflight, profile, self._symbols, time_ns(), protection_only=True)
            instrument = next((rule for rule in preflight.instrument_rules if rule.symbol == command.symbol), None)
            if instrument is None:
                raise InvalidTransition("Mainnet exit instrument absent")
            started = time_ns()
            fee = await asyncio.to_thread(self._reader.position_exit_fee, profile, command.symbol)
            risk = self._store.risk_input(permit)
            now = risk.observed_at_ns
            book = risk.book.reconciliation

            def live_ready(generation: int, _revision: int, expires_at_ns: int) -> bool:
                private = self._stream.health()
                health = native.health()
                return (
                    not stopping()
                    and private.healthy
                    and private.generation == generation
                    and private.queued_events == 0
                    and health.state == "connected"
                    and health.market_queue == 0
                    and health.execution_event_queue == 0
                    and time_ns() < expires_at_ns
                )

            if not live_ready(book.generation, book.revision, permit.expires_at_ns):
                return
            native.require_exit_position(command)
            market = native.stress_market(command.symbol, now)
            prices, deadline = exit_prices(command, book, market, ExitVenueInputs(instrument, fee, started))
            deadline = min(deadline, permit.expires_at_ns)
            if deadline <= now or command.limit_price is None:
                return
            reasons = evaluate_position_exit(
                order_intent(command), prices, self._limits, trigger_price=command.trigger_price
            )
            context: dict[str, object] = {
                "book": risk.book.version,
                "symbol": command.symbol,
                "prices": {key: str(value) for key, value in asdict(prices).items()},
            }
            if command.trigger_price is not None:
                context["condition"] = {
                    "command": command.canonical(),
                    "last_trade": str(market.last_trade_price),
                    "last_trade_observed_at_ns": market.last_trade_observed_at_ns,
                }
            record = self._store.claim(
                permit,
                risk,
                NativeRiskRecord(
                    not reasons,
                    RiskCode.APPROVED if not reasons else RiskCode.LIMIT,
                    risk.book.version,
                    exit_policy_digest(self._limits),
                    fingerprint(encode_reconciliation_json(context, "Mainnet exit execution risk")),
                    now,
                    deadline,
                    max(prices.ask, prices.mark, command.limit_price, command.trigger_price or command.limit_price),
                ),
            )
            if reasons:
                return
            record_id = record.id
            order = native.prepare(record, time_ns())
            _require_prepared_exit(record, order)

            def enqueue() -> None:
                nonlocal attempted
                native.require_exit_position(command)
                self._session.require_owner()
                attempted = True
                native.send(order)

            with self._session.execution_window():
                self._store.handoff(permit, record.id, live_ready, enqueue)
        except (TypeError, ValueError, RuntimeError, SQLAlchemyError):
            if record_id is not None and not attempted:
                self._store.discard_unsent(record_id)


def _require_prepared_exit(record: CommandRecord, order: NativeOrder) -> None:
    command = record.command
    if (
        not isinstance(order, (LimitOrder, StopLimitOrder, LimitIfTouchedOrder))
        or not order.is_reduce_only
        or order.is_post_only
        or order.side is not (OrderSide.SELL if command.side is Side.SELL else OrderSide.BUY)
        or order.instrument_id.value != f"{command.symbol}-LINEAR.BYBIT"
        or order.client_order_id.value != record.native_client_order_id
        or order.quantity.as_decimal() != command.quantity
        or order.price.as_decimal() != command.limit_price
    ):
        raise InvalidTransition("Mainnet native exit order identity differs")
    if command.trigger_price is None:
        if not isinstance(order, LimitOrder) or order.time_in_force is not TimeInForce.IOC:
            raise InvalidTransition("Mainnet native immediate exit terms differ")
        return
    if (
        not isinstance(order, (StopLimitOrder, LimitIfTouchedOrder))
        or isinstance(order, StopLimitOrder) != (command.order_type is OrderType.STOP_LIMIT)
        or order.time_in_force is not TimeInForce.GTC
        or order.trigger_type is not TriggerType.LAST_PRICE
        or order.trigger_price.as_decimal() != command.trigger_price
    ):
        raise InvalidTransition("Mainnet native conditional exit terms differ")
