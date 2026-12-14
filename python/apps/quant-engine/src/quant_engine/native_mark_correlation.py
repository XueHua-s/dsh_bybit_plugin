"""Paired correlations using the same fully closed mark-price hours."""

from decimal import ROUND_UP, Context, Decimal, localcontext
from itertools import combinations, pairwise

from quant_execution.bybit_risk_reference import MARK_CANDLE_COUNT, MARK_HOUR_MS, SymbolRiskReference
from quant_risk.models import Correlation

from .bybit_session import BybitSessionUnavailable


def mark_correlations(references: tuple[SymbolRiskReference, ...], now_ms: int) -> tuple[Correlation, ...]:
    if len(references) < 2:
        return ()
    end = (now_ms // MARK_HOUR_MS) * MARK_HOUR_MS
    timestamps = tuple(range(end - MARK_HOUR_MS * MARK_CANDLE_COUNT, end, MARK_HOUR_MS))
    with localcontext(Context(prec=80)):
        centered = {}
        for reference in references:
            closes = reference.mark_closes
            if tuple(candle.start_at_ms for candle in closes) != timestamps or any(
                candle.price <= 0 for candle in closes
            ):
                raise BybitSessionUnavailable("native_mark_history_stale_or_unaligned")
            returns = tuple(current.price / previous.price - 1 for previous, current in pairwise(closes))
            mean = sum(returns, Decimal(0)) / len(returns)
            centered[reference.symbol] = tuple(value - mean for value in returns)

        correlations = []
        for first, second in combinations(sorted(centered), 2):
            left, right = centered[first], centered[second]
            squares = sum(value * value for value in left) * sum(value * value for value in right)
            if squares == 0:
                raise BybitSessionUnavailable("native_mark_correlation_undefined")
            coefficient = sum(a * b for a, b in zip(left, right, strict=True)) / Decimal(squares).sqrt()
            bounded = min(Decimal(1), max(Decimal(-1), coefficient))
            correlations.append(
                Correlation(first, second, bounded.quantize(Decimal("0.000000000000000001"), rounding=ROUND_UP))
            )
        return tuple(correlations)
