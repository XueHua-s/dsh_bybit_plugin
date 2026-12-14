"""Development-only combinatorial purging and native out-of-sample paths."""

from dataclasses import asdict, dataclass
from decimal import Decimal
from importlib.metadata import version
from importlib.resources import files
from itertools import combinations
from math import comb
from statistics import median
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_execution.bybit_klines import HOUR_MS

from .research_evaluation import implementation_digest
from .research_history import (
    HistoricalInput,
    HistoricalReplay,
    ReplayWindow,
    artifact_digest,
    market_input_digests,
    replay_research_targets,
)
from .research_model_study import _PERIOD, _fit, _Sample, _sample, _score
from .strategy_selector import MIN_OOS_SAMPLE_COUNT

_ZERO = Decimal(0)
_FACTOR_LOOKBACK_HOURS = _PERIOD + 1


class CpcvSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    format_version: Literal[1]
    horizon_hours: Annotated[int, Field(ge=1, le=12)]
    penalty: Annotated[float, Field(gt=0, le=100, allow_inf_nan=False)]
    groups: Annotated[int, Field(ge=4, le=8)]
    test_groups: Annotated[int, Field(ge=2, le=3)]
    embargo_hours: Annotated[int, Field(ge=0, le=48)]


@dataclass(frozen=True, slots=True)
class _Group:
    first: int
    end: int
    rows: tuple[_Sample, ...]

    def test_span(self) -> tuple[int, int]:
        # Hourly samples' closed information intervals overlap throughout a group.
        return self.rows[0].cutoff_ms, self.rows[-1].label_end_ms


@dataclass(frozen=True, slots=True)
class _PredictionBlock:
    split: int
    forecasts: tuple[Decimal, ...]


def _groups(job: HistoricalInput, spec: CpcvSpec) -> tuple[_Group, ...]:
    first = job.first_replay_index
    holdout_first = len(job.candles) - 1 - job.splits.holdout_bars
    last_exclusive = holdout_first - job.costs.delay_hours - spec.horizon_hours
    group_size, remainder = divmod(last_exclusive - first, spec.groups)
    if group_size < 1:
        raise ValueError("cpcv_development_groups_empty")
    groups = []
    for index in range(spec.groups):
        end = first + group_size + int(index < remainder)
        groups.append(_Group(first, end, tuple(_sample(job, i, spec.horizon_hours) for i in range(first, end))))
        first = end
    return tuple(groups)


def _train(
    groups: tuple[_Group, ...], test_ids: tuple[int, ...], embargo_ms: int
) -> tuple[tuple[_Sample, ...], dict[str, object]]:
    spans = tuple(groups[index].test_span() for index in test_ids)
    rows: list[_Sample] = []
    entries: list[int] = []
    purged = embargoed = feature_purged = 0
    for index, group in enumerate(groups):
        if index in test_ids:
            continue
        for entry, row in enumerate(group.rows, start=group.first):
            if any(row.cutoff_ms <= end and start <= row.label_end_ms for start, end in spans):
                purged += 1
            elif any(end < row.cutoff_ms <= end + embargo_ms for _, end in spans):
                embargoed += 1
            elif any(end < row.cutoff_ms <= end + _FACTOR_LOOKBACK_HOURS * HOUR_MS for _, end in spans):
                # A later training cutoff can still derive features from tested prices.
                feature_purged += 1
            else:
                rows.append(row)
                entries.append(entry)
    if len(rows) < MIN_OOS_SAMPLE_COUNT:
        raise ValueError("cpcv_training_after_purge_too_small")
    return tuple(rows), {
        "rows": len(rows),
        "purged_rows": purged,
        "embargoed_rows": embargoed,
        "feature_overlap_rows": feature_purged,
        "retained_entry_indices": entries,
        "samples_sha256": artifact_digest([asdict(row) for row in rows]),
    }


def _path_reports(
    job: HistoricalInput,
    groups: tuple[_Group, ...],
    buckets: list[list[_PredictionBlock]],
    path_count: int,
    threshold: Decimal,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    if any(len(bucket) != path_count for bucket in buckets):
        raise ValueError("cpcv_incomplete_path_assignment")
    rows = tuple(row for group in groups for row in group.rows)
    window = ReplayWindow("cpcv_development", groups[0].first, groups[-1].end)
    paths: list[dict[str, object]] = []
    maes: list[Decimal] = []
    returns: list[float] = []
    for path, blocks in enumerate(zip(*buckets, strict=True)):
        forecasts = tuple(prediction for block in blocks for prediction in block.forecasts)
        _, measures = _score(rows, forecasts)
        targets = {
            entry: prediction.compare(_ZERO) if abs(prediction) > threshold else _ZERO
            for entry, prediction in enumerate(forecasts, start=window.first)
        }
        native, _ = replay_research_targets(job, window, targets)
        mae, net = measures["mae_bps"], native.metrics["net_return"]
        if not isinstance(mae, Decimal) or not isinstance(net, float):
            raise TypeError("cpcv_path_metrics_invalid")
        maes.append(mae)
        returns.append(net)
        paths.append(
            {
                "path": path,
                "split_by_group": [block.split for block in blocks],
                "forecasts_bps": forecasts,
                "forecast_metrics": measures,
                "native": asdict(native),
            }
        )
    baseline, _ = HistoricalReplay(job, "alpha158_subset", through_index=window.end).measure(window)
    return paths, {
        "forecast_mae_bps": {"min": min(maes), "median": median(maes), "max": max(maes)},
        "net_return": {"min": min(returns), "median": median(returns), "max": max(returns)},
        "native_factor_baseline": asdict(baseline),
    }


def run_cpcv(job: HistoricalInput, spec: CpcvSpec) -> dict[str, object]:
    """Fit every test-group combination and replay its assembled forecast paths."""
    job.require_closed()
    groups = _groups(job, spec)
    buckets: list[list[_PredictionBlock]] = [[] for _ in groups]
    penalty = Decimal(str(spec.penalty))
    splits = []
    for split, test_ids in enumerate(combinations(range(spec.groups), spec.test_groups)):
        train, training_report = _train(groups, test_ids, spec.embargo_hours * HOUR_MS)
        model = _fit(train, penalty)
        for index in test_ids:
            forecasts = tuple(model.predict(row.inputs) for row in groups[index].rows)
            buckets[index].append(_PredictionBlock(split, forecasts))
        splits.append(
            {
                "split": split,
                "test_groups": test_ids,
                "test_information_spans_ms": [groups[index].test_span() for index in test_ids],
                "training": training_report,
                "fit_sha256": artifact_digest(asdict(model)),
            }
        )

    costs = job.costs
    threshold = 2 * (costs.taker_fee_bps + costs.half_spread_bps + costs.slippage_bps + costs.market_impact_bps)
    count = comb(spec.groups - 1, spec.test_groups - 1)
    paths, distribution = _path_reports(job, groups, buckets, count, threshold)
    holdout_first = len(job.candles) - 1 - job.splits.holdout_bars
    package = files("quant_engine")
    report: dict[str, object] = {
        "format_version": 1,
        "purpose": "research_cpcv_diagnostic",
        "method": "ridge_alpha158_cpcv_development_v1",
        "symbol": job.symbol,
        "dataset_version": job.dataset_version,
        "source": job.source,
        **market_input_digests(job),
        "model_code_sha256": artifact_digest(
            {
                name: package.joinpath(name).read_text(encoding="utf-8")
                for name in ("research_cpcv.py", "research_model_study.py", "research_ridge.py")
            }
        ),
        "feature_code_sha256": implementation_digest(),
        "engine": "nautilus_trader",
        "engine_version": version("nautilus_trader"),
        "spec": spec.model_dump(),
        "signal_delay_hours": costs.delay_hours,
        "factor_lookback_hours": _FACTOR_LOOKBACK_HOURS,
        "prediction_deadband_bps": threshold,
        "final_holdout_first_signal_cutoff_ms": job.candles[holdout_first - costs.delay_hours].start_ms,
        "groups": [
            {
                "group": index,
                "first_entry_index": group.first,
                "end_entry_index_exclusive": group.end,
                "first_entry_ms": group.rows[0].entry_ms,
                "samples": len(group.rows),
                "information_span_ms": group.test_span(),
            }
            for index, group in enumerate(groups)
        ],
        "splits": splits,
        "paths": paths,
        "distribution": distribution,
    }
    return report | {"artifact_sha256": artifact_digest(report)}
