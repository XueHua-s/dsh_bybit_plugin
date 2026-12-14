"""An isolated fixed-cash contribution schedule for one replay window."""

from collections.abc import Mapping
from dataclasses import replace
from decimal import ROUND_DOWN, Decimal

from quant_execution.historical import HistoricalStep
from quant_strategies import strategy_settings
from quant_strategies.advanced import DCA


class DcaSchedule:
    def __init__(self, initial_cash: Decimal, allocation: Decimal, settings: Mapping[str, int | float] | None) -> None:
        values = strategy_settings(DCA, settings)
        self.interval_hours = int(values["interval_hours"])
        self.installments = int(values["installments"])
        share = allocation * Decimal(str(values["max_exposure"]))
        self._installment = (initial_cash * share / self.installments).quantize(
            Decimal("0.00000001"), rounding=ROUND_DOWN
        )

    def planned(self, sample_count: int) -> int:
        if not self._installment or not sample_count:
            return 0
        return min(self.installments, 1 + (sample_count - 1) // self.interval_hours)

    def apply(self, steps: tuple[HistoricalStep, ...]) -> tuple[HistoricalStep, ...]:
        slots = range(0, self.planned(len(steps)) * self.interval_hours, self.interval_hours)
        return tuple(
            replace(step, buy_budget=self._installment) if i in slots else step for i, step in enumerate(steps)
        )

    def evidence(self) -> dict[str, object]:
        return {
            "interval_hours": self.interval_hours,
            "installments": self.installments,
            "installment_budget_usdt": format(self._installment, "f"),
            "unspent_installment": "remain_in_cash",
        }
