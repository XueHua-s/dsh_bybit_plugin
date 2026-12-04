"""One native margin account and one lifecycle for an offline two-leg spread."""

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from math import isfinite
from typing import Literal

from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig
from nautilus_trader.model.currencies import USDT
from nautilus_trader.model.data import QuoteTick
from nautilus_trader.model.enums import AccountType, BookType, OmsType, OrderSide, TimeInForce
from nautilus_trader.model.events import OrderFilled
from nautilus_trader.model.identifiers import ClientOrderId, InstrumentId, TraderId, Venue
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.model.orders import Order
from nautilus_trader.trading.strategy import Strategy

from .fixtures import initial_book, make_instrument, make_quotes
from .models import InstrumentSpec, Quote

_ZERO = Decimal(0)
_Leg = Literal[0, 1]
_LEGS: tuple[_Leg, _Leg] = (0, 1)
_Purpose = Literal["entry", "exit", "imbalance"]
_Phase = Literal["flat", "opening", "open", "closing", "recovering"]


@dataclass(frozen=True, slots=True)
class PairLeg:
    quote: Quote
    mark: Decimal
    funding_rate: Decimal = _ZERO


@dataclass(frozen=True, slots=True)
class PairStep:
    legs: tuple[PairLeg, PairLeg]
    score: float | None

    @property
    def timestamp_ns(self) -> int:
        return self.legs[0].quote.timestamp_ns


@dataclass(frozen=True, slots=True)
class PairLimits:
    initial_cash: Decimal
    exposure_fraction: Decimal
    entry_z: float
    exit_z: float
    stop_z: float
    max_holding_bars: int


@dataclass(frozen=True, slots=True)
class PairOrder:
    group: int
    symbol: str
    purpose: _Purpose
    timestamp_ns: int
    side: str
    price: Decimal
    requested: Decimal
    filled: Decimal
    status: str


@dataclass(frozen=True, slots=True)
class PairFill:
    group: int
    symbol: str
    purpose: _Purpose
    timestamp_ns: int
    side: str
    quantity: Decimal
    price: Decimal
    commission: Decimal


@dataclass(frozen=True, slots=True)
class PairMark:
    timestamp_ns: int
    group: int | None
    phase: _Phase
    score: float | None
    equity: Decimal
    cash: Decimal
    quantities: tuple[Decimal, Decimal]
    prices: tuple[Decimal, Decimal]
    funding_cost: tuple[Decimal, Decimal]
    gross_notional: Decimal
    hedge_residual_usdt: Decimal


@dataclass(frozen=True, slots=True)
class PairReplay:
    orders: tuple[PairOrder, ...]
    fills: tuple[PairFill, ...]
    marks: tuple[PairMark, ...]


@dataclass(slots=True)
class _Group:
    number: int
    started: int
    direction: int
    requested: tuple[Decimal, Decimal]
    phase: _Phase = "opening"


@dataclass(frozen=True, slots=True)
class _Intent:
    group: int
    leg: _Leg
    purpose: _Purpose
    timestamp_ns: int
    price: Decimal


def _lot_quantity(requested: Decimal, price: Decimal, spec: InstrumentSpec) -> Decimal:
    lot = spec.size_increment
    units = (min(requested, spec.max_quantity) / lot).to_integral_value(rounding=ROUND_DOWN)
    quantity = units * lot
    return quantity if quantity >= spec.min_quantity and quantity * price >= spec.min_notional else _ZERO


class _PairStrategy(Strategy):
    def __init__(
        self,
        instruments: tuple[CryptoPerpetual, CryptoPerpetual],
        specs: tuple[InstrumentSpec, InstrumentSpec],
        steps: tuple[PairStep, ...],
        limits: PairLimits,
        hedge: Decimal | None,
    ) -> None:
        super().__init__()
        self.instruments = instruments
        self.specs = specs
        self.steps = steps
        self.limits = limits
        self.hedge = hedge
        self.cash = limits.initial_cash
        self.positions = [_ZERO, _ZERO]
        self.index = -1
        self.visible: set[_Leg] = set()
        self.funding = (_ZERO, _ZERO)
        self.previous_direction = 0
        self.groups = 0
        self.group: _Group | None = None
        self.orders: list[tuple[_Intent, Order]] = []
        self.intents: dict[ClientOrderId, _Intent] = {}
        self.fills: list[PairFill] = []
        self.marks: list[PairMark] = []
        self.legs: dict[InstrumentId, _Leg] = {instruments[0].id: _LEGS[0], instruments[1].id: _LEGS[1]}

    def on_start(self) -> None:
        for instrument in self.instruments:
            self.subscribe_quote_ticks(instrument.id)

    def on_quote_tick(self, tick: QuoteTick) -> None:
        upcoming = self.steps[self.index + 1]
        leg = self.legs[tick.instrument_id]
        if tick.ts_event != upcoming.timestamp_ns or leg in self.visible:
            raise RuntimeError("pair_replay_unpaired_native_observation")
        self.visible.add(leg)
        if len(self.visible) != len(_LEGS):
            return
        self.visible.clear()
        if self.index >= 0:
            self._mark(self.steps[self.index])
        self.index += 1
        dependent, hedge = upcoming.legs
        self.funding = (
            self.positions[0] * dependent.mark * dependent.funding_rate,
            self.positions[1] * hedge.mark * hedge.funding_rate,
        )
        self.cash -= sum(self.funding)
        if self.index < len(self.steps) - 1:
            self._decide(upcoming)

    def _direction(self, score: float | None) -> int:
        if score is None or not self.limits.entry_z <= abs(score) < self.limits.stop_z:
            return 0
        return -1 if score > 0 else 1

    def _decide(self, step: PairStep) -> None:
        score, direction = step.score, self._direction(step.score)
        new_entry = direction != 0 and direction != self.previous_direction
        self.previous_direction = direction
        group = self.group
        if group is None:
            if new_entry:
                self._open(step, direction)
            return
        if group.phase == "open" and (
            score is None
            or score * group.direction >= -self.limits.exit_z
            or abs(score) >= self.limits.stop_z
            or self.index - group.started >= self.limits.max_holding_bars
            or self._equity(step) <= 0
        ):
            group.phase = "closing"
        if group.phase in {"closing", "recovering"}:
            self._close(step, group)

    def _open(self, step: PairStep, direction: int) -> None:
        equity = self._equity(step)
        hedge = self.hedge
        if hedge is None or equity <= 0:
            return
        buy_dependent = direction == 1
        dep_price = step.legs[0].quote.ask if buy_dependent else step.legs[0].quote.bid
        hedge_price = step.legs[1].quote.bid if buy_dependent else step.legs[1].quote.ask
        dep, control = self.specs
        unit_cost = (1 + dep.taker_fee) + hedge * (1 + control.taker_fee)
        base_budget = min(
            equity * self.limits.exposure_fraction / unit_cost,
            dep.max_quantity * dep_price,
            control.max_quantity * hedge_price / hedge,
        )
        dependent_qty = _lot_quantity(base_budget / dep_price, dep_price, dep)
        hedge_qty = _lot_quantity(base_budget * hedge / hedge_price, hedge_price, control)
        if not dependent_qty or not hedge_qty:
            return
        self.groups += 1
        self.group = _Group(self.groups, self.index, direction, (dependent_qty, hedge_qty))
        self._submit(step, self.group, 0, buy_dependent, dep_price, dependent_qty, "entry")
        self._submit(step, self.group, 1, not buy_dependent, hedge_price, hedge_qty, "entry")

    def _close(self, step: PairStep, group: _Group) -> None:
        purpose = "imbalance" if group.phase == "recovering" else "exit"
        for index in _LEGS:
            position, quote = self.positions[index], step.legs[index].quote
            price = quote.ask if position < 0 else quote.bid
            quantity = _lot_quantity(abs(position), price, self.specs[index])
            if quantity and quote.size:
                self._submit(step, group, index, position < 0, price, quantity, purpose)

    def _submit(
        self,
        step: PairStep,
        group: _Group,
        index: _Leg,
        buy: bool,
        price: Decimal,
        quantity: Decimal,
        purpose: _Purpose,
    ) -> None:
        instrument = self.instruments[index]
        order = self.order_factory.limit(
            instrument.id,
            OrderSide.BUY if buy else OrderSide.SELL,
            Quantity(quantity, instrument.size_precision),
            Price(price, instrument.price_precision),
            time_in_force=TimeInForce.IOC,
            reduce_only=purpose != "entry",
        )
        intent = _Intent(group.number, index, purpose, step.timestamp_ns, price)
        self.intents[order.client_order_id] = intent
        self.orders.append((intent, order))
        self.submit_order(order)

    def on_order_filled(self, event: OrderFilled) -> None:
        intent = self.intents[event.client_order_id]
        if (
            event.ts_event != intent.timestamp_ns
            or event.commission.currency != USDT
            or event.instrument_id != self.instruments[intent.leg].id
        ):
            raise RuntimeError("pair_replay_fill_scope_invalid")
        quantity, price, fee = event.last_qty.as_decimal(), event.last_px.as_decimal(), event.commission.as_decimal()
        signed = quantity if event.order_side == OrderSide.BUY else -quantity
        self.positions[intent.leg] += signed
        self.cash -= signed * price + fee
        self.fills.append(
            PairFill(
                intent.group,
                self.specs[intent.leg].symbol,
                intent.purpose,
                event.ts_event,
                event.order_side.name,
                quantity,
                price,
                fee,
            )
        )

    def _equity(self, step: PairStep) -> Decimal:
        return self.cash + sum(
            (position * leg.mark for position, leg in zip(self.positions, step.legs, strict=True)), _ZERO
        )

    def _balanced(self, group: _Group) -> bool:
        a, b = self.positions
        da, db = group.requested
        if a * group.direction <= 0 or b * group.direction >= 0:
            return False
        difference = abs(abs(a) * db - abs(b) * da)
        tolerance = max(self.specs[0].size_increment * db, self.specs[1].size_increment * da)
        return difference <= tolerance

    def _mark(self, step: PairStep) -> None:
        group = self.group
        if group is not None:
            if not any(self.positions):
                self.group = None
            elif group.phase == "opening":
                group.phase = "open" if self._balanced(group) else "recovering"
            elif group.phase == "closing" and not self._balanced(group):
                group.phase = "recovering"
        a, b = self.positions
        p, q = step.legs[0].mark, step.legs[1].mark
        residual = abs(a * p * (self.hedge or _ZERO) + b * q)
        self.marks.append(
            PairMark(
                step.timestamp_ns,
                None if group is None else group.number,
                "flat" if self.group is None else self.group.phase,
                step.score,
                self._equity(step),
                self.cash,
                (a, b),
                (p, q),
                self.funding,
                abs(a * p) + abs(b * q),
                residual,
            )
        )

    def on_stop(self) -> None:
        if self.index >= 0:
            self._mark(self.steps[self.index])
        for instrument in self.instruments:
            self.unsubscribe_quote_ticks(instrument.id)


def _validate(
    specs: tuple[InstrumentSpec, InstrumentSpec],
    steps: tuple[PairStep, ...],
    limits: PairLimits,
    hedge: Decimal | None,
) -> None:
    if (
        specs[0].symbol == specs[1].symbol
        or not 3 <= len(steps) <= 4096
        or not limits.initial_cash.is_finite()
        or limits.initial_cash <= 0
        or not limits.exposure_fraction.is_finite()
        or not 0 < limits.exposure_fraction <= 1
        or not 0 <= limits.exit_z < limits.entry_z < limits.stop_z < 100
        or not 1 <= limits.max_holding_bars <= 1024
        or (hedge is not None and (not hedge.is_finite() or not Decimal("0.05") <= hedge <= 20))
        or steps[-1].score is not None
    ):
        raise ValueError("pair_replay_bounds_invalid")
    for step in steps:
        if step.score is not None and (hedge is None or not isfinite(step.score)):
            raise ValueError("pair_replay_score_invalid")
        for leg in step.legs:
            if (
                leg.quote.timestamp_ns != step.timestamp_ns
                or not leg.mark.is_finite()
                or not leg.quote.bid <= leg.mark <= leg.quote.ask
                or not leg.funding_rate.is_finite()
                or abs(leg.funding_rate) > Decimal("0.1")
            ):
                raise ValueError("pair_replay_quote_or_funding_invalid")


def replay_pair(
    specs: tuple[InstrumentSpec, InstrumentSpec],
    steps: tuple[PairStep, ...],
    limits: PairLimits,
    hedge: Decimal | None,
) -> PairReplay:
    """Submit only native IOC orders in a finite simulation, keeping imbalances in evidence."""
    _validate(specs, steps, limits, hedge)
    instruments = make_instrument(specs[0]), make_instrument(specs[1])
    trader = _PairStrategy(instruments, specs, steps, limits, hedge)
    engine = BacktestEngine(
        BacktestEngineConfig(
            trader_id=TraderId("PAIRS-001"),
            logging=LoggingConfig(bypass_logging=True),
            run_analysis=False,
        )
    )
    try:
        engine.add_venue(
            venue=Venue("SIM"),
            oms_type=OmsType.NETTING,
            account_type=AccountType.MARGIN,
            base_currency=USDT,
            starting_balances=[Money(limits.initial_cash, USDT)],
            default_leverage=Decimal(1),
            book_type=BookType.L2_MBP,
            liquidity_consumption=True,
        )
        for index, instrument in zip(_LEGS, instruments, strict=True):
            quotes = tuple(step.legs[index].quote for step in steps)
            engine.add_instrument(instrument)
            engine.add_data([initial_book(instrument, quote) for quote in quotes])
            engine.add_data(make_quotes(instrument, quotes, allow_empty_book=True))
        engine.add_strategy(trader)
        engine.run()
        if engine.cache.orders_open() or len(trader.marks) != len(steps) or trader.visible:
            raise RuntimeError("pair_replay_native_incomplete")
        orders = tuple(
            PairOrder(
                intent.group,
                specs[intent.leg].symbol,
                intent.purpose,
                intent.timestamp_ns,
                order.side.name,
                intent.price,
                order.quantity.as_decimal(),
                order.filled_qty.as_decimal(),
                order.status.name,
            )
            for intent, order in trader.orders
        )
        return PairReplay(orders, tuple(trader.fills), tuple(trader.marks))
    finally:
        engine.dispose()
