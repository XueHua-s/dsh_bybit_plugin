from decimal import Decimal as D

from quant_execution.historical import HistoricalStep, replay_history
from quant_execution.models import InstrumentSpec, Quote


def test_historical_ioc_uses_native_depth_fees_and_carry_funding() -> None:
    instrument = InstrumentSpec("BTCUSDT", "BTC", D("0.1"), D("0.001"), D("0.001"), D(100), D(5))
    timestamps = (1_000_000_000, 2_000_000_000, 3_000_000_000)
    quote = tuple(Quote(D(99), D(101), D("0.4"), stamp) for stamp in timestamps)
    result = replay_history(
        instrument,
        (
            HistoricalStep(quote[0], D(100), D(1)),
            HistoricalStep(quote[1], D(100), D(1), funding_rate=D("0.01")),
            HistoricalStep(quote[2], D(100), None),
        ),
        initial_cash=D(1000),
        exposure_fraction=D("0.5"),
    )
    assert [(fill.timestamp_ns, fill.side, fill.price, fill.quantity) for fill in result.fills] == [
        (timestamps[0], "BUY", D(101), D("0.4")),
        (timestamps[1], "BUY", D(101), D("0.4")),
    ]
    assert all(order.status == "CANCELED" and order.requested > order.filled for order in result.orders)
    fees = sum(fill.commission for fill in result.fills)
    assert fees > 0
    assert [mark.funding_cost for mark in result.marks] == [D(0), D("0.4"), D(0)]
    assert result.marks[-1].equity == D("998.8") - fees
    assert result.marks[-1].position == D("0.8")


def test_zero_visible_depth_carries_inventory_and_applies_funding() -> None:
    instrument = InstrumentSpec("BTCUSDT", "BTC", D("0.1"), D("0.001"), D("0.001"), D(100), D(5))
    steps = (
        HistoricalStep(Quote(D(99), D(101), D("0.4"), 1_000_000_000), D(100), D(1)),
        HistoricalStep(Quote(D(98), D(100), D(0), 2_000_000_000), D(99), D(-1), funding_rate=D("0.01")),
        HistoricalStep(Quote(D(98), D(100), D(1), 3_000_000_000), D(99), None),
    )
    result = replay_history(instrument, steps, initial_cash=D(1000), exposure_fraction=D("0.5"))
    assert [order.timestamp_ns for order in result.orders] == [1_000_000_000]
    assert result.marks[1].funding_cost == D("0.396") and result.marks[-1].position == D("0.4")
