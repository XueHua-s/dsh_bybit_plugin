"""Economic edge, stability and replay provenance are executable approval requirements."""

import copy
from pathlib import Path
from time import time_ns

import pytest
from quant_engine.research_economics import EconomicEvidence
from quant_engine.research_evaluation import EvaluationReport
from test_bybit_owner_process import _database
from test_research_approval_process import _approve, _receipt, _record, _review, _synthetic_report


@pytest.fixture(scope="module")
def positive_report() -> dict[str, object]:
    return _synthetic_report("trend_up")


def _economics(report: dict[str, object]) -> dict[str, object]:
    evidence = copy.deepcopy(report["economics"])
    assert isinstance(evidence, dict)
    return evidence


@pytest.mark.parametrize(
    "change",
    [
        {"filled_orders": 0},
        {"annualized_hourly_sharpe": None},
        {"annualized_hourly_sharpe": -0.04},
        {"annualized_hourly_sharpe": 0.0},
        {"net_return": 0.0},
        {"net_return": -0.001},
    ],
)
def test_heldout_requires_actual_fills_and_defined_positive_net_edge(
    positive_report: dict[str, object],
    change: dict[str, object],
) -> None:
    evidence = _economics(positive_report)
    windows = evidence["windows"]
    assert isinstance(windows, list)
    windows[1]["strategy"].update(change)
    with pytest.raises(ValueError, match="out_of_sample_no_realized_edge"):
        EconomicEvidence.model_validate(evidence).require_eligible(changed=False)


def test_same_budget_passive_and_installed_defaults_are_independent_controls(
    positive_report: dict[str, object],
) -> None:
    evidence = _economics(positive_report)
    windows = evidence["windows"]
    assert isinstance(windows, list)
    for row in windows:
        row["installed_default"] = row["strategy"]
    model = EconomicEvidence.model_validate(evidence)
    model.require_eligible(changed=False)
    with pytest.raises(ValueError, match="installed_default_underperformance"):
        model.require_eligible(changed=True)
    windows[1]["passive_long"]["net_return"] = windows[1]["strategy"]["net_return"]
    with pytest.raises(ValueError, match="benchmark_underperformance"):
        EconomicEvidence.model_validate(evidence).require_eligible(changed=False)


def _third_fold(evidence: dict[str, object]) -> list[dict[str, object]]:
    windows = evidence["windows"]
    assert isinstance(windows, list)
    row = copy.deepcopy(windows[-2])
    duration = row["end_ms"] - row["start_ms"]
    for field in ("start_ms", "end_ms", "train_start_ms", "train_end_ms"):
        row[field] += duration
    windows.insert(-1, row)
    windows[-1]["end_ms"] += duration
    windows[-1]["samples"] += row["samples"]
    return windows


def _change_strategy(windows: list[dict[str, object]], index: int, change: dict[str, object]) -> None:
    strategy = windows[index]["strategy"]
    assert isinstance(strategy, dict)
    strategy.update(change)


def test_stability_counts_abstentions_and_requires_majority_and_positive_mean_excess(
    positive_report: dict[str, object],
) -> None:
    evidence = _economics(positive_report)
    windows = _third_fold(evidence)
    _change_strategy(windows, 4, {"filled_orders": 0, "annualized_hourly_sharpe": None, "net_return": 0.0})
    EconomicEvidence.model_validate(evidence).require_eligible(changed=False)
    _change_strategy(windows, 3, {"filled_orders": 0, "annualized_hourly_sharpe": None, "net_return": 0.0})
    with pytest.raises(ValueError, match="walk_forward_unstable"):
        EconomicEvidence.model_validate(evidence).require_eligible(changed=False)
    evidence = _economics(positive_report)
    windows = _third_fold(evidence)
    _change_strategy(windows, 4, {"annualized_hourly_sharpe": -1.0, "net_return": -1.0})
    with pytest.raises(ValueError, match="walk_forward_mean_cash_underperformance"):
        EconomicEvidence.model_validate(evidence).require_eligible(changed=False)


def test_two_declared_folds_both_need_edge_and_one_extreme_fold_cannot_carry_promotion(
    positive_report: dict[str, object],
) -> None:
    evidence = _economics(positive_report)
    windows = evidence["windows"]
    assert isinstance(windows, list)
    windows[2]["strategy"]["net_return"] = 5.0
    windows[3]["strategy"].update({"net_return": -0.001, "annualized_hourly_sharpe": -1.0})
    with pytest.raises(ValueError, match="walk_forward_unstable"):
        EconomicEvidence.model_validate(evidence).require_eligible(changed=False)


def test_legacy_evidence_is_readable_and_research_paper_remains_available(
    positive_report: dict[str, object],
) -> None:
    legacy = EvaluationReport.model_validate(positive_report | {"economics": None})
    assert legacy.native is not None and legacy.native.trades > 0
    with pytest.raises(ValueError, match="strategy_economics_missing"):
        legacy.require_testnet_eligible(time_ns() // 1_000_000)
    EvaluationReport.model_validate(positive_report | {"economics": None, "paper": None}).require_paper_candidate(
        time_ns() // 1_000_000
    )
    with pytest.raises(ValueError, match="strategy_economics_stale"):
        EvaluationReport.model_validate(positive_report).require_testnet_eligible(
            time_ns() // 1_000_000 + 31 * 24 * 3_600_000
        )


def test_receipt_binding_rejects_changed_control_and_cli_reproduces_self_consistent_forgery(
    tmp_path: Path,
    positive_report: dict[str, object],
) -> None:
    document = copy.deepcopy(positive_report)
    evidence = _economics(document)
    windows = evidence["windows"]
    assert isinstance(windows, list)
    windows[1]["passive_long"]["net_return"] = -0.5
    document["economics"] = evidence
    with pytest.raises(ValueError, match="strategy_economics_receipt_mismatch"):
        EvaluationReport.model_validate(document).require_testnet_eligible(time_ns() // 1_000_000)
    economic = EconomicEvidence.model_validate(evidence)
    model = EvaluationReport.model_validate(document)
    receipts = [model.backtest, model.out_of_sample, *model.walk_forward, model.native]
    updated = [row.model_dump() | {"economics_sha256": economic.digest()} for row in receipts if row is not None]
    document.update(
        {"backtest": updated[0], "out_of_sample": updated[1], "walk_forward": updated[2:-1], "native": updated[-1]}
    )
    # Claimed economics are internally consistent and economically acceptable,
    # but do not reproduce from the real source archive at the ordinary CLI.
    EvaluationReport.model_validate(document).require_testnet_eligible(time_ns() // 1_000_000)
    database = _database(tmp_path)
    assert _approve(database, _record(database, document), 0).returncode == 1
    # Even real profitable history cannot stand in for a prospective paper
    # journal; the synthetic paper receipt carries no native fill proof.
    assert _approve(database, _record(database, positive_report), 0).returncode == 1
    retained = _record(database, positive_report | {"economics": None})
    assert _receipt(_review("evaluation", "--database", str(database), "--evaluation", retained))["economics"] is None
