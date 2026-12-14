"""Finite L2 replay using modeled opening depth and actual Nautilus IOC events."""

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig
from nautilus_trader.model.currencies import USDT
from nautilus_trader.model.data import QuoteTick
from nautilus_trader.model.enums import AccountType, BookType, OmsType, OrderSide, TimeInForce
from nautilus_trader.model.events import OrderFilled
from nautilus_trader.model.identifiers import TraderId, Venue
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.model.orders import Order
from nautilus_trader.trading.strategy import Strategy

from .fixtures import initial_book, make_instrument, make_quotes
from .historical_margin import HistoricalLiquidation, HistoricalMargin
from .models import InstrumentSpec, Quote

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class HistoricalStep:
    quote: Quote
    mark: Decimal
    target: Decimal | None
    funding_rate: Decimal = _ZERO
    funding_mark: Decimal | None = None
    buy_budget: Decimal | None = None
    risk_mark: Decimal | None = None

    @property
    def valuation(self) -> Decimal:
        return self.mark if self.risk_mark is None else self.risk_mark


@dataclass(frozen=True, slots=True)
class HistoricalFill:
    timestamp_ns: int
    side: str
    quantity: Decimal
    price: Decimal
    commission: Decimal
    reference_mark: Decimal


@dataclass(frozen=True, slots=True)
class HistoricalOrder:
    timestamp_ns: int
    side: str
    requested: Decimal
    filled: Decimal
    status: str


@dataclass(frozen=True, slots=True)
class HistoricalMark:
    timestamp_ns: int
    equity: Decimal
    position: Decimal
    gross_notional: Decimal
    funding_cost: Decimal


@dataclass(frozen=True, slots=True)
class HistoricalResult:
    fills: tuple[HistoricalFill, ...]
    orders: tuple[HistoricalOrder, ...]
    marks: tuple[HistoricalMark, ...]
    liquidation: HistoricalLiquidation | None = None
    margin_limit_rejections: int = 0


class _ReplayStrategy(Strategy):
    def __init__(
        self,
        instrument: CryptoPerpetual,
        steps: tuple[HistoricalStep, ...],
        initial_cash: Decimal,
        fraction: Decimal,
        margin: HistoricalMargin | None,
    ) -> None:
        super().__init__()
        self.instrument = instrument
        self.steps = {step.quote.timestamp_ns: step for step in steps}
        self.fraction = fraction
        self.margin = margin
        self.liquidation: HistoricalLiquidation | None = None
        self.margin_limit_rejections = 0
        self.cash = initial_cash
        self.position = _ZERO
        self.funding_cost = _ZERO
        self.current: HistoricalStep | None = None
        self.fills: list[HistoricalFill] = []
        self.marks: list[HistoricalMark] = []
        self.orders: list[tuple[int, Order]] = []

    def on_start(self) -> None:
        self.subscribe_quote_ticks(self.instrument.id)

    def on_quote_tick(self, tick: QuoteTick) -> None:
        if self.current is not None:
            self._mark(self.current)
        step = self.steps.pop(tick.ts_event)
        self.current = step
        settlement_mark = step.valuation if step.funding_mark is None else step.funding_mark
        self.funding_cost = self.position * settlement_mark * step.funding_rate
        self.cash -= self.funding_cost
        equity = self.cash + self.position * step.valuation
        if self.margin is not None and self.position and self.liquidation is None:
            requirement = self.margin.requirement(abs(self.position) * step.valuation, self.instrument.taker_fee)
            if equity <= requirement:
                self.liquidation = HistoricalLiquidation(
                    tick.ts_event, step.valuation, self.position, equity, requirement
                )
        if self.liquidation is not None:
            if self.position and step.quote.size:
                self._submit(step, -self.position, reduce_only=True)
            return
        if (step.target is None and step.buy_budget is None) or step.quote.size == 0:
            return
        if equity <= 0:
            return  # Evidence retains impaired equity without opening further exposure.
        lot = self.instrument.size_increment.as_decimal()
        if step.buy_budget is not None:
            # Reserve one quote-currency quantum for native commission rounding.
            fee = self.instrument.taker_fee
            reserve = Decimal(1).scaleb(-USDT.precision) if fee else _ZERO
            available = max(_ZERO, min(step.buy_budget, self.cash) - reserve)
            quantity = available / (step.quote.ask * (1 + fee))
            change = (quantity / lot).to_integral_value(rounding=ROUND_DOWN) * lot
        else:
            assert step.target is not None
            leverage = Decimal(1) if self.margin is None else self.margin.leverage
            price = step.quote.ask if self.margin is None else max(step.valuation, step.quote.ask)
            target = self.fraction * leverage * equity * step.target / price
            target = (target / lot).to_integral_value(rounding=ROUND_DOWN) * lot
            change = target - self.position
        self._submit(step, change)

    def _submit(self, step: HistoricalStep, change: Decimal, *, reduce_only: bool = False) -> None:
        side = OrderSide.BUY if change > 0 else OrderSide.SELL
        limit = step.quote.ask if change > 0 else step.quote.bid
        maximum = self.instrument.max_quantity
        quantity = abs(change) if maximum is None else min(abs(change), maximum.as_decimal())
        minimum = self.instrument.min_quantity
        notional = self.instrument.min_notional
        if (
            quantity == 0
            or (minimum is not None and quantity < minimum.as_decimal())
            or (notional is not None and quantity * limit < notional.as_decimal())
        ):
            return
        if self.margin is not None and not reduce_only:
            projected = self.position + (quantity if side is OrderSide.BUY else -quantity)
            increases = abs(projected) > abs(self.position) or projected * self.position < 0
            if increases and not self.margin.allows_opening(abs(projected) * max(step.valuation, step.quote.ask)):
                self.margin_limit_rejections += 1
                return
        order = self.order_factory.limit(
            self.instrument.id,
            side,
            Quantity(quantity, self.instrument.size_precision),
            Price(limit, self.instrument.price_precision),
            time_in_force=TimeInForce.IOC,
            reduce_only=reduce_only,
        )
        self.orders.append((step.quote.timestamp_ns, order))
        self.submit_order(order)

    def on_order_filled(self, event: OrderFilled) -> None:
        step = self.current
        if step is None or step.quote.timestamp_ns != event.ts_event or event.commission.currency != USDT:
            raise RuntimeError("historical_fill_outside_quote")
        quantity, price = event.last_qty.as_decimal(), event.last_px.as_decimal()
        commission = event.commission.as_decimal()
        signed = quantity if event.order_side == OrderSide.BUY else -quantity
        self.position += signed
        self.cash -= signed * price + commission
        self.fills.append(HistoricalFill(event.ts_event, event.order_side.name, quantity, price, commission, step.mark))

    def on_stop(self) -> None:
        if self.current is not None:
            self._mark(self.current)
        self.unsubscribe_quote_ticks(self.instrument.id)

    def _mark(self, step: HistoricalStep) -> None:
        self.marks.append(
            HistoricalMark(
                step.quote.timestamp_ns,
                self.cash + self.position * step.valuation,
                self.position,
                abs(self.position) * step.valuation,
                self.funding_cost,
            )
        )


def replay_history(
    spec: InstrumentSpec,
    steps: tuple[HistoricalStep, ...],
    *,
    initial_cash: Decimal,
    exposure_fraction: Decimal,
    margin: HistoricalMargin | None = None,
) -> HistoricalResult:
    """Execute a bounded, single-instrument, offline replay and return deterministic evidence."""
    if (
        not 3 <= len(steps) <= 4096
        or not initial_cash.is_finite()
        or initial_cash <= 0
        or not exposure_fraction.is_finite()
        or not 0 < exposure_fraction <= 1
        or steps[-1].target is not None
        or steps[-1].buy_budget is not None
        or any(
            not step.mark.is_finite()
            or not step.quote.bid <= step.mark <= step.quote.ask
            or not step.funding_rate.is_finite()
            or abs(step.funding_rate) > Decimal("0.1")
            or (step.funding_mark is not None and (not step.funding_mark.is_finite() or step.funding_mark <= 0))
            or (step.target is not None and (not step.target.is_finite() or abs(step.target) > 1))
            or (step.buy_budget is not None and (not step.buy_budget.is_finite() or step.buy_budget <= 0))
            for step in steps
        )
    ):
        raise ValueError("historical_replay_bounds_invalid")
    budgets = tuple(step.buy_budget for step in steps if step.buy_budget is not None)
    if budgets and (any(step.target is not None for step in steps) or sum(budgets) > initial_cash * exposure_fraction):
        raise ValueError("historical_replay_budget_invalid")
    if (margin is not None and budgets) or any(
        (step.risk_mark is None) != (margin is None)
        or (step.risk_mark is not None and (not step.risk_mark.is_finite() or step.risk_mark <= 0))
        for step in steps
    ):
        raise ValueError("historical_margin_marks_invalid")
    instrument = make_instrument(spec)
    quotes = tuple(step.quote for step in steps)
    ticks = make_quotes(instrument, quotes, allow_empty_book=True)
    strategy = _ReplayStrategy(instrument, steps, initial_cash, exposure_fraction, margin)
    engine = BacktestEngine(
        BacktestEngineConfig(
            trader_id=TraderId("HISTORICAL-001"),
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
            starting_balances=[Money(initial_cash, USDT)],
            default_leverage=Decimal(1) if margin is None else margin.leverage,
            book_type=BookType.L2_MBP,
            liquidity_consumption=True,
        )
        engine.add_instrument(instrument)
        engine.add_data([initial_book(instrument, quote) for quote in quotes])
        engine.add_data(ticks)
        engine.add_strategy(strategy)
        engine.run()
        if len(strategy.marks) != len(steps) or engine.cache.orders_open():
            raise RuntimeError("historical_replay_incomplete")
        orders = tuple(
            HistoricalOrder(
                timestamp,
                order.side.name,
                order.quantity.as_decimal(),
                order.filled_qty.as_decimal(),
                order.status.name,
            )
            for timestamp, order in strategy.orders
        )
        return HistoricalResult(
            tuple(strategy.fills), orders, tuple(strategy.marks), strategy.liquidation, strategy.margin_limit_rejections
        )
    finally:
        engine.dispose()
