"""Performance evidence from signed inventory, marked equity and native fills."""

from dataclasses import asdict
from decimal import ROUND_HALF_EVEN, Decimal, DecimalException, localcontext
from itertools import pairwise
from math import isfinite, sqrt
from statistics import fmean, stdev

from quant_execution.historical import HistoricalResult

from .research_trade_performance import trade_performance

_HOURS_PER_YEAR = 365 * 24
_BPS = Decimal(10_000)
_TAIL_DENOMINATOR = 20
_ZERO = Decimal(0)


def execution_trace(result: HistoricalResult) -> dict[str, object]:
    return {
        "orders": [asdict(order) for order in result.orders],
        "fills": [asdict(fill) for fill in result.fills],
        "marks": [asdict(mark) for mark in result.marks],
    }


def _ratio(numerator: float, denominator: float) -> float | None:
    if denominator <= 0:
        return None
    result = numerator / denominator
    return result if isfinite(result) else None


def _geometric_calmar(equity: Decimal, cash: Decimal, hours: int, drawdown: Decimal) -> float | None:
    if drawdown <= 0:
        return None
    # Fixed Decimal precision keeps the replay digest independent of the platform's libm.
    with localcontext(prec=34, rounding=ROUND_HALF_EVEN):
        try:
            annual_return = ((equity / cash).ln() * _HOURS_PER_YEAR / hours).exp() - 1
            ratio = float(annual_return / drawdown)
        except DecimalException:
            return None
    return ratio if isfinite(ratio) else None


def _tail_loss(returns: list[float]) -> tuple[int, float | None, float | None]:
    if len(returns) < 2:
        return 0, None, None
    whole, fractional = divmod(len(returns), _TAIL_DENOMINATOR)
    count = whole + int(fractional > 0)
    worst = sorted(returns)[:count]
    tail_sum = sum(worst[:whole])
    if fractional:
        tail_sum += worst[-1] * fractional / _TAIL_DENOMINATOR
    average = tail_sum * _TAIL_DENOMINATOR / len(returns)
    return count, max(0.0, -worst[-1]), max(0.0, -average)


def replay_metrics(
    result: HistoricalResult, cash: Decimal, *, slippage_bps: Decimal, hourly: bool = True
) -> dict[str, int | float | bool | None]:
    equity = [cash, *(mark.equity for mark in result.marks)]
    peak, drawdown = cash, _ZERO
    for value in equity:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)
    net = float(equity[-1] / cash - 1)
    impaired = min(equity) <= 0
    sampled = [cash, *equity[2:]]  # Initial execution friction is included in the first return.
    returns = [float(current / previous - 1) for previous, current in pairwise(sampled) if previous > 0]
    sharpe = sortino = calmar = geometric_calmar = None
    if hourly and not impaired and len(returns) > 1:
        scaled = fmean(returns) * sqrt(_HOURS_PER_YEAR)
        sharpe = _ratio(scaled, stdev(returns))
        downside = sqrt(fmean(min(value, 0) ** 2 for value in returns))
        sortino = _ratio(scaled, downside)
        calmar = _ratio(fmean(returns) * _HOURS_PER_YEAR, float(drawdown))
        geometric_calmar = _geometric_calmar(equity[-1], cash, len(returns), drawdown)
    tail_count, value_at_risk, expected_shortfall = _tail_loss([] if impaired else returns)
    gross = sum((fill.price * fill.quantity for fill in result.fills), _ZERO)
    gross_at_reference = sum((fill.reference_mark * fill.quantity for fill in result.fills), _ZERO)
    friction = sum(
        (
            ((fill.price - fill.reference_mark) if fill.side == "BUY" else (fill.reference_mark - fill.price))
            * fill.quantity
            for fill in result.fills
        ),
        _ZERO,
    )
    commissions = sum((fill.commission for fill in result.fills), _ZERO)
    exposure = [float(mark.gross_notional / mark.equity) for mark in result.marks[:-1] if mark.equity > 0]
    period = "hourly" if hourly else "observation"
    return_risk: dict[str, int | float | None] = {
        f"{period}_return_samples": len(returns),
        f"{period}_var_95": value_at_risk,
        f"{period}_expected_shortfall_95": expected_shortfall,
        f"{period}_tail_observations_95": tail_count,
    }
    if hourly:
        return_risk |= {
            "hourly_sharpe_annualized": sharpe,
            "hourly_sortino_annualized": sortino,
            "calmar_linear_annualized": calmar,
            "calmar_geometric_annualized": geometric_calmar,
        }
    return {
        "filled_orders": sum(order.filled > 0 for order in result.orders),
        "partial_orders": sum(0 < order.filled < order.requested for order in result.orders),
        "unfilled_orders": sum(order.filled == 0 for order in result.orders),
        "net_return": net,
        "max_drawdown": float(drawdown),
        **return_risk,
        "turnover_initial_equity": float(gross / cash),
        "mean_gross_exposure": fmean(exposure) if exposure else None,
        "commission_usdt": float(commissions),
        "funding_cost_usdt": float(sum((mark.funding_cost for mark in result.marks), _ZERO)),
        "execution_friction_usdt": float(friction),
        "modeled_slippage_usdt": float(gross_at_reference * slippage_bps / _BPS),
        "execution_shortfall_bps": float(friction * _BPS / gross_at_reference) if gross_at_reference else None,
        "trade_friction_bps": float((commissions + friction) * _BPS / gross) if gross else None,
        "historical_equity_impaired": impaired,
    } | trade_performance(result, cash)
