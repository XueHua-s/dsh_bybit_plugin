"""Permit native passive fills only against a later eligible recorded print."""

from collections.abc import Mapping

from nautilus_trader.backtest.models import FillModel
from nautilus_trader.common.component import Clock
from nautilus_trader.model.book import OrderBook
from nautilus_trader.model.data import TradeTick
from nautilus_trader.model.enums import AggressorSide, BookType, OrderSide
from nautilus_trader.model.instruments import Instrument
from nautilus_trader.model.objects import Price
from nautilus_trader.model.orders import Order

_NS_PER_MS = 1_000_000


class RecordedMakerFills(FillModel):
    """Gate the native queue model on one source print at each delivery timestamp."""

    def __init__(self, clock: Clock, prints: Mapping[int, TradeTick]) -> None:
        super().__init__(random_seed=0)
        self._clock = clock
        self._prints = dict(prints)

    def get_orderbook_for_fill_simulation(
        self, instrument: Instrument, order: Order, best_bid: Price, best_ask: Price
    ) -> OrderBook | None:
        trade = self._prints.get(self._clock.timestamp_ns())
        if (
            order.has_price
            and trade is not None
            and trade.instrument_id == instrument.id
            and trade.ts_event // _NS_PER_MS > order.ts_init // _NS_PER_MS
            and (
                (
                    order.side == OrderSide.BUY
                    and trade.aggressor_side == AggressorSide.SELLER
                    and trade.price <= order.price
                )
                or (
                    order.side == OrderSide.SELL
                    and trade.aggressor_side == AggressorSide.BUYER
                    and trade.price >= order.price
                )
            )
        ):
            return None  # Use native queue position and trade consumption.
        return OrderBook(instrument.id, BookType.L2_MBP)
