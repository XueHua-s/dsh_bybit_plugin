"""Exercise the real optional Qlib runtime with sealed hourly candles."""

import json
import os
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest
from pydantic import ValidationError
from quant_engine.research_evaluation import EvaluationReport
from quant_engine.research_history import HistoricalInput, artifact_digest
from quant_engine.research_model_study import ModelStudySpec
from quant_engine.research_qlib_backend import factor_rows
from quant_engine.research_qlib_study import run_qlib_study
from quant_execution.bybit_klines import HOUR_MS
from test_research_history import _input

pytestmark = pytest.mark.skipif(find_spec("qlib") is None, reason="requires the qlib workspace extra")

_SPEC = {"format_version": 1, "horizon_hours": 4, "penalties": [0.001, 0.1, 1.0]}


def _study_input() -> dict[str, object]:
    return _input(historical_bars=42, holdout_bars=40, fold_bars=38)


def test_qlib_native_factors_use_the_exact_hourly_feature_index() -> None:
    job = HistoricalInput.model_validate(_study_input())
    feature_index = job.first_replay_index - job.costs.delay_hours - 1
    expressions, rows = factor_rows(job, range(feature_index, feature_index + 2))
    assert tuple(expressions) == ("ROC5", "MA5", "STD5", "RSV5", "SUMP5")
    assert len(rows) == 2
    for index, features in enumerate(rows, start=feature_index):
        expected_roc = float(job.candles[index - 5].close / job.candles[index].close)
        assert float(features[0]) == pytest.approx(expected_roc, abs=1e-7)


def test_qlib_holdout_cutoff_candles_cannot_change_the_locked_fit_or_first_forecast() -> None:
    data = _study_input()
    job = HistoricalInput.model_validate(data)
    spec = ModelStudySpec.model_validate(_SPEC)
    original = run_qlib_study(job, spec)
    candles = data["candles"]
    assert isinstance(candles, list)
    cutoff = len(candles) - job.splits.holdout_bars - 1 - job.costs.delay_hours
    for index, row in enumerate(candles[cutoff:]):
        price = 140 + index % 12
        row.update(open=str(price), high=str(price + 1), low=str(price - 1), close=str(price))
    changed = run_qlib_study(HistoricalInput.model_validate(data), spec)
    assert changed["data_sha256"] != original["data_sha256"]
    assert changed["development"] == original["development"]
    assert changed["selection"] == original["selection"]
    first, second = original["holdout"], changed["holdout"]
    folds = original["development"]
    assert isinstance(first, dict) and isinstance(second, dict) and isinstance(folds, list)
    assert first["fit_sha256"] == second["fit_sha256"]
    assert first["predictions"][0]["forecast_bps"] == second["predictions"][0]["forecast_bps"]
    assert first["predictions"][1]["forecast_bps"] != second["predictions"][1]["forecast_bps"]
    for part in [*folds, first]:
        boundary = part["training"]
        assert boundary["last_label_end_ms"] + HOUR_MS == boundary["evaluation_signal_cutoff_ms"]
        assert boundary["purged_rows"] == spec.horizon_hours + job.costs.delay_hours
    assert folds[-1]["last_label_end_ms"] < first["training"]["evaluation_signal_cutoff_ms"]
    assert first["predictions"][-1]["label_end_ms"] == job.candles[-1].start_ms
    assert first["metrics"] != second["metrics"]


def test_qlib_study_cli_emits_a_research_artifact_and_native_execution(tmp_path: Path) -> None:
    dataset, spec = tmp_path / "dataset.json", tmp_path / "model.json"
    dataset.write_text(json.dumps(_study_input()), encoding="utf-8")
    spec.write_text(json.dumps(_SPEC), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "quant_engine.research_cli",
            "qlib-study",
            "--input",
            str(dataset),
            "--spec",
            str(spec),
        ],
        env={name: os.environ[name] for name in ("PATH", "DYLD_FALLBACK_LIBRARY_PATH") if name in os.environ},
        capture_output=True,
        timeout=60,
        check=True,
    )
    document = json.loads(result.stdout)
    assert document["research_engine"]["version"] == "0.9.7"
    assert document["engine"] == "nautilus_trader"
    holdout = document["holdout"]
    assert len(holdout["fit"]["coefficients"]) == 5
    assert holdout["native_trace"]["marks"]
    assert holdout["native"]["start_ms"] == holdout["native_factor_baseline"]["start_ms"]
    assert holdout["native"]["end_ms"] == holdout["native_factor_baseline"]["end_ms"]
    assert document["artifact_sha256"] == artifact_digest(
        {key: value for key, value in document.items() if key != "artifact_sha256"}
    )
    with pytest.raises(ValidationError):
        EvaluationReport.model_validate(document)
