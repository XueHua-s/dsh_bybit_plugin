"""Maintenance margin for a single USDT-settled historical account."""

from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class MaintenanceTier:
    notional_limit: Decimal
    maintenance_rate: Decimal
    deduction_usdt: Decimal
    maximum_leverage: Decimal

    def __post_init__(self) -> None:
        if not all(
            item.is_finite()
            for item in (self.notional_limit, self.maintenance_rate, self.deduction_usdt, self.maximum_leverage)
        ) or (
            self.notional_limit <= 0
            or not 0 < self.maintenance_rate < 1
            or not 0 <= self.deduction_usdt < self.notional_limit * self.maintenance_rate
            or self.maximum_leverage < 1
        ):
            raise ValueError("historical_margin_tier_invalid")

    def requirement(self, notional: Decimal) -> Decimal:
        return max(_ZERO, notional * self.maintenance_rate - self.deduction_usdt)


@dataclass(frozen=True, slots=True)
class HistoricalMargin:
    leverage: Decimal
    tiers: tuple[MaintenanceTier, ...]

    def __post_init__(self) -> None:
        if (
            not self.leverage.is_finite()
            or not 1 <= self.leverage <= 200
            or not 1 <= len(self.tiers) <= 128
            or self.tiers[0].deduction_usdt != 0
            or any(
                second.notional_limit <= first.notional_limit
                or second.maintenance_rate < first.maintenance_rate
                or second.maximum_leverage > first.maximum_leverage
                or second.requirement(first.notional_limit) < first.requirement(first.notional_limit)
                for first, second in pairwise(self.tiers)
            )
        ):
            raise ValueError("historical_margin_schedule_invalid")

    def _tier(self, notional: Decimal) -> MaintenanceTier | None:
        return next((item for item in self.tiers if notional <= item.notional_limit), None)

    def allows_opening(self, notional: Decimal) -> bool:
        tier = self._tier(notional)
        return tier is not None and self.leverage <= tier.maximum_leverage

    def requirement(self, notional: Decimal, taker_fee: Decimal) -> Decimal:
        tier = self._tier(notional)
        if tier is None:
            raise ValueError("historical_margin_tier_coverage_exceeded")
        return tier.requirement(notional) + notional * taker_fee


@dataclass(frozen=True, slots=True)
class HistoricalLiquidation:
    timestamp_ns: int
    mark_price: Decimal
    position: Decimal
    equity: Decimal
    maintenance_and_close_fee: Decimal
