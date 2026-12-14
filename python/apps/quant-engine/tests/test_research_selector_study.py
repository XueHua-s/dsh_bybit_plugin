"""Native selector-study regressions: frozen scope, horizon boundaries and real P&L."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from quant_engine import research_selector_dependencies as dependencies
from quant_engine.research_history import HistoricalInput, artifact_json
from quant_engine.research_selector_spec import FrozenSelectorStudy, SelectorStudySpec, freeze_selector_study
from quant_engine.research_selector_study import run_selector_study
from quant_execution.bybit_klines import HOUR_MS
from test_research_history import _input


def _spec(jobs: list[HistoricalInput]) -> SelectorStudySpec:
    return SelectorStudySpec.model_validate(
        {
            "format_version": 1,
            "symbols": sorted({job.symbol for job in jobs}),
            "holdout_start_ms": sorted(
                {job.candles[job.first_replay_index + job.splits.historical_bars].start_ms for job in jobs}
            ),
            "candidates": [
                {
                    "strategy_id": name,
                    "family": "trend",
                    "confidence": 0.8,
                    "regimes": ["trend_up", "trend_down", "range", "volatile", "low_volatility", "breakout"],
                }
                for name in ("sma_cross", "ema_cross")
            ],
            "qualification_bars": 60,
            "qualification_interval_bars": 5,
            "evaluation_scope": "holdout",
            "cooldown_ms": 3 * HOUR_MS,
            "hysteresis": 0.05,
        }
    )


def _jobs() -> list[HistoricalInput]:
    return [
        HistoricalInput.model_validate(_input(historical_bars=60) | {"symbol": symbol})
        for symbol in ("BTCUSDT", "ETHUSDT")
    ]


def _frozen(tmp_path: Path, jobs: list[HistoricalInput], name: str = "plan.json") -> FrozenSelectorStudy:
    path = tmp_path / name
    freeze_selector_study(_spec(jobs), jobs, path)
    return FrozenSelectorStudy.model_validate_json(path.read_bytes())


def test_complete_scope_and_costs_are_sealed_before_comparison(tmp_path: Path) -> None:
    jobs = _jobs()
    plan = _frozen(tmp_path, jobs)
    with pytest.raises(FileExistsError):
        freeze_selector_study(_spec(jobs), jobs, tmp_path / "plan.json")
    for incomplete in (jobs[:1], [jobs[0], jobs[0]]):
        with pytest.raises(ValueError, match="incomplete_or_substituted"):
            run_selector_study(plan, incomplete)
    document = jobs[0].model_dump(mode="json")
    document["costs"]["taker_fee_bps"] = "12"
    changed = HistoricalInput.model_validate(document)
    with pytest.raises(ValueError, match="assumptions_mismatch"):
        run_selector_study(plan, [changed, jobs[1]])
    document = jobs[0].model_dump(mode="json")
    document["candles"][-1]["volume"] = "401"
    changed = HistoricalInput.model_validate(document)
    with pytest.raises(ValueError, match="frozen_inputs_or_implementation_changed"):
        run_selector_study(plan, [changed, jobs[1]])
    tampered = plan.model_dump(mode="json")
    tampered["spec"]["hysteresis"] = 1.0
    with pytest.raises(ValidationError, match="digest_mismatch"):
        FrozenSelectorStudy.model_validate(tampered)
    nested_mutation = plan.model_copy(deep=True)
    nested_mutation.spec.candidates[0].regimes.pop()
    with pytest.raises(ValidationError, match="digest_mismatch"):
        run_selector_study(nested_mutation, jobs)


def test_native_study_is_causal_and_reconciles_portfolio_contributions(tmp_path: Path) -> None:
    jobs = _jobs()
    baseline = json.loads(artifact_json(run_selector_study(_frozen(tmp_path, jobs), jobs)))
    assert baseline["state"] == "research_only"
    assert baseline["authority"]["authority"] == "none"
    for cell in baseline["cells"]:
        report = cell["dynamic_selector"]
        assert len(report["decisions"]) == jobs[0].splits.holdout_bars
        for row in report["decisions"]:
            assert row["execution_ms"] - row["decision_ms"] == HOUR_MS
            assert row["evaluated_at_ms"] is None or row["evaluated_at_ms"] <= row["decision_ms"]
        assert all(
            q["end_ms"] <= report["decisions"][i * 5]["decision_ms"] for i, q in enumerate(report["qualifications"])
        )
        assert len(report["execution_trace"]["marks"]) == jobs[0].splits.holdout_bars + 1
    for date in baseline["dates"]:
        for portfolio in (*date["portfolios"].values(), *date["families"].values()):
            assert portfolio["contribution_reconciliation_error_usdt"] == 0
            assert sum(row["initial_capital_weight"] for row in portfolio["contributions"]) == pytest.approx(1)
            assert sum(row["net_return_contribution"] for row in portfolio["contributions"]) == pytest.approx(
                portfolio["metrics"]["net_return"]
            )
            assert sum(
                row["portfolio_max_drawdown_contribution"] for row in portfolio["contributions"]
            ) == pytest.approx(portfolio["metrics"]["max_drawdown"])
    mutation = jobs[0].first_replay_index + jobs[0].splits.historical_bars + 10
    changed_jobs = []
    for job in jobs:
        document = job.model_dump(mode="json")
        for row in document["candles"][mutation:]:
            from decimal import Decimal

            for name in ("open", "high", "low", "close"):
                row[name] = str(Decimal(row[name]) * Decimal("1.2"))
            row["volume"] = "0"
        for row in document["funding"]:
            if row["timestamp_ms"] >= document["candles"][mutation]["start_ms"]:
                row["rate"] = "0.001"
        changed_jobs.append(HistoricalInput.model_validate(document))
    changed = json.loads(
        artifact_json(run_selector_study(_frozen(tmp_path, changed_jobs, "changed-plan.json"), changed_jobs))
    )
    for original, mutated in zip(baseline["cells"], changed["cells"], strict=True):
        assert original["dynamic_selector"]["decisions"][:12] == mutated["dynamic_selector"]["decisions"][:12]
        assert original["dynamic_selector"]["qualifications"][:3] == mutated["dynamic_selector"]["qualifications"][:3]


def test_regular_cli_freezes_then_replays_without_database_or_account(tmp_path: Path) -> None:
    jobs = _jobs()[:1]
    spec, plan = tmp_path / "spec.json", tmp_path / "study.json"
    spec.write_text(_spec(jobs).model_dump_json(), encoding="utf-8")
    source = tmp_path / "source.json"
    source.write_text(jobs[0].model_dump_json(), encoding="utf-8")

    def invoke(*args: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, "-m", "quant_engine.research_cli", *args],
            env={"PATH": os.environ["PATH"]},
            capture_output=True,
            timeout=30,
            check=False,
        )

    freeze = invoke("selector-study-freeze", "--spec", str(spec), "--output", str(plan), "--input", str(source))
    assert freeze.returncode == 0, freeze.stderr.decode()
    replay = invoke("selector-study-replay", "--study", str(plan), "--input", str(source))
    assert replay.returncode == 0, replay.stderr.decode()
    report = json.loads(replay.stdout)
    assert report["state"] == "research_only" and len(report["cells"]) == 1
    assert report["dates"][0]["portfolios"]["cash"]["metrics"]["net_return"] == 0


def test_signal_delay_cannot_borrow_an_extra_qualification_observation(tmp_path: Path) -> None:
    jobs = [HistoricalInput.model_validate(_input())]
    report = json.loads(artifact_json(run_selector_study(_frozen(tmp_path, jobs), jobs)))
    dynamic = report["cells"][0]["dynamic_selector"]
    first = dynamic["qualifications"][0]
    assert first["samples"] == 29
    assert all("insufficient_oos_samples" in row["rejection_reasons"] for row in first["candidates"])
    assert dynamic["decisions"][0]["kind"] == "abstain"
    assert dynamic["qualifications"][1]["samples"] == 34


@pytest.mark.parametrize(
    "source", ["strategy_regime.py", "strategy_registry.py", "research_dca.py", "historical.py", "families.py"]
)
def test_behavior_dependency_source_change_refuses_old_seal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    jobs = _jobs()[:1]
    frozen = _frozen(tmp_path, jobs)
    original = dependencies._file_digest

    def changed(path: dependencies.Traversable | Path) -> str:
        return "sha256:" + "a" * 64 if path.name == source else original(path)

    monkeypatch.setattr(dependencies, "_file_digest", changed)
    with pytest.raises(ValueError, match="frozen_inputs_or_implementation_changed"):
        run_selector_study(frozen, jobs)


def test_runtime_version_change_refuses_old_seal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jobs = _jobs()[:1]
    frozen = _frozen(tmp_path, jobs)
    original = dependencies.version
    monkeypatch.setattr(
        dependencies, "version", lambda package: "changed" if package == "pydantic" else original(package)
    )
    with pytest.raises(ValueError, match="frozen_inputs_or_implementation_changed"):
        run_selector_study(frozen, jobs)


def test_package_source_fingerprints_include_future_submodules(tmp_path: Path) -> None:
    nested = tmp_path / "future_subpackage"
    nested.mkdir()
    source = nested / "strategy.py"
    source.write_text("BEHAVIOR = 1\n", encoding="utf-8")
    first = dependencies._package_sources(tmp_path, "quant_strategies")
    assert "source:quant_strategies/future_subpackage/strategy.py" in first
    assert (
        first["source:quant_strategies/future_subpackage/strategy.py"]
        == "sha256:" + hashlib.sha256(source.read_bytes()).hexdigest()
    )
    source.write_text("BEHAVIOR = 2\n", encoding="utf-8")
    assert dependencies._package_sources(tmp_path, "quant_strategies") != first
