from decimal import Decimal as D

import pytest
from quant_execution.historical import HistoricalStep, replay_history
from quant_execution.historical_margin import HistoricalMargin, MaintenanceTier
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


@pytest.mark.parametrize(
    ("direction", "points", "breach_at", "parts", "residue"),
    [
        (1, ((100, 100, 90), (96, 87, 90), (78, 78, 0), (77, 78, 9), (80, 77, 40), (125, 125, 100)), 3, (9, 31), 0),
        (-1, ((100, 100, 90), (102, 103, 40), (120, 124, 8), (121, 124, 40), (99, 99, 40)), 3, (8, 32), 0),
        (1, ((100, 100, 90), (96, 93, 20), (78, 78, 0), (80, 77, 9)), 3, (9,), 31),
        (1, ((100, 100, 90), (103, 102, 20), (99, 100, 20)), None, (), 40),
    ],
)
def test_marked_margin_breach_reduces_through_native_depth(
    direction: int,
    points: tuple[tuple[int, int, int], ...],
    breach_at: int | None,
    parts: tuple[int, ...],
    residue: int,
) -> None:
    instrument = InstrumentSpec("BTCUSDT", "BTC", D(1), D(1), D(1), D(100), D(1))
    margin = HistoricalMargin(D(5), (MaintenanceTier(D(10_000), D("0.03"), D(0), D(20)),))
    steps = tuple(
        HistoricalStep(
            Quote(D(price - 1), D(price + 1), D(depth), index * 1_000_000_000),
            D(price),
            D(direction) if index == 1 or (breach_at is not None and index == len(points) - 1) else None,
            funding_rate=D("0.005") if index == 2 else D(0),
            risk_mark=D(mark),
        )
        for index, (price, mark, depth) in enumerate(points, 1)
    )
    result = replay_history(instrument, steps, initial_cash=D(1_000), exposure_fraction=D("0.81"), margin=margin)
    if breach_at is None:
        assert result.liquidation is None and len(result.fills) == 1
    else:
        report = result.liquidation
        assert report is not None and report.timestamp_ns == breach_at * 1_000_000_000
        assert report.mark_price == D(points[breach_at - 1][1]) and report.equity <= report.maintenance_and_close_fee
        assert [fill.quantity for fill in result.fills[1:]] == list(parts)
        assert all(fill.side != result.fills[0].side for fill in result.fills[1:])
    assert result.marks[-1].position == residue


def test_proposed_higher_tier_opening_and_incomplete_marks_are_rejected() -> None:
    instrument = InstrumentSpec("BTCUSDT", "BTC", D(1), D(1), D(1), D(100), D(1))
    tiers = (MaintenanceTier(D(2_000), D("0.01"), D(0), D(10)), MaintenanceTier(D(10_000), D("0.02"), D(20), D(3)))
    margin = HistoricalMargin(D(5), tiers)
    steps = tuple(
        HistoricalStep(Quote(D(99), D(101), D(90), index * 1_000_000_000), D(100), target, risk_mark=D(101))
        for index, target in enumerate((D(1), None, None), 1)
    )
    report = replay_history(instrument, steps, initial_cash=D(1_000), exposure_fraction=D("0.81"), margin=margin)
    assert report.margin_limit_rejections == 1 and report.liquidation is None and report.fills == ()
    with pytest.raises(ValueError, match="historical_margin_marks_invalid"):
        replay_history(instrument, steps, initial_cash=D(1_000), exposure_fraction=D("0.81"))
