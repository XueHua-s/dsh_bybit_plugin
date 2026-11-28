"""Run bounded, post-only strategy orders through Nautilus's offline lifecycle."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal

from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig
from nautilus_trader.model.currencies import USDT
from nautilus_trader.model.data import OrderBookDeltas, QuoteTick, TradeTick
from nautilus_trader.model.enums import AccountType, BookType, LiquiditySide, OmsType, OrderSide, TimeInForce
from nautilus_trader.model.events import OrderAccepted, OrderCanceled, OrderFilled, OrderRejected
from nautilus_trader.model.identifiers import ClientOrderId, TraderId, Venue
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.model.orders import LimitOrder
from nautilus_trader.trading.strategy import Strategy
from quant_strategies.passive import PassiveMarket, PassivePolicy, PassiveQuote

from .fixtures import make_instrument
from .historical import HistoricalFill, HistoricalMark, HistoricalOrder, HistoricalResult
from .models import InstrumentSpec
from .passive_fills import RecordedMakerFills

type NativeMarketEvent = OrderBookDeltas | QuoteTick | TradeTick
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class PassiveFunding:
    rate: Decimal
    mark: Decimal


@dataclass(frozen=True, slots=True)
class PassiveReplay:
    events: tuple[NativeMarketEvent, ...]
    funding: Mapping[int, PassiveFunding]
    terminal_ns: int


@dataclass(frozen=True, slots=True)
class PassiveLifecycle:
    key: str
    order_id: str
    timestamp_ns: int
    state: str
    price: Decimal | None
    quantity: Decimal | None


@dataclass(frozen=True, slots=True)
class PassiveReplayEvidence:
    result: HistoricalResult
    lifecycle: tuple[PassiveLifecycle, ...]


class _PassiveTrader(Strategy):
    def __init__(
        self,
        instrument: CryptoPerpetual,
        timeline: PassiveReplay,
        policy: PassivePolicy,
        initial_cash: Decimal,
        exposure_fraction: Decimal,
    ) -> None:
        super().__init__()
        self.instrument = instrument
        self.timeline = timeline
        self.policy = policy
        self.cash = initial_cash
        self.capital_budget = initial_cash * exposure_fraction
        self.position = _ZERO
        self.mid = _ZERO
        self.active: dict[str, tuple[LimitOrder, Decimal]] = {}
        self.keys: dict[ClientOrderId, str] = {}
        self.submitted: list[tuple[int, LimitOrder]] = []
        self.fills: list[HistoricalFill] = []
        self.marks: list[HistoricalMark] = []
        self.lifecycle: list[PassiveLifecycle] = []

    def on_start(self) -> None:
        self.subscribe_quote_ticks(self.instrument.id)

    def on_quote_tick(self, tick: QuoteTick) -> None:
        timestamp = tick.ts_init
        bid, ask = tick.bid_price.as_decimal(), tick.ask_price.as_decimal()
        self.mid = (bid + ask) / 2
        funding_cost = _ZERO
        if settlement := self.timeline.funding.get(timestamp):
            funding_cost = self.position * settlement.mark * settlement.rate
            self.cash -= funding_cost
        terminal = timestamp == self.timeline.terminal_ns
        if terminal or self.cash + self.position * self.mid <= 0:
            self.cancel_all_orders(self.instrument.id)
        elif settlement is None:
            self._change_quotes(PassiveMarket(timestamp, bid, ask, self.position))
        self.marks.append(
            HistoricalMark(
                timestamp,
                self.cash + self.position * self.mid,
                self.position,
                abs(self.position) * self.mid,
                funding_cost,
            )
        )

    def _change_quotes(self, book: PassiveMarket) -> None:
        desired = {quote.key: quote for quote in self.policy.quotes(book)}
        self.active = {key: entry for key, entry in self.active.items() if not entry[0].is_closed}
        waiting_for_cancel = False
        for key, (order, clipped_size) in self.active.items():
            quote = desired.get(key)
            if (
                quote is not None
                and quote.price == order.price.as_decimal()
                and quote.quantity == order.leaves_qty.as_decimal() + clipped_size
            ):
                continue
            waiting_for_cancel = True
            if not order.is_pending_cancel:
                self.cancel_order(order)
        if waiting_for_cancel:
            return
        for key, quote in desired.items():
            if key not in self.active:
                self._post(book, quote)

    def _post(self, book: PassiveMarket, quote: PassiveQuote) -> None:
        instrument = self.instrument
        buy = quote.side == "Buy"
        side = OrderSide.BUY if buy else OrderSide.SELL
        if (buy and quote.price >= book.ask) or (not buy and quote.price <= book.bid):
            return
        pending_size = sum(
            (order.leaves_qty.as_decimal() for order, _ in self.active.values() if order.side == side), _ZERO
        )
        lot = instrument.size_increment.as_decimal()
        limit = self.capital_budget / max(book.ask, quote.price)
        allowed = limit - (self.position if buy else -self.position) - pending_size
        quantity = min(quote.quantity, (allowed / lot).to_integral_value(rounding=ROUND_FLOOR) * lot)
        if instrument.max_quantity is not None:
            quantity = min(quantity, instrument.max_quantity.as_decimal())
        if (
            quantity <= 0
            or (instrument.min_quantity is not None and quantity < instrument.min_quantity.as_decimal())
            or (instrument.min_notional is not None and quantity * quote.price < instrument.min_notional.as_decimal())
        ):
            return
        order = self.order_factory.limit(
            instrument.id,
            side,
            Quantity(quantity, instrument.size_precision),
            Price(quote.price, instrument.price_precision),
            time_in_force=TimeInForce.GTC,
            post_only=True,
        )
        self.active[quote.key] = (order, quote.quantity - quantity)
        self.keys[order.client_order_id] = quote.key
        self.submitted.append((book.timestamp_ns, order))
        self._record(order.client_order_id, book.timestamp_ns, "submitted", quote.price, quantity)
        self.submit_order(order)

    def _record(
        self,
        identity: ClientOrderId,
        timestamp: int,
        status: str,
        price: Decimal | None = None,
        quantity: Decimal | None = None,
    ) -> None:
        self.lifecycle.append(PassiveLifecycle(self.keys[identity], identity.value, timestamp, status, price, quantity))

    def on_order_accepted(self, event: OrderAccepted) -> None:
        self._record(event.client_order_id, event.ts_event, "accepted")

    def on_order_rejected(self, event: OrderRejected) -> None:
        self._record(event.client_order_id, event.ts_event, "rejected")

    def on_order_canceled(self, event: OrderCanceled) -> None:
        self._record(event.client_order_id, event.ts_event, "canceled")

    def on_order_filled(self, event: OrderFilled) -> None:
        if event.liquidity_side != LiquiditySide.MAKER or event.commission.currency != USDT or self.mid <= 0:
            raise RuntimeError("passive_replay_nonmaker_fill")
        quantity, price = event.last_qty.as_decimal(), event.last_px.as_decimal()
        commission = event.commission.as_decimal()
        signed = quantity if event.order_side == OrderSide.BUY else -quantity
        self.cash -= signed * price + commission
        self.position += signed
        self.policy.filled(self.keys[event.client_order_id], quantity)
        self.fills.append(HistoricalFill(event.ts_event, event.order_side.name, quantity, price, commission, self.mid))
        mark = HistoricalMark(
            event.ts_event, self.cash + self.position * self.mid, self.position, abs(self.position) * self.mid, _ZERO
        )
        if self.marks and self.marks[-1].timestamp_ns == mark.timestamp_ns:
            self.marks[-1] = mark
        else:
            self.marks.append(mark)
        self._record(event.client_order_id, event.ts_event, "maker_fill", price, quantity)


def replay_passive_orders(
    spec: InstrumentSpec,
    timeline: PassiveReplay,
    policy: PassivePolicy,
    *,
    initial_cash: Decimal,
    exposure_fraction: Decimal,
) -> PassiveReplayEvidence:
    if (
        not initial_cash.is_finite()
        or initial_cash <= 0
        or not exposure_fraction.is_finite()
        or not 0 < exposure_fraction <= 1
        or len(timeline.events) < 4
        or timeline.events[-1].ts_init != timeline.terminal_ns
        or not isinstance(timeline.events[-1], QuoteTick)
        or timeline.terminal_ns in timeline.funding
    ):
        raise ValueError("passive_replay_bounds")
    prints = {event.ts_init: event for event in timeline.events if isinstance(event, TradeTick)}
    instrument = make_instrument(spec)
    strategy = _PassiveTrader(instrument, timeline, policy, initial_cash, exposure_fraction)
    engine = BacktestEngine(
        BacktestEngineConfig(
            trader_id=TraderId("PASSIVE-001"), logging=LoggingConfig(bypass_logging=True), run_analysis=False
        )
    )
    try:
        engine.add_venue(
            venue=Venue("SIM"),
            oms_type=OmsType.NETTING,
            account_type=AccountType.MARGIN,
            base_currency=USDT,
            starting_balances=[Money(initial_cash, USDT)],
            default_leverage=Decimal(1),
            book_type=BookType.L2_MBP,
            fill_model=RecordedMakerFills(engine.kernel.clock, prints),
            trade_execution=True,
            bar_execution=False,
            liquidity_consumption=True,
            queue_position=True,
        )
        engine.add_instrument(instrument)
        engine.add_data(list(timeline.events))
        engine.add_strategy(strategy)
        engine.run()
        if engine.cache.orders_open() or not strategy.marks or strategy.marks[-1].timestamp_ns != timeline.terminal_ns:
            raise RuntimeError("passive_replay_incomplete")
        used: dict[int, Decimal] = {}
        for fill in strategy.fills:
            source = prints.get(fill.timestamp_ns)
            volume = used.get(fill.timestamp_ns, _ZERO) + fill.quantity
            if source is None or volume > source.size.as_decimal():
                raise RuntimeError("passive_replay_print_volume_exceeded")
            used[fill.timestamp_ns] = volume
        orders = tuple(
            HistoricalOrder(
                ts, order.side.name, order.quantity.as_decimal(), order.filled_qty.as_decimal(), order.status.name
            )
            for ts, order in strategy.submitted
        )
        result = HistoricalResult(tuple(strategy.fills), orders, tuple(strategy.marks))
        return PassiveReplayEvidence(result, tuple(strategy.lifecycle))
    finally:
        engine.dispose()
