"""Verify reproducible evidence and the immutable SQLite research boundary."""

import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from subprocess import CompletedProcess

import pytest
from alembic import command
from quant_data.migrations import migration_config, upgrade_sqlite
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine.research_model_review import FrozenReviewSpec, _checks
from sqlalchemy.engine import URL
from test_bybit_owner_process import _database
from test_research_approval_process import _receipt, _review, _scope_args
from test_research_history import _input


def _files(directory: Path, dataset: Path, mode: str, settings: dict[str, object]) -> tuple[Path, Path, Path]:
    directory.mkdir()
    spec, report, receipt = (directory / name for name in ("spec.json", "report.json", "isolation.json"))
    spec.write_text(json.dumps(settings), encoding="utf-8")
    generated = _review(mode, "--input", str(dataset), "--spec", str(spec))
    _receipt(generated)
    report.write_bytes(generated.stdout)
    metadata: dict[str, object] = {
        "runtime_sha256": "a" * 64,
        "network_disabled": True,
        "credential_free": True,
        "host_bytes_equal": True,
        "wheels_sha256": {"test-0.1.0-py3-none-any.whl": "b" * 64},
    }
    for name, path in (("dataset", dataset), ("spec", spec), ("report", report)):
        metadata[f"{name}_bytes_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    receipt.write_text(json.dumps(metadata), encoding="utf-8")
    return spec, report, receipt


def _import(
    action: str, database: Path | str, dataset: Path, files: tuple[Path, Path, Path], *extra: str
) -> CompletedProcess[bytes]:
    spec, report, receipt = files
    return _review(
        action,
        "--database" if isinstance(database, Path) else "--postgres-service",
        str(database),
        "--input",
        str(dataset),
        "--spec",
        str(spec),
        "--report",
        str(report),
        "--isolation-receipt",
        str(receipt),
        *extra,
    )


@pytest.fixture
def study(tmp_path: Path) -> tuple[Path, Path, tuple[Path, Path, Path]]:
    database = _database(tmp_path)
    dataset = tmp_path / "historical.json"
    dataset.write_text(json.dumps(_input(historical_bars=44, holdout_bars=38, fold_bars=38)), encoding="utf-8")
    files = _files(
        tmp_path / "rolling",
        dataset,
        "model-study",
        {"format_version": 1, "horizon_hours": 4, "penalties": [0.1, 1.0]},
    )
    return database, dataset, files


def test_model_registry_retries_attach_exact_reports_and_restore(
    study: tuple[Path, Path, tuple[Path, Path, Path]], tmp_path: Path
) -> None:
    database, dataset, files = study
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = list(
            pool.map(
                lambda _: _import("model-record", database, dataset, files, "--hypothesis", "Offline factor study"),
                range(2),
            )
        )
    first, duplicate = map(_receipt, calls)
    assert first == duplicate and first["state"] == "research_only"
    version = first["version_sha256"]
    evidence = first["evidence_sha256"]
    assert isinstance(version, str) and isinstance(evidence, str)
    readback = _receipt(_review("model-evidence", "--database", str(database), "--evidence", evidence))
    assert readback["report_text"] == files[1].read_text(encoding="utf-8")

    penalty = float(json.loads(files[1].read_bytes())["holdout"]["fit"]["penalty"])
    settings: dict[str, object] = {
        "format_version": 1,
        "horizon_hours": 4,
        "penalty": penalty,
        "groups": 5,
        "test_groups": 2,
        "embargo_hours": 2,
    }
    cpcv = _files(tmp_path / "cpcv", dataset, "model-cpcv", settings)
    wrong = _files(tmp_path / "wrong", dataset, "model-cpcv", settings | {"penalty": penalty * 10})
    assert _import("model-attach-cpcv", database, dataset, wrong, "--version", version).returncode == 1
    attachment = _receipt(_import("model-attach-cpcv", database, dataset, cpcv, "--version", version))
    assert attachment["version_sha256"] == version
    registry = _receipt(_review("model-version", "--database", str(database), "--version", version))
    assert isinstance(registry["evidence"], list)
    assert {row["evidence_sha256"] for row in registry["evidence"]} == {evidence, attachment["evidence_sha256"]}
    listing = _receipt(_review("model-versions", "--database", str(database), "--symbol", "BTCUSDT"))
    assert isinstance(listing["versions"], list) and len(listing["versions"]) == 1
    assert listing["versions"][0]["version_sha256"] == version
    assert (
        _review(
            "approve",
            *_scope_args(database),
            "--evaluation",
            version,
            "--archive",
            str(dataset),
            "--paper-session",
            "model-only-approval",
            "--expected-revision",
            "0",
            "--review-ref",
            "review-model-only",
        ).returncode
        == 1
    )

    with closing(sqlite3.connect(database)) as db:
        for table in ("research_model_versions", "research_model_evidence"):
            for statement in (
                f"UPDATE {table} SET digest=digest",
                f"DELETE FROM {table}",
                f"INSERT OR REPLACE INTO {table} SELECT * FROM {table}",
            ):
                with pytest.raises(sqlite3.IntegrityError, match="research model evidence is retained"):
                    db.execute(statement)
        assert db.execute("select count(*) from testnet_strategy_approvals").fetchone() == (0,)
        assert db.execute("select count(*) from research_model_evidence").fetchone() == (2,)
    config = migration_config()
    config.set_main_option("sqlalchemy.url", URL.create("sqlite", database=str(database)).render_as_string())
    with pytest.raises(RuntimeError, match="model research records user data"):
        command.downgrade(config, "0011_paper_trial_evidence")
    backup = upgrade_sqlite(database)
    restored = restore_sqlite(backup.backup, tmp_path / "restored.sqlite", backup.backup_sha256)
    assert _receipt(_review("model-version", "--database", str(restored), "--version", version)) == registry


def test_model_registry_refuses_false_isolation_or_unreproduced_report(
    study: tuple[Path, Path, tuple[Path, Path, Path]],
) -> None:
    database, dataset, files = study
    _, report, receipt = files
    hypothesis = ("--hypothesis", "Offline factor study")
    baseline = json.loads(receipt.read_bytes())
    receipt.write_text(json.dumps(baseline | {"network_disabled": False}), encoding="utf-8")
    assert _import("model-record", database, dataset, files, *hypothesis).returncode == 1
    receipt.write_text(json.dumps(baseline | {"network_disabled": 1}), encoding="utf-8")
    assert _import("model-record", database, dataset, files, *hypothesis).returncode == 1
    report.write_text(
        json.dumps(json.loads(report.read_bytes()) | {"dataset_version": "reworded-data"}), encoding="utf-8"
    )
    receipt.write_text(json.dumps(baseline), encoding="utf-8")
    assert _import("model-record", database, dataset, files, *hypothesis).returncode == 1
    receipt.write_text(
        json.dumps(baseline | {"report_bytes_sha256": hashlib.sha256(report.read_bytes()).hexdigest()}),
        encoding="utf-8",
    )
    assert _import("model-record", database, dataset, files, *hypothesis).returncode == 1
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("select count(*) from research_model_versions").fetchone() == (0,)
        assert db.execute("select count(*) from research_model_evidence").fetchone() == (0,)


def test_frozen_review_requires_later_window_and_retries_without_approval(
    study: tuple[Path, Path, tuple[Path, Path, Path]], tmp_path: Path
) -> None:
    database, dataset, files = study
    saved = _receipt(_import("model-record", database, dataset, files, "--hypothesis", "Frozen factor study"))
    full = _input(historical_bars=95, holdout_bars=38, fold_bars=38)
    rows = full["candles"]
    assert isinstance(rows, list)
    fresh, spec = tmp_path / "later.json", tmp_path / "review-spec.json"
    fresh.write_text(json.dumps(full), encoding="utf-8")
    config = {"format_version": 1, "forecast_gap_increase_bps": 5, "native_gap_increase_bps": 20}
    overlapping = json.loads(dataset.read_bytes())["candles"][-4]["start_ms"]
    spec.write_text(json.dumps(config | {"end_ms": overlapping}), encoding="utf-8")
    args = (
        "model-review",
        "--database",
        str(database),
        "--version",
        str(saved["version_sha256"]),
        "--evidence",
        str(saved["evidence_sha256"]),
        "--input",
        str(fresh),
        "--spec",
        str(spec),
    )
    assert _review(*args).returncode == 1
    spec.write_text(json.dumps(config | {"end_ms": rows[-4]["start_ms"]}), encoding="utf-8")
    review = _receipt(_review(*args))
    assert review == _receipt(_review(*args))
    evidence = _receipt(
        _review("model-evidence", "--database", str(database), "--evidence", str(review["evidence_sha256"]))
    )
    text = evidence["report_text"]
    assert isinstance(text, str) and evidence["kind"] == "frozen_review"
    result = json.loads(text)
    assert len(result["predictions"]) == len(json.loads(files[1].read_bytes())["holdout"]["predictions"])
    assert result["predictions"][0]["cutoff_ms"] > result["last_original_label_ms"]
    assert result["native"]["end_ms"] == rows[-4]["start_ms"]
    assert evidence["report_bytes_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    modified = full["costs"]
    assert isinstance(modified, dict)
    modified["exposure_fraction"] = "0.6"
    fresh.write_text(json.dumps(full), encoding="utf-8")
    assert _review(*args).returncode == 1
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("select count(*) from testnet_strategy_approvals").fetchone() == (0,)
        assert db.execute("select count(*) from research_model_evidence").fetchone() == (2,)


def test_degradation_requires_both_increased_gap_and_current_underperformance() -> None:
    prior: dict[str, object] = {
        "metrics": {"mae_bps": 103},
        "training_mean_baseline": {"mae_bps": 100},
        "native": {"metrics": {"net_return": 0.02}},
        "native_factor_baseline": {"metrics": {"net_return": 0.03}},
    }
    spec = FrozenReviewSpec(format_version=1, end_ms=3_600_000, forecast_gap_increase_bps=5, native_gap_increase_bps=20)
    checks = _checks(prior, {"mae_bps": 108}, {"mae_bps": 100}, {"net_return": 0.021}, {"net_return": 0.03}, spec)
    assert checks["forecast_error"]["triggered"] is True
    assert checks["native_return"]["triggered"] is False
    prior["metrics"] = {"mae_bps": 90}
    checks = _checks(prior, {"mae_bps": 98}, {"mae_bps": 100}, {"net_return": -0.004}, {"net_return": 0.008}, spec)
    assert checks["forecast_error"]["triggered"] is False
    assert checks["native_return"]["triggered"] is True
