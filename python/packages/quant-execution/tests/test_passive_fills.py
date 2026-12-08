"""Native queue fills require an eligible recorded print."""

from decimal import Decimal

import pytest
from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig
from nautilus_trader.model.currencies import USDT
from nautilus_trader.model.data import QuoteTick, TradeTick
from nautilus_trader.model.enums import AccountType, AggressorSide, BookType, OmsType, OrderSide, TimeInForce
from nautilus_trader.model.events import OrderCanceled, OrderFilled
from nautilus_trader.model.identifiers import TradeId, TraderId, Venue
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.model.orders import LimitOrder
from nautilus_trader.trading.strategy import Strategy
from quant_execution.fixtures import initial_book, make_instrument, make_quotes
from quant_execution.models import InstrumentSpec, Quote
from quant_execution.passive_fills import RecordedMakerFills

_MILLISECOND = 1_000_000
_START = 1_700_000_000_000_000_000


class _Maker(Strategy):
    def __init__(self, instrument: CryptoPerpetual, terminal_ns: int) -> None:
        super().__init__()
        self.instrument = instrument
        self.terminal_ns = terminal_ns
        self.order: LimitOrder | None = None
        self.fills: list[tuple[int, str, str]] = []
        self.cancellations: list[int] = []

    def on_start(self) -> None:
        self.subscribe_quote_ticks(self.instrument.id)

    def on_quote_tick(self, tick: QuoteTick) -> None:
        if self.order is None:
            self.order = self.order_factory.limit(
                self.instrument.id,
                OrderSide.BUY,
                Quantity.from_str("0.200"),
                Price.from_str("100.0"),
                time_in_force=TimeInForce.GTC,
                post_only=True,
            )
            self.submit_order(self.order)
        elif tick.ts_event == self.terminal_ns and self.order.is_open:
            self.cancel_order(self.order)

    def on_order_filled(self, event: OrderFilled) -> None:
        self.fills.append((event.ts_event, str(event.last_qty), event.liquidity_side.name))

    def on_order_canceled(self, event: OrderCanceled) -> None:
        self.cancellations.append(event.ts_event)


@pytest.mark.parametrize("last_print", [False, True])
def test_only_later_opposing_prints_fill_and_terminal_cancels_the_rest(last_print: bool) -> None:
    instrument = make_instrument(
        InstrumentSpec("BTCUSDT", "BTC", Decimal("0.1"), Decimal("0.001"), Decimal("0.001"), Decimal(10), Decimal(1))
    )

    def trade(offset: int, size: str, side: AggressorSide, *, matched_offset: int | None = None) -> TradeTick:
        observed = _START + offset * _MILLISECOND
        matched = _START + matched_offset * _MILLISECOND if matched_offset is not None else observed
        return TradeTick(
            instrument.id,
            Price.from_str("100.0"),
            Quantity.from_str(size),
            side,
            TradeId(str(offset)),
            matched,
            observed,
        )

    initial = Quote(Decimal(100), Decimal(101), Decimal("0.100"), _START)
    crossed_limit = Quote(Decimal("99.8"), Decimal("99.9"), Decimal("0.100"), _START + 5 * _MILLISECOND)
    terminal = Quote(crossed_limit.bid, crossed_limit.ask, crossed_limit.size, _START + 10 * _MILLISECOND)
    events = [
        trade(1, "0.200", AggressorSide.BUYER),
        trade(2, "0.050", AggressorSide.SELLER),
        trade(3, "0.125", AggressorSide.SELLER),
        trade(6, "0.400", AggressorSide.SELLER, matched_offset=-1),
    ]
    if last_print:
        events.append(trade(7, "0.400", AggressorSide.SELLER))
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
            starting_balances=[Money(3000, USDT)],
            base_currency=USDT,
            book_type=BookType.L2_MBP,
            fill_model=RecordedMakerFills(engine.kernel.clock, {event.ts_init: event for event in events}),
            trade_execution=True,
            bar_execution=False,
            liquidity_consumption=True,
            queue_position=True,
        )
        engine.add_instrument(instrument)
        engine.add_data([initial_book(instrument, initial), initial_book(instrument, crossed_limit)])
        engine.add_data(make_quotes(instrument, (initial, crossed_limit, terminal)))
        engine.add_data(events)
        strategy = _Maker(instrument, terminal.timestamp_ns)
        engine.add_strategy(strategy)
        engine.run()
        assert strategy.order is not None and not engine.cache.orders_open()
        expected = [(_START + 3 * _MILLISECOND, "0.075", "MAKER")]
        if last_print:
            expected.append((_START + 7 * _MILLISECOND, "0.125", "MAKER"))
        assert strategy.fills == expected
        assert strategy.cancellations == ([] if last_print else [terminal.timestamp_ns])
        assert strategy.order.status.name == ("FILLED" if last_print else "CANCELED")
    finally:
        engine.dispose()
