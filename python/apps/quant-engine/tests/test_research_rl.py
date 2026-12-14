"""Verify deterministic learning and causal native evaluation of frozen policies."""

from copy import deepcopy
from hashlib import sha256
from typing import cast

from quant_engine.bybit_operator_frame import require_object
from quant_engine.research_history import HistoricalInput, artifact_digest, artifact_json
from quant_engine.research_rl import RLStudySpec, run_rl_study
from quant_strategies.rl import FitSettings, TrainingStep, fit_double_q
from test_research_history import _input


def test_double_q_learns_bounded_targets_and_deterministic_flat_ties() -> None:
    config = FitSettings(0.1, 0.8, 0.2, 48, 1729, 0.5, 0.001)
    rising = [TrainingStep(4, 0.015, 0)] * 100
    one = fit_double_q(rising, config)
    assert one == fit_double_q(rising, config)
    assert one.first != one.second
    chosen = one.targets([4] * 4)
    assert chosen[0] > 0 and chosen[1:] == (0.5, 0.5, 0.5)
    assert one.targets([0, 0]) == (0, 0)
    with_funding = fit_double_q([TrainingStep(4, 0.015, 0.03)] * 100, config)
    assert with_funding.targets([4] * 4) == (0, 0, 0, 0)


def test_rl_study_preserves_fit_cutoffs_and_native_replay_under_holdout_changes() -> None:
    source = _input()
    job = HistoricalInput.model_validate(source)
    spec = RLStudySpec(format_version=1)
    digest = sha256(artifact_json(source).encode("ascii")).hexdigest()
    baseline = run_rl_study(job, spec, digest)
    assert baseline == run_rl_study(job, spec, digest)
    assert baseline["research_only"] is True and baseline["deployment_eligible"] is False
    assert baseline["artifact_sha256"] == artifact_digest({k: v for k, v in baseline.items() if k != "artifact_sha256"})
    windows = cast(list[dict[str, object]], baseline["windows"])
    assert [row["phase"] for row in windows] == ["backtest", "out_of_sample", "walk_forward", "walk_forward", "native"]
    assert [row["samples"] for row in windows] == [30, 30, 30, 30, 120]
    for row in windows:
        fit = require_object(row["fit"])
        start = cast(int, row["start_ms"])
        assert cast(int, fit["last_outcome_ms"]) < cast(int, fit["signal_cutoff_ms"]) < start
        assert set(cast(tuple[float, ...], row["target_exposures"])) <= {0, 0.25, 0.5}
        assert require_object(require_object(row["always_flat"])["metrics"])["net_return"] == 0
    assert windows[0]["fit_sha256"] == windows[-1]["fit_sha256"]
    assert windows[1]["fit_sha256"] != windows[2]["fit_sha256"]
    assert require_object(windows[-1]["policy_trace"])["fills"]

    revised = deepcopy(source)
    holdout = job.first_replay_index + job.splits.historical_bars
    bars = cast(list[dict[str, object]], revised["candles"])
    bars[holdout + 4].update(open="160", high="161", low="150", close="156")
    changed = run_rl_study(HistoricalInput.model_validate(revised), spec, "b" * 64)
    later = cast(list[dict[str, object]], changed["windows"])
    assert windows[0] == later[0]
    assert windows[1]["fit_sha256"] == later[1]["fit_sha256"]
    assert (
        cast(tuple[float, ...], windows[1]["target_exposures"])[:6]
        == cast(tuple[float, ...], later[1]["target_exposures"])[:6]
    )
    assert windows[2]["fit_sha256"] != later[2]["fit_sha256"]
