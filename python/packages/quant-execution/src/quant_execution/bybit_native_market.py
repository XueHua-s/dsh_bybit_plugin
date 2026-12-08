"""Project exact Testnet market evidence from one native cache read."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, localcontext
from time import time_ns

from nautilus_trader.model.data import FundingRateUpdate, MarkPriceUpdate, QuoteTick, TradeTick
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.instruments import CryptoPerpetual
from quant_data.commands import Environment, OrderCommand, OrderType, Side

_QUOTE_AGE_NS = 3_000_000_000
_FUNDING_AGE_NS = 90_000_000_000
_AWAITABLE_MARKET_ERRORS = frozenset(
    {
        "native_quote_unavailable",
        "native_quote_stale_or_future",
        "native_funding_unavailable",
        "native_funding_stale_or_future",
        "native_mark_unavailable",
        "native_mark_stale_or_future",
    }
)


@dataclass(frozen=True)
class NativeMarketEvidence:
    symbol: str
    quote_observed_at_ns: int
    funding_observed_at_ns: int
    funding_expires_at_ns: int
    bid: Decimal
    ask: Decimal
    bid_size: Decimal
    ask_size: Decimal
    funding_rate: Decimal
    quantity_step: Decimal
    price_tick: Decimal
    min_quantity: Decimal
    max_quantity: Decimal
    min_notional: Decimal

    def require_executable(self, command: OrderCommand) -> None:
        """Disallow a limit outside this quote and sizes beyond the visible level."""
        if (
            command.symbol != self.symbol
            or command.environment not in (Environment.DEMO, Environment.TESTNET, Environment.MAINNET)
            or command.order_type is not OrderType.LIMIT
            or command.limit_price is None
        ):
            raise ValueError("native_market_command_mismatch")
        buy = command.side is Side.BUY
        price, size = (self.ask, self.ask_size) if buy else (self.bid, self.bid_size)
        if (buy and command.limit_price < price) or (not buy and command.limit_price > price):
            raise ValueError("native_limit_outside_quote")
        if command.quantity > size:
            raise ValueError("native_quote_depth_insufficient")
        with localcontext() as arithmetic:
            arithmetic.prec = 100
            if command.quantity * min(command.limit_price, price) < self.min_notional:
                raise ValueError("native_minimum_notional")


@dataclass(frozen=True)
class NativeStressMarket:
    quote: NativeMarketEvidence
    mark: Decimal
    mark_observed_at_ns: int
    last_trade_price: Decimal | None = None
    last_trade_observed_at_ns: int | None = None

    def require_exit_executable(self, command: OrderCommand) -> None:
        trigger = command.trigger_price
        if trigger is None:
            self.quote.require_executable(command)
            return
        quote, last = self.quote, self.last_trade_price
        limit = command.limit_price
        if command.symbol != quote.symbol or limit is None or last is None or self.last_trade_observed_at_ns is None:
            raise ValueError("native_conditional_exit_trade_unavailable")
        if (
            trigger % quote.price_tick
            or command.trigger_direction == "rise"
            and trigger <= max(last, quote.ask)
            or command.trigger_direction == "fall"
            and trigger >= min(last, quote.bid)
        ):
            raise ValueError("native_conditional_exit_trigger_invalid")
        with localcontext() as arithmetic:
            arithmetic.prec = 100
            if command.quantity * min(trigger, limit) < quote.min_notional:
                raise ValueError("native_minimum_notional")


async def wait_for_stress_market(
    read: Callable[[int], NativeStressMarket], *, expires_at_ns: int, stopping: Callable[[], bool]
) -> NativeStressMarket | None:
    """Let a new stream update arrive while the account remains protected."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 6
    while not stopping() and (now := time_ns()) < expires_at_ns:
        try:
            return read(now)
        except ValueError as error:
            if str(error) not in _AWAITABLE_MARKET_ERRORS:
                raise
            remaining = min(deadline - loop.time(), (expires_at_ns - time_ns()) / 1_000_000_000)
            if remaining <= 0:
                return None
        await asyncio.sleep(min(0.125, remaining))
    return None


def project_stress_market(
    quote: NativeMarketEvidence,
    instrument_id: InstrumentId,
    mark: MarkPriceUpdate | None,
    now_ns: int,
    *,
    last_trade: TradeTick | None = None,
) -> NativeStressMarket:
    if mark is None or mark.instrument_id != instrument_id:
        raise ValueError("native_mark_unavailable")
    if not _fresh(mark.ts_event, mark.ts_init, now_ns, _QUOTE_AGE_NS):
        raise ValueError("native_mark_stale_or_future")
    price = mark.value.as_decimal()
    if price <= 0:
        raise ValueError("native_mark_invalid")
    mark_at = min(mark.ts_event, mark.ts_init)
    if (
        last_trade is None
        or last_trade.instrument_id != instrument_id
        or not _fresh(last_trade.ts_event, last_trade.ts_init, now_ns, _QUOTE_AGE_NS)
        or last_trade.price.as_decimal() <= 0
    ):
        return NativeStressMarket(quote, price, mark_at)
    return NativeStressMarket(
        quote, price, mark_at, last_trade.price.as_decimal(), min(last_trade.ts_event, last_trade.ts_init)
    )


def project_market(
    instrument: CryptoPerpetual,
    quote: QuoteTick | None,
    funding: FundingRateUpdate | None,
    now_ns: int,
) -> NativeMarketEvidence:
    if type(now_ns) is not int or now_ns <= 0:
        raise ValueError("native_market_invalid_clock")
    if instrument.id.venue.value != "BYBIT" or instrument.is_inverse or instrument.settlement_currency.code != "USDT":
        raise ValueError("native_market_wrong_instrument")
    if quote is None or quote.instrument_id != instrument.id:
        raise ValueError("native_quote_unavailable")
    if not _fresh(quote.ts_event, quote.ts_init, now_ns, _QUOTE_AGE_NS):
        raise ValueError("native_quote_stale_or_future")
    bid, ask = quote.bid_price.as_decimal(), quote.ask_price.as_decimal()
    bid_size, ask_size = quote.bid_size.as_decimal(), quote.ask_size.as_decimal()
    if not (0 < bid <= ask and bid_size > 0 and ask_size > 0):
        raise ValueError("native_quote_invalid")

    if funding is None or funding.instrument_id != instrument.id:
        raise ValueError("native_funding_unavailable")
    rate, next_ns = funding.rate, funding.next_funding_ns
    if (
        not _fresh(funding.ts_event, funding.ts_init, now_ns, _FUNDING_AGE_NS)
        or type(next_ns) is not int
        or next_ns <= now_ns
    ):
        raise ValueError("native_funding_stale_or_future")
    if type(rate) is not Decimal or not rate.is_finite() or rate.copy_abs() > 1:
        raise ValueError("native_funding_invalid")

    if instrument.min_quantity is None or instrument.max_quantity is None or instrument.min_notional is None:
        raise ValueError("native_market_rules_unavailable")
    quantity_step, price_tick = instrument.size_increment.as_decimal(), instrument.price_increment.as_decimal()
    min_quantity, max_quantity = instrument.min_quantity.as_decimal(), instrument.max_quantity.as_decimal()
    min_notional = instrument.min_notional.as_decimal()
    if (
        instrument.min_notional.currency.code != "USDT"
        or not 0 < min_quantity <= max_quantity
        or min(quantity_step, price_tick, min_notional) <= 0
    ):
        raise ValueError("native_market_rules_invalid")
    return NativeMarketEvidence(
        instrument.raw_symbol.value,
        min(quote.ts_event, quote.ts_init),
        min(funding.ts_event, funding.ts_init),
        min(next_ns, min(funding.ts_event, funding.ts_init) + _FUNDING_AGE_NS),
        bid,
        ask,
        bid_size,
        ask_size,
        rate,
        quantity_step,
        price_tick,
        min_quantity,
        max_quantity,
        min_notional,
    )


def _fresh(event_ns: int, received_ns: int, now_ns: int, ttl_ns: int) -> bool:
    return (
        now_ns - ttl_ns <= min(event_ns, received_ns)
        and min(event_ns, received_ns) > 0
        and max(event_ns, received_ns) <= now_ns
    )
