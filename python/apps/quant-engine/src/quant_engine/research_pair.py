"""Run a frozen or rolling two-contract statistical arbitrage study."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
from hashlib import sha256
from importlib.metadata import version
from importlib.resources import files
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import Field, model_validator
from quant_execution.bybit_klines import HOUR_MS, WINDOW
from quant_execution.pair_replay import PairLeg, PairLimits, PairReplay, PairStep, replay_pair

from .bybit_operator_frame import parse_json_object
from .research_evaluation import OpaqueRef
from .research_files import read_file
from .research_history import (
    HistoricalInput,
    ReplayWindow,
    _replay_instrument,
    _split_windows,
    _step_book,
    artifact_digest,
)
from .research_venue_archive import ArchiveModel

if TYPE_CHECKING:
    from quant_strategies.statistical_pair import PairFit

PAIR_STRATEGY_ID = "statistical_arbitrage"
PAIR_STRATEGY_VERSION = "0.1.0"
PAIR_SOURCE_FILES = {
    "quant_engine": ("research_history.py", "research_pair.py"),
    "quant_execution": ("pair_replay.py", "fixtures.py"),
    "quant_strategies": ("statistical_pair.py",),
}
_NS_PER_MS = 1_000_000
_ZERO = Decimal(0)


class PairParameters(ArchiveModel):
    calibration_bars: Annotated[int, Field(ge=64, le=WINDOW)] = WINDOW
    significance: Annotated[float, Field(gt=0, le=0.1)] = 0.05
    entry_z: Annotated[float, Field(gt=0, lt=20)] = 2.0
    exit_z: Annotated[float, Field(ge=0, lt=20)] = 0.5
    stop_z: Annotated[float, Field(gt=0, lt=100)] = 4.0
    max_holding_bars: Annotated[int, Field(ge=1, le=1024)] = 48

    @model_validator(mode="after")
    def validate_bands(self) -> Self:
        if not self.exit_z < self.entry_z < self.stop_z:
            raise ValueError("pair_score_bands_invalid")
        return self


class PairReplayInput(ArchiveModel):
    format_version: Literal[1] = 1
    dataset_version: OpaqueRef
    dependent: HistoricalInput
    hedge: HistoricalInput
    parameters: PairParameters

    @model_validator(mode="after")
    def validate_alignment(self) -> Self:
        one, two = self.dependent, self.hedge
        one.require_closed()
        two.require_closed()
        if (
            one.symbol == two.symbol
            or one.source != two.source
            or one.splits != two.splits
            or one.costs.delay_hours != two.costs.delay_hours
            or one.costs.initial_cash != two.costs.initial_cash
            or one.costs.exposure_fraction != two.costs.exposure_fraction
            or tuple(candle.start_ms for candle in one.candles) != tuple(candle.start_ms for candle in two.candles)
        ):
            raise ValueError("pair_research_contracts_unaligned")
        return self


def read_pair_archive(path: Path) -> tuple[PairReplayInput, str]:
    encoded = read_file(path, 8_388_608)
    parse_json_object(encoded)
    return PairReplayInput.model_validate_json(encoded), sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class _Calibration:
    first: int
    stop: int
    fit: PairFit


def _calibrate(job: PairReplayInput, replay_start: int) -> _Calibration:
    from quant_strategies.statistical_pair import fit_pair

    one, two = job.dependent, job.hedge
    stop = replay_start - one.costs.delay_hours
    first = stop - job.parameters.calibration_bars
    fit = fit_pair(
        [float(row.close) for row in one.candles[first:stop]],
        [float(row.close) for row in two.candles[first:stop]],
        job.parameters.significance,
    )
    return _Calibration(first, stop, fit)


def _legs(series: HistoricalInput) -> tuple[PairLeg, ...]:
    funding = {point.timestamp_ms: point.rate for point in series.funding}
    return tuple(
        PairLeg(_step_book(series, index), candle.open, funding.get(candle.start_ms, _ZERO))
        for index, candle in enumerate(series.candles)
        if index > 0
    )


def _metrics(result: PairReplay, initial_cash: Decimal) -> dict[str, object]:
    marks, orders, fills = result.marks, result.orders, result.fills
    peak, drawdown = initial_cash, _ZERO
    for mark in marks:
        peak = max(peak, mark.equity)
        drawdown = max(drawdown, (peak - mark.equity) / peak)
    terminal = marks[-1]
    return {
        "net_return": float(terminal.equity / initial_cash - 1),
        "max_drawdown": float(drawdown),
        "orders": len(orders),
        "filled_orders": sum(order.filled > 0 for order in orders),
        "partial_orders": sum(0 < order.filled < order.requested for order in orders),
        "hedge_groups": len({order.group for order in orders if order.purpose == "entry"}),
        "imbalance_groups": len({mark.group for mark in marks if mark.phase == "recovering"}),
        "imbalance_duration_ms": sum(
            (right.timestamp_ns - left.timestamp_ns) // _NS_PER_MS
            for left, right in pairwise(marks)
            if left.phase == "recovering"
        ),
        "peak_hedge_residual_usdt": max(mark.hedge_residual_usdt for mark in marks),
        "peak_gross_notional_usdt": max(mark.gross_notional for mark in marks),
        "commission_usdt": sum((fill.commission for fill in fills), _ZERO),
        "funding_cost_usdt_by_leg": (
            sum((mark.funding_cost[0] for mark in marks), _ZERO),
            sum((mark.funding_cost[1] for mark in marks), _ZERO),
        ),
        "terminal_quantities": terminal.quantities,
        "terminal_equity_usdt": terminal.equity,
        "terminal_group_phase": terminal.phase,
        "terminal_imbalance": terminal.phase == "recovering",
    }


def _measure(
    job: PairReplayInput,
    window: ReplayWindow,
    calibration: _Calibration,
    legs: tuple[tuple[PairLeg, ...], tuple[PairLeg, ...]],
) -> tuple[dict[str, object], dict[str, object]]:
    one, two, cfg = job.dependent, job.hedge, job.parameters
    fit, delay = calibration.fit, one.costs.delay_hours
    steps = []
    for index in range(window.first, window.end + 1):
        seen = index - delay - 1
        score = (
            None if index == window.end else fit.score(float(one.candles[seen].close), float(two.candles[seen].close))
        )
        steps.append(PairStep((legs[0][index - 1], legs[1][index - 1]), score))
    limits = PairLimits(
        one.costs.initial_cash,
        one.costs.exposure_fraction,
        cfg.entry_z,
        cfg.exit_z,
        cfg.stop_z,
        cfg.max_holding_bars,
    )
    beta = Decimal(str(fit.beta)) if fit.qualified else None
    result = replay_pair((_replay_instrument(one), _replay_instrument(two)), tuple(steps), limits, beta)
    trace = asdict(result)
    summary = {
        "phase": window.phase,
        "start_ms": one.candles[window.first].start_ms,
        "end_ms": one.candles[window.end].start_ms,
        "samples": window.end - window.first,
        "score_ready_samples": sum(step.score is not None for step in steps),
        "calibration_first_ms": one.candles[calibration.first].start_ms,
        "calibration_end_ms": one.candles[calibration.stop - 1].start_ms + HOUR_MS,
        "calibration": asdict(fit),
        "metrics": _metrics(result, limits.initial_cash),
        "trace_sha256": artifact_digest(trace),
    }
    return summary, trace


def pair_implementation_digest() -> str:
    return artifact_digest(
        {
            f"{package}/{name}": sha256(files(package).joinpath(name).read_bytes()).hexdigest()
            for package, names in PAIR_SOURCE_FILES.items()
            for name in names
        }
    )


def pair_legs(job: PairReplayInput) -> list[dict[str, object]]:
    return [
        {
            "role": role,
            "symbol": series.symbol,
            "dataset_version": series.dataset_version,
            "archive_sha256": artifact_digest(series.model_dump(mode="json")),
            "instrument": series.instrument.model_dump(mode="json"),
            "costs": series.costs.model_dump(mode="json"),
            "funding_interval_hours": series.funding_interval_hours,
        }
        for role, series in (("dependent", job.dependent), ("hedge", job.hedge))
    ]


def pair_estimator(job: PairReplayInput) -> dict[str, object]:
    from quant_strategies.statistical_pair import PAIR_TEST_LAGS

    return {
        "name": "augmented_engle_granger",
        "statsmodels_version": version("statsmodels"),
        "fixed_lags": PAIR_TEST_LAGS,
        "unit_root_lag_selection": "BIC",
        "unit_root_max_lags": PAIR_TEST_LAGS,
        "trend": "constant",
        "parameters": job.parameters.model_dump(mode="json"),
    }


def run_pair_study(job: PairReplayInput) -> dict[str, object]:
    one, two = job.dependent, job.hedge
    legs = _legs(one), _legs(two)
    frozen = _calibrate(job, one.first_replay_index)
    summaries, trace = [], {}
    for window in _split_windows(one):
        calibration = _calibrate(job, window.first) if window.phase == "walk_forward" else frozen
        summary, trace = _measure(job, window, calibration, legs)
        summaries.append(summary)
    return {
        "strategy_id": PAIR_STRATEGY_ID,
        "version": PAIR_STRATEGY_VERSION,
        "dataset_version": job.dataset_version,
        "source": one.source,
        "legs": pair_legs(job),
        "pair_input_sha256": artifact_digest(job.model_dump(mode="json")),
        "implementation_sha256": pair_implementation_digest(),
        "engine": "nautilus_trader",
        "engine_version": version("nautilus_trader"),
        "estimator": pair_estimator(job),
        "research_only": True,
        "deployment_eligible": False,
        "windows": summaries,
        "final_trace": trace,
    }
