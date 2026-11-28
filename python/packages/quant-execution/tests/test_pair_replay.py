"""Exercise native paired IOC fills and fail-closed residual management."""

from decimal import Decimal

import pytest
from quant_execution.models import InstrumentSpec, Quote
from quant_execution.pair_replay import PairLeg, PairLimits, PairStep, replay_pair

_START = 1_700_000_000_000_000_000
_HOUR = 3_600_000_000_000
_ZERO = Decimal(0)
_RULES = tuple(
    InstrumentSpec(
        symbol,
        symbol.removesuffix("USDT"),
        Decimal("0.1"),
        Decimal("0.001"),
        Decimal("0.001"),
        Decimal(100),
        Decimal(1),
    )
    for symbol in ("BTCUSDT", "ETHUSDT")
)
_LIMITS = PairLimits(Decimal(100), Decimal("0.25"), 2.0, 0.5, 5.0, 24)


def _step(
    index: int, dependent_depth: str, hedge_depth: str, score: float | None, *, settlement: bool = False
) -> PairStep:
    when = _START + index * _HOUR
    return PairStep(
        (
            PairLeg(
                Quote(Decimal("99.9"), Decimal("100.1"), Decimal(dependent_depth), when),
                Decimal(100),
                Decimal("0.001") if settlement else _ZERO,
            ),
            PairLeg(
                Quote(Decimal("49.9"), Decimal("50.1"), Decimal(hedge_depth), when),
                Decimal(50),
                Decimal("0.002") if settlement else _ZERO,
            ),
        ),
        score,
    )


@pytest.mark.parametrize("hedge_depth", ["0", "0.05"])
def test_asymmetric_group_reduces_actual_fills_and_does_not_reopen_same_crossing(hedge_depth: str) -> None:
    steps = (
        _step(0, "0.4", hedge_depth, -2.3),
        _step(1, "0.4", "0.4", -2.3, settlement=True),
        _step(2, "0.4", "0.4", -2.3),
        _step(3, "0.4", "0.4", None),
    )
    result = replay_pair((_RULES[0], _RULES[1]), steps, _LIMITS, Decimal(1))
    assert result == replay_pair((_RULES[0], _RULES[1]), steps, _LIMITS, Decimal(1))
    entry = [order for order in result.orders if order.purpose == "entry"]
    recovery = [order for order in result.orders if order.purpose == "imbalance"]
    assert len(entry) == 2 and {row.group for row in result.orders} == {1}
    assert entry[0].filled == entry[0].requested and entry[0].filled > 0
    assert entry[1].filled == Decimal(hedge_depth) < entry[1].requested
    assert result.marks[0].phase == "recovering"
    assert result.marks[0].hedge_residual_usdt > 0
    assert result.marks[1].funding_cost == (entry[0].filled * Decimal("0.1"), -entry[1].filled * Decimal("0.1"))
    assert {order.symbol: order.filled for order in recovery} == {
        order.symbol: order.filled for order in entry if order.filled
    }
    assert result.marks[-1].phase == "flat" and result.marks[-1].quantities == (_ZERO, _ZERO)
    assert all(order.timestamp_ns < steps[-1].timestamp_ns for order in result.orders)


def test_failed_exit_keeps_unresolved_leg_visible_at_terminal_mark() -> None:
    steps = (
        _step(0, "0.4", "0.4", -2.3),
        _step(1, "0.4", "0", 0.0),
        _step(2, "0", "0", 2.1),
        _step(3, "0", "0.4", None),
    )
    result = replay_pair((_RULES[0], _RULES[1]), steps, _LIMITS, Decimal(1))
    assert [mark.phase for mark in result.marks] == ["open", "recovering", "recovering", "recovering"]
    assert result.marks[-1].quantities == (_ZERO, -result.orders[1].filled)
    assert [order.purpose for order in result.orders] == ["entry", "entry", "exit"]
    assert result.marks[-1].gross_notional == result.marks[-1].hedge_residual_usdt
