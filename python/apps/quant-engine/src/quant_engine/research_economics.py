"""Native, after-cost evidence required to promote a strategy into a routing roster.

Version 1 requires a usable held-out result and a strict majority of subsequent
independent folds to establish edge. Research may retain every outcome.
"""

import hashlib
import json
from importlib.metadata import version
from itertools import pairwise
from statistics import fmean
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from .research_history import HistoricalInput, WindowEvidence

_Number = Annotated[float, Field(allow_inf_nan=False)]
_Count = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Decimal = Annotated[str, Field(pattern=r"^[0-9]+(?:\.[0-9]+)?$")]


class _Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class EconomicMeasurement(_Evidence):
    ready_samples: _Count
    filled_orders: _Count
    net_return: _Number
    max_drawdown: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    annualized_hourly_sharpe: _Number | None
    impaired: bool
    trace_sha256: _Digest


class EconomicWindow(_Evidence):
    phase: Literal["backtest", "out_of_sample", "walk_forward", "native"]
    start_ms: _Count
    end_ms: _Count
    samples: Annotated[int, Field(ge=1, le=1_000_000)]
    train_start_ms: _Count | None = None
    train_end_ms: _Count | None = None
    strategy: EconomicMeasurement
    cash: EconomicMeasurement
    passive_long: EconomicMeasurement
    installed_default: EconomicMeasurement | None = None

    def rejection_reasons(self, *, changed: bool = False) -> list[str]:
        """Return deterministic data-only reasons, including abstentions, for one window."""
        actual, cash, passive, baseline = self.strategy, self.cash, self.passive_long, self.installed_default
        reasons = []
        if (
            actual.ready_samples != self.samples
            or actual.impaired
            or actual.filled_orders == 0
            or actual.annualized_hourly_sharpe is None
            or actual.annualized_hourly_sharpe <= 0
            or actual.net_return <= 0
        ):
            reasons.append("no_realized_edge")
        if (
            cash.ready_samples != self.samples
            or cash.filled_orders != 0
            or cash.net_return != 0
            or cash.max_drawdown != 0
            or cash.impaired
            or passive.ready_samples != self.samples
            or passive.filled_orders == 0
            or passive.impaired
        ):
            reasons.append("benchmark_unavailable")
        if actual.net_return <= max(cash.net_return, passive.net_return):
            reasons.append("benchmark_underperformance")
        if changed and (baseline is None or baseline.ready_samples != self.samples or baseline.impaired):
            reasons.append("installed_default_unavailable")
        if changed and baseline is not None and actual.net_return <= baseline.net_return:
            reasons.append("installed_default_underperformance")
        return reasons

    @property
    def informative(self) -> bool:
        actual = self.strategy
        return (
            actual.ready_samples == self.samples
            and not actual.impaired
            and actual.filled_orders > 0
            and actual.annualized_hourly_sharpe is not None
        )


class EconomicEvidence(_Evidence):
    policy_version: Literal[1] = 1
    engine: Literal["nautilus_trader"] = "nautilus_trader"
    engine_version: str
    symbol: str
    data_sha256: _Digest
    cost_model_sha256: _Digest
    initial_cash: _Decimal
    exposure_fraction: _Decimal
    windows: Annotated[list[EconomicWindow], Field(min_length=5, max_length=19)]

    def digest(self) -> str:
        document = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(document.encode("ascii")).hexdigest()

    def require_eligible(self, *, changed: bool) -> None:
        """Reject incomplete comparisons and identify the failed held-out comparison."""
        rows = self.windows
        heldout = rows[1:-1]
        if (
            self.engine_version != version("nautilus_trader")
            or float(self.initial_cash) <= 0
            or not 0 < float(self.exposure_fraction) <= 1
            or [row.phase for row in rows]
            != ["backtest", "out_of_sample", *["walk_forward"] * (len(rows) - 3), "native"]
            or any(left.end_ms > right.start_ms for left, right in pairwise(rows[:-1]))
            or (rows[-1].start_ms, rows[-1].end_ms) != (rows[0].start_ms, rows[-2].end_ms)
            or any(row.end_ms - row.start_ms != row.samples * 3_600_000 for row in rows)
            or any(
                row.train_start_ms is None
                or row.train_end_ms is None
                or not row.train_start_ms < row.train_end_ms <= row.start_ms
                for row in heldout[1:]
            )
        ):
            raise ValueError("strategy_economics_comparison_scope_invalid")
        oos_reasons = heldout[0].rejection_reasons(changed=changed)
        if oos_reasons:
            raise ValueError("strategy_economics_out_of_sample_" + oos_reasons[0])
        folds = heldout[1:]
        reasons = [row.rejection_reasons(changed=changed) for row in folds]
        if any("benchmark_unavailable" in row or "installed_default_unavailable" in row for row in reasons):
            raise ValueError("strategy_economics_walk_forward_benchmark_unavailable")
        if sum(row.informative for row in folds) < 2 or sum(not row for row in reasons) * 2 <= len(folds):
            raise ValueError("strategy_economics_walk_forward_unstable")
        controls = ["cash", "passive_long", *(["installed_default"] if changed else [])]
        for name in controls:
            excess = []
            for row in folds:
                baseline = getattr(row, name)
                if baseline is None:
                    raise ValueError("strategy_economics_walk_forward_benchmark_unavailable")
                excess.append(row.strategy.net_return - baseline.net_return)
            if fmean(excess) <= 0:
                raise ValueError("strategy_economics_walk_forward_mean_" + name + "_underperformance")


def measurement(window: "WindowEvidence") -> dict[str, object]:
    """Project a native window without importing replay machinery at model load."""
    metrics = window.metrics
    return EconomicMeasurement.model_validate(
        {
            "ready_samples": window.signal_ready_samples,
            "filled_orders": metrics["filled_orders"],
            "net_return": metrics["net_return"],
            "max_drawdown": metrics["max_drawdown"],
            "annualized_hourly_sharpe": metrics["hourly_sharpe_annualized"],
            "impaired": metrics["historical_equity_impaired"],
            "trace_sha256": window.trace_sha256,
        }
    ).model_dump(mode="json")


def native_economics(
    job: "HistoricalInput", windows: list["WindowEvidence"], *, defaults: list["WindowEvidence"] | None = None
) -> EconomicEvidence:
    """Replay cash/passive with exactly the strategy's dates, capital, costs and funding."""
    from decimal import Decimal

    from .research_history import ReplayWindow, market_input_digests, replay_research_targets

    rows: list[dict[str, object]] = []
    for index, actual in enumerate(windows):
        first = (actual.start_ms - job.candles[0].start_ms) // 3_600_000
        end = first + actual.samples
        interval = ReplayWindow(actual.phase, first, end)
        cash, _ = replay_research_targets(job, interval, dict.fromkeys(range(first, end), Decimal(0)))
        passive, _ = replay_research_targets(job, interval, dict.fromkeys(range(first, end), Decimal(1)))
        baseline = defaults[index] if defaults is not None else None
        rows.append(
            {
                "phase": actual.phase,
                "start_ms": actual.start_ms,
                "end_ms": actual.end_ms,
                "samples": actual.samples,
                "train_start_ms": actual.train_start_ms,
                "train_end_ms": actual.train_end_ms,
                "strategy": measurement(actual),
                "cash": measurement(cash),
                "passive_long": measurement(passive),
                "installed_default": None if baseline is None else measurement(baseline),
            }
        )
    return EconomicEvidence.model_validate(
        {
            "engine_version": version("nautilus_trader"),
            "symbol": job.symbol,
            **market_input_digests(job),
            "initial_cash": str(job.costs.initial_cash),
            "exposure_fraction": str(job.costs.exposure_fraction),
            "windows": rows,
        }
    )
