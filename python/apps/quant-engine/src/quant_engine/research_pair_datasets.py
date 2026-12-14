"""Bind one sealed pair to Strategy Center and its durable native report."""

from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

from quant_execution.bybit_klines import HOUR_MS, WINDOW
from quant_strategies.metadata import ConfigField, LifecycleStatus, Market, StrategyMetadata, ValidationStatus

from .bybit_operator_frame import require_object
from .research_history import artifact_digest
from .research_pair import (
    PAIR_STRATEGY_ID,
    PAIR_STRATEGY_VERSION,
    PairParameters,
    PairReplayInput,
    pair_estimator,
    pair_legs,
    read_pair_archive,
    run_pair_study,
)
from .research_strategy_models import StrategyMetric, StrategyPairDataset, StrategyRef, StrategyReplay, StrategyWindow
from .research_strategy_reports import StrategyMeasurement
from .strategy_registry import StrategyRecord, StrategyRegistry

_DEFAULTS = PairParameters().model_dump()
PAIR_DEFAULTS_SHA256 = artifact_digest(_DEFAULTS)
_METADATA = StrategyMetadata(
    strategy_id=PAIR_STRATEGY_ID,
    name="Statistical Arbitrage",
    version=PAIR_STRATEGY_VERSION,
    source_repository="internal://bybit-quant",
    source_commit=None,
    license="MIT",
    supported_markets=(Market.LINEAR,),
    supported_instruments=("ALL",),
    timeframes=("1h",),
    required_features=("aligned_hourly_candles", "settled_funding", "pair_cointegration"),
    warmup_period=WINDOW,
    configuration_schema=(
        ConfigField("calibration_bars", "integer", minimum=64, maximum=WINDOW),
        ConfigField("significance", "number", minimum=0, maximum=0.1),
        ConfigField("entry_z", "number", minimum=0, maximum=20),
        ConfigField("exit_z", "number", minimum=0, maximum=20),
        ConfigField("stop_z", "number", minimum=0, maximum=100),
        ConfigField("max_holding_bars", "integer", minimum=1, maximum=1024),
    ),
    entry_conditions=("Qualified cointegrating spread crosses its entry band",),
    exit_conditions=("Spread convergence, score stop, holding expiry, or hedge imbalance",),
    target_exposure="Two opposing USDT perpetual legs sized from the fitted hedge coefficient",
    risk_constraints=("Shared fee-aware gross budget", "Reduce-only recovery for unmatched fills"),
    backtest_metrics=(),
    validation_status=ValidationStatus.NOT_STARTED,
    current_status=LifecycleStatus.RESEARCH,
)


def register_pair_strategy(registry: StrategyRegistry) -> StrategyRecord:
    return registry.register(_METADATA, _DEFAULTS)


def pair_metrics_code_digest() -> str:
    return sha256(files("quant_engine").joinpath("research_pair_datasets.py").read_bytes()).hexdigest()


def _window_metrics(summary: dict[str, object]) -> tuple[StrategyMetric, ...]:
    metrics = dict(require_object(summary["metrics"]))
    calibration = require_object(summary["calibration"])
    quantities = metrics.pop("terminal_quantities")
    funding = metrics.pop("funding_cost_usdt_by_leg")
    if not isinstance(quantities, tuple) or not isinstance(funding, tuple):
        raise TypeError("pair_replay_missing_leg_metrics")
    metrics.pop("terminal_group_phase")
    metrics.update(
        terminal_dependent_quantity=quantities[0],
        terminal_hedge_quantity=quantities[1],
        dependent_funding_cost_usdt=funding[0],
        hedge_funding_cost_usdt=funding[1],
        pair_qualified=calibration["qualified"],
        pair_hedge_coefficient=calibration["beta"],
        pair_intercept=calibration["alpha"],
        pair_residual_mean=calibration["mean"],
        pair_residual_scale=calibration["scale"],
        cointegration_statistic=calibration["cointegration_statistic"],
        cointegration_p_value=calibration["cointegration_p_value"],
    )
    return tuple(StrategyMetric.model_validate({"name": name, "value": value}) for name, value in metrics.items())


@dataclass(frozen=True, slots=True)
class PairDataset:
    manifest: StrategyPairDataset
    _job: PairReplayInput

    def compare(self, refs: tuple[StrategyRef, ...]) -> tuple[StrategyMeasurement, ...]:
        if refs != (StrategyRef(strategy_id=PAIR_STRATEGY_ID, version=PAIR_STRATEGY_VERSION),):
            raise ValueError("pair_replay_strategy_mismatch")
        report = run_pair_study(self._job)
        assumptions = self._assumptions(report)
        raw_windows = report["windows"]
        if not isinstance(raw_windows, list):
            raise TypeError("pair_replay_missing_windows")
        scope = (
            self.manifest.model_dump(mode="json"),
            report["implementation_sha256"],
            report["engine_version"],
            PAIR_DEFAULTS_SHA256,
            pair_metrics_code_digest(),
        )
        windows = tuple(self._window(require_object(item), scope) for item in raw_windows)
        replay = StrategyReplay.model_validate(
            {
                **refs[0].model_dump(),
                "engine": report["engine"],
                "engine_version": report["engine_version"],
                "implementation_sha256": report["implementation_sha256"],
                "defaults_sha256": PAIR_DEFAULTS_SHA256,
                "metrics_code_sha256": scope[-1],
                "windows": windows,
            }
        )
        return (StrategyMeasurement(replay, assumptions, require_object(report["final_trace"])),)

    def _assumptions(self, report: dict[str, object]) -> dict[str, object]:
        assumptions = {field: report[field] for field in ("legs", "estimator", "pair_input_sha256")}
        if artifact_digest(assumptions) != self.manifest.assumptions_sha256:
            raise ValueError("pair_replay_assumptions_changed")
        return assumptions

    @staticmethod
    def _window(summary: dict[str, object], scope: tuple[object, ...]) -> StrategyWindow:
        return StrategyWindow.model_validate(
            {
                **{name: summary[name] for name in ("phase", "start_ms", "end_ms", "samples", "trace_sha256")},
                "signal_ready_samples": summary["score_ready_samples"],
                "train_start_ms": summary["calibration_first_ms"],
                "train_end_ms": summary["calibration_end_ms"],
                "artifact_sha256": artifact_digest([scope, summary]),
                "metrics": _window_metrics(summary),
            }
        )


def _load_archive(path: Path) -> PairDataset:
    job, digest = read_pair_archive(path)
    one, two = job.dependent, job.hedge
    legs, estimator = pair_legs(job), pair_estimator(job)
    assumptions = {
        "legs": legs,
        "estimator": estimator,
        "pair_input_sha256": artifact_digest(job.model_dump(mode="json")),
    }
    return PairDataset(
        StrategyPairDataset(
            kind="paired_candles",
            dataset_version=job.dataset_version,
            symbol=one.symbol,
            hedge_symbol=two.symbol,
            source=one.source,
            candles=len(one.candles),
            first_bar_ms=one.candles[0].start_ms,
            last_close_ms=one.candles[-1].start_ms + HOUR_MS,
            replay_start_ms=one.candles[one.first_replay_index].start_ms,
            delay_hours=one.costs.delay_hours,
            calibration_bars=job.parameters.calibration_bars,
            archive_bytes_sha256=digest,
            dependent_data_sha256=str(legs[0]["archive_sha256"]),
            hedge_data_sha256=str(legs[1]["archive_sha256"]),
            assumptions_sha256=artifact_digest(assumptions),
            statsmodels_version=str(estimator["statsmodels_version"]),
            strategy_ids=(PAIR_STRATEGY_ID,),
        ),
        job,
    )


def load_pair_datasets(paths: list[Path]) -> tuple[PairDataset, ...]:
    if len(paths) > 4:
        raise ValueError("too_many_pair_datasets")
    try:
        return tuple(_load_archive(path) for path in paths)
    except (OSError, ValueError) as error:
        raise ValueError("invalid_pair_dataset") from error
