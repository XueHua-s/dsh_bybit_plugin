"""Offline tests for waiting on a fresh native market update."""

import asyncio
from decimal import Decimal
from time import time_ns

from nautilus_trader.model.data import FundingRateUpdate, MarkPriceUpdate, QuoteTick
from nautilus_trader.model.objects import Price, Quantity
from quant_execution.bybit_native_market import (
    NativeStressMarket,
    project_market,
    project_stress_market,
    wait_for_stress_market,
)
from test_bybit_order_mapper import _instrument


def test_market_waits_for_a_fresh_quote_before_order_admission() -> None:
    instrument = _instrument(qualified=True)
    calls = 0

    def read(now: int) -> NativeStressMarket:
        nonlocal calls
        calls += 1
        quote = QuoteTick(
            instrument.id,
            Price.from_str("9.9"),
            Price.from_str("10.0"),
            Quantity.from_str("1.000"),
            Quantity.from_str("1.000"),
            now - 4_000_000_000 if calls == 1 else now,
            now,
        )
        funding = FundingRateUpdate(instrument.id, Decimal(0), now, now, next_funding_ns=now + 1_000_000_000)
        mark = MarkPriceUpdate(instrument.id, Price.from_str("10.0"), now, now)
        return project_stress_market(project_market(instrument, quote, funding, now), instrument.id, mark, now)

    market = asyncio.run(wait_for_stress_market(read, expires_at_ns=time_ns() + 5_000_000_000, stopping=lambda: False))
    assert market is not None and market.mark == Decimal("10.0") and calls == 2
