from dataclasses import replace
from decimal import Decimal as D

import pytest
from quant_engine.research_metrics import _geometric_calmar, _tail_loss, replay_metrics
from quant_execution.historical import HistoricalFill, HistoricalMark, HistoricalResult

_HOUR = 3_600_000_000_000


def test_net_episode_metrics_split_reversal_fee_and_charge_funding_before_fills() -> None:
    fills = (
        HistoricalFill(1 * _HOUR, "BUY", D(2), D(100), D(2), D(99)),
        HistoricalFill(2 * _HOUR, "SELL", D(1), D(110), D(1), D(111)),
        HistoricalFill(3 * _HOUR, "SELL", D(3), D(120), D(3), D(121)),
        HistoricalFill(4 * _HOUR, "BUY", D(2), D(130), D(2), D(129)),
        HistoricalFill(5 * _HOUR, "BUY", D(1), D(90), D("0.9"), D(89)),
    )
    marks = (
        HistoricalMark(1 * _HOUR, D(996), D(2), D(198), D(0)),
        HistoricalMark(2 * _HOUR, D(1016), D(1), D(111), D(2)),
        HistoricalMark(3 * _HOUR, D(1016), D(-2), D(242), D(4)),
        HistoricalMark(4 * _HOUR, D(999), D(0), D(0), D(-3)),
        HistoricalMark(5 * _HOUR, D("997.1"), D(1), D(89), D(0)),
        HistoricalMark(6 * _HOUR, D("1008.1"), D(1), D(100), D(0)),
    )
    result = HistoricalResult(fills, (), marks)
    metrics = replay_metrics(result, D(1000), slippage_bps=D(2))
    assert metrics["closed_position_episodes"] == 2
    assert metrics["winning_position_episodes"] == 1
    assert metrics["closed_episode_pnl_usdt"] == -1
    assert metrics["open_episode_pnl_usdt"] == 9.1
    assert metrics["win_rate"] == 0.5
    assert metrics["profit_factor"] == pytest.approx(20 / 21)
    assert metrics["expectancy_usdt"] == -0.5
    assert metrics["commission_usdt"] == 8.9
    assert metrics["funding_cost_usdt"] == 3
    assert metrics["execution_friction_usdt"] == 9
    assert metrics["modeled_slippage_usdt"] == 0.2038
    assert metrics["execution_shortfall_bps"] == pytest.approx((9 / 1019) * 10_000)
    assert metrics["hourly_return_samples"] == 5
    assert metrics["calmar_geometric_annualized"] is not None
    with pytest.raises(ValueError, match="historical_episode_equity_mismatch"):
        replay_metrics(
            replace(result, marks=(*marks[:-1], replace(marks[-1], equity=D(1009)))), D(1000), slippage_bps=D(2)
        )


def test_impaired_open_position_reports_mark_to_market_and_suppresses_tail_metrics() -> None:
    result = HistoricalResult(
        (HistoricalFill(1 * _HOUR, "SELL", D(1), D(100), D(0), D(100)),),
        (),
        (
            HistoricalMark(1 * _HOUR, D(100), D(-1), D(100), D(0)),
            HistoricalMark(2 * _HOUR, D(0), D(-1), D(200), D(0)),
            HistoricalMark(3 * _HOUR, D(-10), D(-1), D(210), D(0)),
        ),
    )
    metrics = replay_metrics(result, D(100), slippage_bps=D(0))
    assert metrics["historical_equity_impaired"]
    assert metrics["closed_position_episodes"] == 0
    assert metrics["open_episode_pnl_usdt"] == -110
    assert metrics["profit_factor"] is None
    assert metrics["win_rate"] is None
    assert metrics["expectancy_usdt"] is None
    assert metrics["hourly_expected_shortfall_95"] is None
    assert metrics["calmar_geometric_annualized"] is None


def test_hourly_tail_uses_exact_worst_five_percent_mass() -> None:
    count, var, shortfall = _tail_loss([0.003] * 19 + [-0.01, -0.1])
    assert count == 2
    assert var == 0.01
    assert shortfall == pytest.approx((0.1 + 0.05 * 0.01) / 1.05)
    assert _tail_loss([]) == (0, None, None)
    assert _tail_loss([0.1, 0.02]) == (1, 0, 0)


def test_geometric_calmar_compounds_over_elapsed_hours() -> None:
    # A 44% gain in two years annualizes to 20% and matches the drawdown here.
    assert _geometric_calmar(D(144), D(100), 2 * 365 * 24, D("0.2")) == 1
    assert _geometric_calmar(D(144), D(100), 2 * 365 * 24, D(0)) is None
