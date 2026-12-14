"""Observe one factor without crossing the time boundary of any evaluation partition."""

from statistics import StatisticsError, correlation, fmean

from quant_strategies.alpha158 import QLIB_SOURCE

from .research_evaluation import implementation_digest
from .research_history import HistoricalInput, ReplayWindow, _split_windows, artifact_digest
from .research_lab_models import FactorName, FactorSummary, FactorWindow
from .research_model_study import _FEATURES, _sample
from .research_strategy_models import StrategyDataset


def _measure(
    data: HistoricalInput, window: ReplayWindow, position: int, horizon: int
) -> tuple[FactorWindow, list[dict[str, object]]]:
    # The open that realizes a label must also belong to this partition.
    rows = [_sample(data, entry, horizon) for entry in range(window.first, window.end - horizon)]
    observations: list[dict[str, object]] = [
        {
            "entry_ms": row.entry_ms,
            "cutoff_ms": row.cutoff_ms,
            "label_end_ms": row.label_end_ms,
            "factor_value": str(row.inputs[position]),
            "label_bps": str(row.label_bps),
        }
        for row in rows
    ]
    xs = [float(row.inputs[position]) for row in rows]
    ys = [float(row.label_bps) for row in rows]
    coefficient: float | None = None
    status = "insufficient_samples"
    if len(rows) >= 3:
        try:
            coefficient = correlation(xs, ys)
            status = "observed"
        except StatisticsError:
            status = "constant_series"
    return FactorWindow.model_validate(
        {
            "phase": window.phase,
            "start_ms": data.candles[window.first].start_ms,
            "end_ms": data.candles[window.end].start_ms,
            "samples": len(rows),
            "earliest_cutoff_ms": rows[0].cutoff_ms if rows else None,
            "latest_cutoff_ms": rows[-1].cutoff_ms if rows else None,
            "latest_label_ms": rows[-1].label_end_ms if rows else None,
            "sample_sha256": artifact_digest(observations),
            "status": status,
            "pearson_ic": coefficient,
            "mean_factor": fmean(xs) if rows else None,
            "mean_return_bps": fmean(ys) if rows else None,
        }
    ), observations


def research_factor(
    data: HistoricalInput, archive: StrategyDataset, name: FactorName, horizon: int
) -> tuple[FactorSummary, list[object]]:
    data.require_closed()
    position = _FEATURES.index(name)
    windows = []
    evidence: list[object] = []
    for window in _split_windows(data)[:-1]:
        metrics, rows = _measure(data, window, position, horizon)
        windows.append(metrics)
        evidence.append({"sample_sha256": metrics.sample_sha256, "observations": rows})
    return FactorSummary(
        kind="factor",
        dataset=archive,
        factor=name,
        feature_code_sha256=implementation_digest(),
        observation_delay_hours=data.costs.delay_hours,
        horizon_hours=horizon,
        factor_source=QLIB_SOURCE,
        label="future_open_to_open_return_bps",
        windows=windows,
    ), evidence
