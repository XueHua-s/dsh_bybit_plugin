"""Check the eligibility and path invariants of the offline CPCV report."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from quant_engine.research_cpcv import CpcvSpec, run_cpcv
from quant_engine.research_evaluation import EvaluationReport
from quant_engine.research_history import HistoricalInput, artifact_digest
from quant_execution.bybit_klines import HOUR_MS
from test_research_history import _input

_SPEC = {"format_version": 1, "horizon_hours": 4, "penalty": 1.0, "groups": 6, "test_groups": 2, "embargo_hours": 2}


def _data() -> dict[str, object]:
    return _input(historical_bars=42, holdout_bars=40, fold_bars=38)


def test_cpcv_reconstructs_each_split_group_once_and_checks_actual_label_times() -> None:
    job = HistoricalInput.model_validate(_data())
    spec = CpcvSpec.model_validate(_SPEC)
    report = run_cpcv(job, spec)
    splits, paths, groups = report["splits"], report["paths"], report["groups"]
    assert isinstance(splits, list) and len(splits) == 15
    assert isinstance(paths, list) and len(paths) == 5
    assert isinstance(groups, list) and len(groups) == 6
    assert isinstance(report["final_holdout_first_signal_cutoff_ms"], int)
    assert groups[-1]["information_span_ms"][1] < report["final_holdout_first_signal_cutoff_ms"]
    lookback = report["factor_lookback_hours"]
    assert isinstance(lookback, int) and lookback == 6
    samples = sum(group["samples"] for group in groups)
    cells = [(split["split"], group) for split in splits for group in split["test_groups"]]
    used = [(split, group) for path in paths for group, split in enumerate(path["split_by_group"])]
    assert sorted(cells) == sorted(used)
    assert all(path["forecast_metrics"]["samples"] == path["native"]["samples"] == samples for path in paths)
    assert all(len(path["forecasts_bps"]) == samples for path in paths)
    assert all(path["native"]["trace_sha256"] for path in paths)

    for split in splits:
        spans = split["test_information_spans_ms"]
        expected = []
        purged = embargoed = feature_purged = 0
        for group in groups:
            if group["group"] in split["test_groups"]:
                continue
            for index in range(group["first_entry_index"], group["end_entry_index_exclusive"]):
                start = job.candles[index - job.costs.delay_hours].start_ms
                end = job.candles[index + spec.horizon_hours].start_ms
                if any(not (end < left or start > right) for left, right in spans):
                    purged += 1
                elif any(right < start <= right + spec.embargo_hours * HOUR_MS for _, right in spans):
                    embargoed += 1
                elif any(right < start <= right + lookback * HOUR_MS for _, right in spans):
                    feature_purged += 1
                else:
                    expected.append(index)
        assert split["training"]["retained_entry_indices"] == expected
        assert split["training"]["purged_rows"] == purged
        assert split["training"]["embargoed_rows"] == embargoed
        assert split["training"]["feature_overlap_rows"] == feature_purged
    assert any(split["training"]["purged_rows"] and split["training"]["embargoed_rows"] for split in splits)
    assert any(split["training"]["feature_overlap_rows"] for split in splits)
    assert report["artifact_sha256"] == artifact_digest(
        {key: val for key, val in report.items() if key != "artifact_sha256"}
    )
    with pytest.raises(ValidationError):
        EvaluationReport.model_validate(report)


def test_cpcv_uses_only_development_outcomes() -> None:
    source = _data()
    original = HistoricalInput.model_validate(source)
    spec = CpcvSpec.model_validate(_SPEC)
    prior = run_cpcv(original, spec)
    candles = source["candles"]
    assert isinstance(candles, list)
    for index, candle in enumerate(candles[-(original.splits.holdout_bars + 1) :]):
        price = 80 + index % 30
        candle.update(open=str(price), high=str(price + 1), low=str(price - 1), close=str(price))
    mutated = run_cpcv(HistoricalInput.model_validate(source), spec)
    assert mutated["data_sha256"] != prior["data_sha256"]
    assert mutated["groups"] == prior["groups"]
    assert mutated["splits"] == prior["splits"]
    assert mutated["paths"] == prior["paths"]
    assert mutated["distribution"] == prior["distribution"]


def test_cpcv_refuses_training_under_minimum_after_purge() -> None:
    spec = CpcvSpec.model_validate(_SPEC | {"groups": 4, "test_groups": 3})
    with pytest.raises(ValueError, match="cpcv_training_after_purge_too_small"):
        run_cpcv(HistoricalInput.model_validate(_data()), spec)


def test_cpcv_cli_runs_real_native_paths(tmp_path: Path) -> None:
    dataset, spec = tmp_path / "dataset.json", tmp_path / "cpcv.json"
    dataset.write_text(json.dumps(_data()), encoding="utf-8")
    spec.write_text(json.dumps(_SPEC), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "quant_engine.research_cli", "model-cpcv", "--input", str(dataset), "--spec", str(spec)],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=15,
        check=True,
    )
    report = json.loads(result.stdout)
    assert len(report["paths"]) == 5
    assert any(path["native"]["metrics"]["filled_orders"] > 0 for path in report["paths"])
    assert "evaluation" not in report
