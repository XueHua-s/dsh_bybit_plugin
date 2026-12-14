"""Gross account stress for supported Bybit cross-margin derivatives."""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Context, Decimal, localcontext

from quant_execution.bybit_risk_reference import SymbolRiskReference

from .bybit_session import BybitSessionUnavailable

_STRESS_UNITS = 100_000_000


@dataclass(frozen=True)
class StressLeg:
    symbol: str
    notional: Decimal
    immediate_loss: Decimal
    fee_and_funding: Decimal


def covered_adverse_move(
    margin: Decimal, legs: tuple[StressLeg, ...], references: dict[str, SymbolRiskReference]
) -> Decimal:
    """Find the largest covered common adverse shock on a downward-rounded grid."""
    with localcontext(Context(prec=100, rounding=ROUND_CEILING)):
        totals: dict[str, StressLeg] = {}
        for leg in legs:
            prior = totals.get(leg.symbol)
            totals[leg.symbol] = (
                leg
                if prior is None
                else StressLeg(
                    leg.symbol,
                    prior.notional + leg.notional,
                    prior.immediate_loss + leg.immediate_loss,
                    prior.fee_and_funding + leg.fee_and_funding,
                )
            )

        def covered(units: int) -> bool:
            shock = Decimal(units) / _STRESS_UNITS
            cost = Decimal(0)
            for symbol, total in totals.items():
                reference = references[symbol]
                stressed = total.notional * (1 + shock)
                tier = next((tier for tier in reference.tiers if stressed <= tier.notional_limit), None)
                if tier is None or reference.venue_leverage > tier.max_leverage:
                    return False
                cost += (
                    total.immediate_loss
                    + total.notional * shock
                    + total.fee_and_funding * (1 + shock)
                    + stressed * tier.maintenance_rate
                )
            return cost < margin

        if not covered(0):
            raise BybitSessionUnavailable("native_stress_margin_unavailable")
        low, high = 0, _STRESS_UNITS + 1
        while high - low > 1:
            middle = (low + high) // 2
            if covered(middle):
                low = middle
            else:
                high = middle
        if low == 0:
            raise BybitSessionUnavailable("native_stress_margin_unavailable")
        return Decimal(low) / _STRESS_UNITS
