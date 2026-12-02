"""Train frozen Double Q policies and compare them in the native replay."""

from dataclasses import asdict, dataclass
from decimal import Decimal
from hashlib import sha256
from importlib.metadata import version
from importlib.resources import files
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_strategies.rl import TARGETS, DoubleQPolicy, FitSettings, TrainingStep, fit_double_q

from .research_history import HistoricalInput, ReplayWindow, _split_windows, artifact_digest, replay_research_targets
from .research_metrics import execution_trace

_BASIS_POINTS = Decimal(10_000)
_SHORT_THRESHOLD = Decimal("0.001")
_MEDIUM_THRESHOLD = Decimal("0.0035")
_ZERO = Decimal(0)
_MAX_TARGET = Decimal(str(TARGETS[-1]))
_POLICY_SOURCES = {
    "quant_engine": ("research_rl.py", "research_history.py", "research_metrics.py", "research_trade_performance.py"),
    "quant_execution": ("historical.py", "fixtures.py"),
    "quant_strategies": ("rl/__init__.py",),
}


class RLStudySpec(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    format_version: Literal[1]
    seed: Annotated[int, Field(ge=0, le=2**32 - 1)] = 1729
    training_bars: Annotated[int, Field(ge=64, le=2048)] = 512
    training_passes: Annotated[int, Field(ge=1, le=64)] = 48
    learning_rate: Annotated[float, Field(gt=0, le=1)] = 0.08
    discount: Annotated[float, Field(ge=0, lt=1)] = 0.90
    exploration: Annotated[float, Field(gt=0, le=1)] = 0.20


@dataclass(frozen=True, slots=True)
class _Training:
    start_ms: int
    last_outcome_ms: int
    signal_cutoff_ms: int
    transition_count: int
    transitions_sha256: str
    policy: DoubleQPolicy


def _bucket(change: Decimal, deadband: Decimal) -> int:
    return int(change > deadband) - int(change < -deadband) + 1


def _market_state(job: HistoricalInput, index: int) -> int:
    candles = job.candles
    seen = index - job.costs.delay_hours - 1
    close = candles[seen].close
    short = close / candles[seen - 1].close - 1
    medium = close / candles[seen - 8].close - 1
    return 3 * _bucket(short, _SHORT_THRESHOLD) + _bucket(medium, _MEDIUM_THRESHOLD)


def _fit(job: HistoricalInput, spec: RLStudySpec, start: int, rates: dict[int, Decimal]) -> _Training:
    candles, costs = job.candles, job.costs
    cutoff = start - costs.delay_hours
    stop = cutoff - 1
    first = max(costs.delay_hours + 9, stop - spec.training_bars)
    if stop - first < 64:
        raise ValueError("rl_study_insufficient_purged_training")
    transitions = tuple(
        TrainingStep(
            _market_state(job, index),
            float(candles[index + 1].open / candles[index].open - 1),
            float(rates.get(candles[index].start_ms, _ZERO)),
        )
        for index in range(first, stop)
    )
    cost = (costs.taker_fee_bps + costs.half_spread_bps + costs.slippage_bps + costs.market_impact_bps) / _BASIS_POINTS
    settings = FitSettings(
        spec.learning_rate,
        spec.discount,
        spec.exploration,
        spec.training_passes,
        spec.seed,
        float(costs.exposure_fraction),
        float(cost),
    )
    return _Training(
        candles[first].start_ms,
        candles[stop].start_ms,
        candles[cutoff].start_ms,
        len(transitions),
        artifact_digest(tuple(map(asdict, transitions))),
        fit_double_q(transitions, settings),
    )


def _evaluate(job: HistoricalInput, window: ReplayWindow, training: _Training) -> dict[str, object]:
    candles = job.candles
    indices = range(window.first, window.end)
    chosen = training.policy.targets(tuple(_market_state(job, index) for index in indices))
    targets = dict(zip(indices, (Decimal(str(target)) for target in chosen), strict=True))
    policy_evidence, policy_trace = replay_research_targets(job, window, targets)
    flat, _ = replay_research_targets(job, window, dict.fromkeys(indices, _ZERO))
    constant, _ = replay_research_targets(job, window, dict.fromkeys(indices, _MAX_TARGET))
    fit = asdict(training)
    return {
        "phase": window.phase,
        "start_ms": candles[window.first].start_ms,
        "end_ms": candles[window.end].start_ms,
        "samples": len(indices),
        "fit": fit,
        "fit_sha256": artifact_digest(fit),
        "target_exposures": chosen,
        "policy": asdict(policy_evidence),
        "policy_trace": execution_trace(policy_trace),
        "always_flat": asdict(flat),
        "constant_target": asdict(constant),
    }


def run_rl_study(job: HistoricalInput, spec: RLStudySpec, archive_bytes_sha256: str) -> dict[str, object]:
    job.require_closed()
    funding = {settlement.timestamp_ms: settlement.rate for settlement in job.funding}
    fits: dict[int, _Training] = {}
    windows = []
    for window in _split_windows(job):
        if window.first not in fits:
            fits[window.first] = _fit(job, spec, window.first, funding)
        windows.append(_evaluate(job, window, fits[window.first]))
    report: dict[str, object] = {
        "format_version": 1,
        "method": "tabular_double_q",
        "symbol": job.symbol,
        "dataset_version": job.dataset_version,
        "source": job.source,
        "archive_bytes_sha256": archive_bytes_sha256,
        "assumptions": job.model_dump(mode="json", include={"instrument", "costs", "splits", "funding_interval_hours"}),
        "spec": spec.model_dump(mode="json"),
        "allowed_targets": TARGETS,
        "engine": "nautilus_trader",
        "engine_version": version("nautilus_trader"),
        "implementation_sha256": artifact_digest(
            {
                f"{package}/{name}": sha256(files(package).joinpath(name).read_bytes()).hexdigest()
                for package, names in _POLICY_SOURCES.items()
                for name in names
            }
        ),
        "research_only": True,
        "deployment_eligible": False,
        "windows": windows,
    }
    return report | {"artifact_sha256": artifact_digest(report)}
