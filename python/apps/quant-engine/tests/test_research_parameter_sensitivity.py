import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from quant_engine.research_evaluation import EvaluationReport
from quant_engine.research_history import HistoricalInput, artifact_digest
from quant_engine.research_parameter_sensitivity import ParameterGrid, run_parameter_sensitivity
from quant_execution.bybit_klines import HOUR_MS
from test_research_history import _input

_GRID = {"format_version": 1, "axes": {"slow": [24, 30, 42], "fast": [7, 10]}}


def _data() -> dict[str, object]:
    return _input(historical_bars=44, holdout_bars=34, fold_bars=36)


def test_final_holdout_changes_cannot_change_calibration_or_development() -> None:
    data = _data()
    job = HistoricalInput.model_validate(data)
    grid = ParameterGrid.model_validate(_GRID)
    original = run_parameter_sensitivity(job, "sma_cross", grid)
    rows = data["candles"]
    assert isinstance(rows, list)
    for index, candle in enumerate(rows[-(job.splits.holdout_bars + 1) :]):
        price = 150 + (index % 6) * 10
        candle.update(open=str(price), high=str(price + 1), low=str(price - 1), close=str(price))
    changed = run_parameter_sensitivity(HistoricalInput.model_validate(data), "sma_cross", grid)
    holdout, revised = original["holdout"], changed["holdout"]
    assert isinstance(holdout, dict) and isinstance(revised, dict)
    assert original["data_sha256"] != changed["data_sha256"]
    assert original["cost_model_sha256"] == changed["cost_model_sha256"]
    assert original["development"] == changed["development"]
    assert holdout["selection"] == revised["selection"]
    assert holdout["validation"] != revised["validation"]

    folds = original["development"]
    assert isinstance(folds, list) and len(folds) == 2
    previous_end = None
    for fold in [*folds, holdout]:
        validation, selection = fold["validation"], fold["selection"]
        start = validation[0]["start_ms"]
        assert previous_end is None or previous_end <= start
        assert all(row["end_ms"] == start - (job.costs.delay_hours + 1) * HOUR_MS for row in selection["calibration"])
        assert all(row["start_ms"] == start and row["samples"] >= 30 for row in validation)
        previous_end = validation[0]["end_ms"]
    assert len(folds[0]["validation"]) == 6
    assert {row["candidate_sha256"] for row in holdout["validation"]} == {
        key for key in (holdout["selection"]["candidate_sha256"], original["default_candidate_sha256"]) if key
    }
    assert "evaluation" not in original
    assert original["artifact_sha256"] == artifact_digest({k: v for k, v in original.items() if k != "artifact_sha256"})
    with pytest.raises(ValidationError):
        EvaluationReport.model_validate(original)


@pytest.mark.parametrize(
    ("strategy", "axes", "reason"),
    [
        ("sma_cross", {"fast": [4.9, 5]}, "research_grid_value_invalid"),
        ("sma_cross", {"fast": [10]}, "research_grid_candidate_limit"),
        ("sma_cross", {"fast": [11], "slow": [10]}, "invalid_strategy_config"),
        ("sma_cross", {"max_exposure": [0.5]}, "research_grid_axis_unsupported"),
        ("adx_trend", {"threshold": [1, 1.0]}, "research_grid_duplicate_value"),
        ("sma_cross", {"fast": [4, 5, 6, 7], "slow": [26, 28, 30, 32, 34]}, "research_grid_candidate_limit"),
    ],
)
def test_parameter_grid_rejects_ambiguous_or_out_of_scope_variants(
    strategy: str, axes: dict[str, list[int | float]], reason: str
) -> None:
    job = HistoricalInput.model_validate(_data())
    with pytest.raises(ValueError, match=reason):
        run_parameter_sensitivity(job, strategy, ParameterGrid.model_validate({"format_version": 1, "axes": axes}))


def test_parameter_study_requires_thirty_samples_after_embargo() -> None:
    job = HistoricalInput.model_validate(_input())
    with pytest.raises(ValueError, match="research_grid_insufficient_embargoed_samples"):
        run_parameter_sensitivity(job, "sma_cross", ParameterGrid.model_validate(_GRID))


def test_parameter_sensitivity_cli_matches_native_study(tmp_path: Path) -> None:
    dataset, axes = tmp_path / "dataset.json", tmp_path / "grid.json"
    data = _data()
    dataset.write_text(json.dumps(data), encoding="utf-8")
    axes.write_text(json.dumps(_GRID), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "quant_engine.research_cli",
            "sensitivity",
            "--input",
            str(dataset),
            "--strategy-id",
            "sma_cross",
            "--grid",
            str(axes),
        ],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=15,
        check=True,
    )
    assert json.loads(result.stdout) == run_parameter_sensitivity(
        HistoricalInput.model_validate(data), "sma_cross", ParameterGrid.model_validate(_GRID)
    )
