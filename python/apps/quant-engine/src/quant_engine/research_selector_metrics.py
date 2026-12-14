"""Reconcile independent research sleeves without inventing strategy lot attribution."""

from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations, pairwise
from math import sqrt
from statistics import correlation, fmean, stdev

from quant_execution.historical import HistoricalMark, HistoricalResult

from .research_history import WindowEvidence, artifact_digest


@dataclass(frozen=True, slots=True)
class StudySleeve:
    component: str
    evidence: WindowEvidence
    result: HistoricalResult
    cash: Decimal
    slippage_bps: Decimal


def portfolio_evidence(sleeves: list[StudySleeve]) -> dict[str, object]:
    """Sum funded, unrebalanced sleeves; contributions sum to the actual net equity change."""
    if not sleeves or len({tuple(mark.timestamp_ns for mark in item.result.marks) for item in sleeves}) != 1:
        raise ValueError("selector_study_portfolio_unaligned")
    cash = sum((item.cash for item in sleeves), Decimal(0))
    combined = tuple(
        HistoricalMark(
            rows[0].timestamp_ns,
            sum((row.equity for row in rows), Decimal(0)),
            Decimal(0),
            sum((row.gross_notional for row in rows), Decimal(0)),
            sum((row.funding_cost for row in rows), Decimal(0)),
        )
        for rows in zip(*(item.result.marks for item in sleeves), strict=True)
    )
    equity = [cash, *(row.equity for row in combined)]
    peak, peak_index, worst_peak, trough, drawdown = cash, 0, 0, 0, Decimal(0)
    for index, value in enumerate(equity):
        if value > peak:
            peak, peak_index = value, index
        if (peak - value) / peak > drawdown:
            worst_peak, trough, drawdown = peak_index, index, (peak - value) / peak
    # Equity risk can be summed across instruments; order lots cannot. Include
    # opening friction in the first hourly return, as in native replay metrics.
    sampled = [cash, *equity[2:]]
    returns = [float(b / a - 1) for a, b in pairwise(sampled) if a > 0]
    impaired = min(equity) <= 0
    deviation = stdev(returns) if len(returns) > 1 else 0.0
    sharpe = fmean(returns) * sqrt(365 * 24) / deviation if deviation > 0 and not impaired else None
    metrics: dict[str, int | float | bool | None] = {
        "net_return": float(equity[-1] / cash - 1),
        "max_drawdown": float(drawdown),
        "hourly_sharpe_annualized": sharpe,
        "hourly_return_samples": len(returns),
        "mean_gross_exposure": fmean(float(row.gross_notional / row.equity) for row in combined[:-1] if row.equity > 0),
        "historical_equity_impaired": impaired,
    }
    for name in ("filled_orders", "commission_usdt", "funding_cost_usdt", "execution_friction_usdt"):
        metrics[name] = sum(float(item.evidence.metrics[name] or 0) for item in sleeves)
    contributions = []
    for item in sleeves:
        values = [item.cash, *(row.equity for row in item.result.marks)]
        contributions.append(
            {
                "component": item.component,
                "initial_capital_weight": float(item.cash / cash),
                "net_pnl_usdt": float(values[-1] - item.cash),
                "net_return_contribution": float((values[-1] - item.cash) / cash),
                "mean_equity_weight": fmean(
                    float(row / total) for row, total in zip(values, equity, strict=True) if total > 0
                ),
                "mean_gross_weight": fmean(
                    float(row.gross_notional / total.equity)
                    for row, total in zip(item.result.marks, combined, strict=True)
                    if total.equity > 0
                ),
                "portfolio_max_drawdown_contribution": float(
                    (values[worst_peak] - values[trough]) / equity[worst_peak]
                ),
            }
        )
    correlations = []
    for left, right in combinations(sleeves, 2):

        def sleeve_returns(item: StudySleeve) -> list[float]:
            values = [item.cash, *(row.equity for row in item.result.marks[1:])]
            return [float(b / a - 1) for a, b in pairwise(values) if a > 0]

        x, y = sleeve_returns(left), sleeve_returns(right)
        value = correlation(x, y) if len(x) == len(y) and len(x) > 1 and len(set(x)) > 1 and len(set(y)) > 1 else None
        correlations.append({"left": left.component, "right": right.component, "hourly_return_correlation": value})
    return {
        "allocation": "equal_initial_cash_independent_sleeves_no_cross_symbol_rebalancing",
        "initial_cash_usdt": float(cash),
        "metrics": metrics,
        "contributions": contributions,
        "correlations": correlations,
        "equity_curve_sha256": artifact_digest([(row.timestamp_ns, row.equity) for row in combined]),
        "contribution_reconciliation_error_usdt": float(
            sum((item.result.marks[-1].equity - item.cash for item in sleeves), Decimal(0)) - (equity[-1] - cash)
        ),
    }
