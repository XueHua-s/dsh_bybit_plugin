"""Exercise supervised label purging and its native execution holdout."""

import json
import os
import subprocess
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest
from pydantic import ValidationError
from quant_engine.research_evaluation import EvaluationReport
from quant_engine.research_history import HistoricalInput, artifact_digest
from quant_engine.research_model_study import ModelStudySpec, run_model_study
from quant_engine.research_ridge import fit_ridge
from quant_execution.bybit_klines import HOUR_MS
from test_research_history import _input

_SPEC = {"format_version": 1, "horizon_hours": 4, "penalties": [0.001, 0.1, 1.0]}


def _study_input() -> dict[str, object]:
    return _input(historical_bars=42, holdout_bars=40, fold_bars=38)


def test_ridge_fit_penalizes_standardized_weights_and_keeps_intercept() -> None:
    result = fit_ridge(((D(-1), D(2)), (D(0), D(2)), (D(1), D(2))), (D(3), D(5), D(7)), D(1))
    assert result.intercept == 5
    assert result.scale[1] == 1 and result.coefficients[1] == 0
    assert result.predict((D(2), D(10))) == pytest.approx(D(7))


def test_label_end_purge_keeps_holdout_changes_out_of_selection_and_fit() -> None:
    data = _study_input()
    job = HistoricalInput.model_validate(data)
    spec = ModelStudySpec.model_validate(_SPEC)
    original = run_model_study(job, spec)
    candles = data["candles"]
    assert isinstance(candles, list)
    for index, row in enumerate(candles[-(job.splits.holdout_bars + 1) :]):
        price = 140 + index % 12
        row.update(open=str(price), high=str(price + 1), low=str(price - 1), close=str(price))
    changed = run_model_study(HistoricalInput.model_validate(data), spec)
    assert changed["data_sha256"] != original["data_sha256"]
    assert changed["development"] == original["development"]
    assert changed["selection"] == original["selection"]
    first, second = original["holdout"], changed["holdout"]
    folds = original["development"]
    assert isinstance(first, dict) and isinstance(second, dict) and isinstance(folds, list)
    assert first["fit_sha256"] == second["fit_sha256"]
    assert first["predictions"][0]["forecast_bps"] == second["predictions"][0]["forecast_bps"]
    assert first["metrics"] != second["metrics"]
    for part in [*folds, first]:
        training = part["training"]
        assert training["last_label_end_ms"] + HOUR_MS == training["evaluation_signal_cutoff_ms"]
        assert training["purged_rows"] == spec.horizon_hours + job.costs.delay_hours
    assert folds[-1]["last_label_end_ms"] < first["training"]["evaluation_signal_cutoff_ms"]
    assert first["metrics"]["samples"] == job.splits.holdout_bars - spec.horizon_hours + 1
    assert first["native"]["start_ms"] == first["native_factor_baseline"]["start_ms"]
    assert first["native"]["end_ms"] == first["native_factor_baseline"]["end_ms"]
    assert first["predictions"][-1]["label_end_ms"] == job.candles[-1].start_ms
    assert original["artifact_sha256"] == artifact_digest({k: v for k, v in original.items() if k != "artifact_sha256"})
    with pytest.raises(ValidationError):
        EvaluationReport.model_validate(original)


def test_model_study_refuses_small_calibration_after_label_purge() -> None:
    with pytest.raises(ValueError, match="model_study_insufficient_purged_samples"):
        run_model_study(HistoricalInput.model_validate(_input()), ModelStudySpec.model_validate(_SPEC))


def test_offline_model_study_cli_keeps_fit_forecasts_and_native_trace(tmp_path: Path) -> None:
    dataset, spec = tmp_path / "dataset.json", tmp_path / "model.json"
    dataset.write_text(json.dumps(_study_input()), encoding="utf-8")
    spec.write_text(json.dumps(_SPEC), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "quant_engine.research_cli",
            "model-study",
            "--input",
            str(dataset),
            "--spec",
            str(spec),
        ],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=15,
        check=True,
    )
    document = json.loads(result.stdout)
    assert document["holdout"]["fit"]["coefficients"]
    assert document["holdout"]["predictions"]
    assert document["holdout"]["native_trace"]["marks"]
    assert "evaluation" not in document
