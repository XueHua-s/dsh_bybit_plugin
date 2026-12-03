"""Exercise the local review CLI and the execution-side evidence fence."""

import asyncio
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import time_ns
from uuid import uuid4

import pytest
from quant_data.migrations import upgrade_sqlite
from quant_data.research_ledger import ResearchLedger, ResearchScope
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine.bybit_strategy_policy import TestnetStrategyPolicy as StrategyPolicy
from quant_engine.research_evaluation import EvaluationReport
from quant_engine.research_history import HistoricalInput, ResearchDraft, run_historical_experiment
from quant_engine.research_paper_trial import PaperTrialSpec, run_paper_trial
from quant_execution.bybit_klines import HOUR_MS
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from test_bybit_owner_process import _database, _process_environment
from test_bybit_strategy_plan_process import _policy

_SCOPE = ResearchScope("owner-fixture-session", "fixture-account", "fixture-profile")
_SYMBOL = "BTCUSDT"
_STRATEGY = "sma_cross"
_ARCHIVES: dict[str, str] = {}
_EVALUATION_ARCHIVES: dict[str, str] = {}
_PAPER_SESSIONS: dict[str, str] = {}
_PAPER_DATABASES: dict[str, Path] = {}
_PAPER_DIRECTORIES: list[TemporaryDirectory[str]] = []


def _review(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-m", "quant_engine.research_cli", *args],
        env=_process_environment("--postgres-service" in args),
        capture_output=True,
        timeout=20,
        check=False,
    )


def _receipt(result: subprocess.CompletedProcess[bytes]) -> dict[str, object]:
    assert result.returncode == 0 and not result.stderr, result.stderr.decode()
    parsed = json.loads(result.stdout)
    assert isinstance(parsed, dict)
    return parsed


def _scope_args(database: Path | str) -> tuple[str, ...]:
    return (
        "--database" if isinstance(database, Path) else "--postgres-service",
        str(database),
        "--session",
        _SCOPE.session_id,
        "--account-ref",
        _SCOPE.account_ref,
        "--profile-ref",
        _SCOPE.profile_ref,
        "--symbol",
        _SYMBOL,
        "--strategy-id",
        _STRATEGY,
    )


def _synthetic_report(regime: str, *, dataset: str = "local-synthetic-history") -> dict[str, object]:
    from test_research_history import _input

    payload = _input(historical_bars=95, holdout_bars=38, fold_bars=38)
    candles, funding = payload["candles"], payload["funding"]
    assert isinstance(candles, list) and isinstance(funding, list)
    origin = (time_ns() // 1_000_000 // (8 * HOUR_MS) - 50) * 8 * HOUR_MS
    previous = candles[0]["start_ms"]
    payload["dataset_version"] = dataset
    for row in candles:
        row["start_ms"] += origin - previous
    for row in funding:
        row["timestamp_ms"] += origin - previous
    job = HistoricalInput.model_validate(payload)
    isolated = {
        "artifact_sha256": "1" * 64,
        "runtime_sha256": "a" * 64,
        "passed": True,
        "finished_at_ms": origin,
        "credential_free": True,
        "network_disabled": True,
    }
    result = run_historical_experiment(
        job,
        _STRATEGY,
        draft=ResearchDraft(
            "Native synthetic declining market for process tests",
            isolated,
            0.9,
            [regime],
        ),
    )
    report = result["evaluation"]
    assert isinstance(report, dict)
    receipts = [report["backtest"], report["out_of_sample"], *report["walk_forward"], report["native"]]
    for index, receipt in enumerate(receipts):
        receipt["finished_at_ms"] = origin + (340 + index) * HOUR_MS
    report["paper"] = {
        "artifact_sha256": "7" * 64,
        "start_ms": origin + 346 * HOUR_MS,
        "end_ms": origin + 378 * HOUR_MS,
        "finished_at_ms": origin + 379 * HOUR_MS,
        "samples": 32,
        "passed": True,
        "trades": 2,
        "net_return": 0.02,
        "max_drawdown": 0.01,
        "environment": "internal_paper",
    }
    _ARCHIVES[str(report["data_sha256"])] = job.model_dump_json()
    return report


def _record(database: Path | str, report: dict[str, object]) -> str:
    with TemporaryDirectory(prefix="bq-review-") as directory:
        path = Path(directory) / "synthetic-research-report.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        storage = "--database" if isinstance(database, Path) else "--postgres-service"
        digest = _receipt(_review("record", storage, str(database), "--report", str(path)))["evaluation_sha256"]
    assert isinstance(digest, str)
    _EVALUATION_ARCHIVES[digest] = _ARCHIVES[str(report["data_sha256"])]
    return digest


def _approve(database: Path | str, digest: str, expected: int) -> subprocess.CompletedProcess[bytes]:
    with TemporaryDirectory(prefix="bq-native-review-") as directory:
        archive = Path(directory) / "archive.json"
        archive.write_text(_EVALUATION_ARCHIVES[digest])
        return _review(
            "approve",
            *_scope_args(database),
            "--evaluation",
            digest,
            "--archive",
            str(archive),
            "--paper-session",
            _PAPER_SESSIONS.get(digest, "missing-paper-session"),
            *(() if digest not in _PAPER_DATABASES else ("--paper-database", str(_PAPER_DATABASES[digest]))),
            "--expected-revision",
            str(expected),
            "--review-ref",
            f"sandbox-review-{expected + 1}",
        )


def _forward_report(database: Path | str, report: dict[str, object]) -> dict[str, object]:
    from test_research_paper_trial import _Market

    directory = TemporaryDirectory(prefix="bq-approval-proof-")
    _PAPER_DIRECTORIES.append(directory)
    proof_database = _database(Path(directory.name))
    source = report | {"paper": None}
    digest = _record(proof_database, source)
    session = "economic-review-" + uuid4().hex
    target = proof_database
    result = asyncio.run(
        run_paper_trial(
            target,
            PaperTrialSpec(session, digest, 2, 1),
            _Market("complete"),
            EvaluationReport.model_validate(source),
            asyncio.Event(),
        )
    )
    if result["state"] != "complete":
        raise AssertionError(_failed_trial_diagnostic(database, proof_database, result))
    sealed = result["evaluation_sha256"]
    assert isinstance(sealed, str)
    _EVALUATION_ARCHIVES[sealed] = _EVALUATION_ARCHIVES[digest]
    _PAPER_SESSIONS[sealed] = session
    _PAPER_DATABASES[sealed] = proof_database
    return _receipt(_review("evaluation", "--database", str(proof_database), "--evaluation", sealed))


def _failed_trial_diagnostic(database: Path | str, proof: Path, result: dict[str, object]) -> str:
    details = json.dumps({key: result.get(key) for key in ("state", "reason", "market_issue")}, sort_keys=True)
    if isinstance(database, Path):
        retained: Path | None = None
        try:
            with NamedTemporaryFile(
                dir=database.parent, prefix="failed-paper-trial-", suffix=".sqlite", delete=False
            ) as artifact:
                retained = Path(artifact.name)
            with (
                closing(sqlite3.connect(proof.resolve().as_uri() + "?mode=ro", uri=True)) as source,
                closing(sqlite3.connect(retained)) as destination,
            ):
                source.backup(destination)
        except (OSError, sqlite3.Error) as error:
            details += f"; proof_backup_failed={type(error).__name__}"
            if retained is not None:
                try:
                    retained.unlink()
                except OSError as cleanup_error:
                    details += f"; proof_cleanup_failed={type(cleanup_error).__name__}"
        else:
            details += f"; proof_database={retained.name}"
    return details


def test_failed_forward_trial_reports_reason_and_retains_only_synthetic_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_research_paper_trial import _Market

    database = _database(tmp_path)
    monkeypatch.setattr("test_research_paper_trial._Market", lambda _: _Market("stale"))
    with pytest.raises(AssertionError, match='"reason": "research_market_sample_unavailable"') as failed:
        _forward_report(database, _synthetic_report("trend_up"))
    assert '"state": "protected"' in str(failed.value)
    assert '"market_issue": "paper_sample_nonadvancing"' in str(failed.value)
    (retained,) = tmp_path.glob("failed-paper-trial-*.sqlite")
    assert retained.stat().st_mode & 0o777 == 0o600
    with closing(sqlite3.connect(retained.as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        event, payload = db.execute(
            "SELECT event, payload_json FROM research_paper_events ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        terminal = json.loads(payload)
        assert event == "protected" and terminal == {
            "reason": "research_market_sample_unavailable",
            "market_issue": "paper_sample_nonadvancing",
        }
        assert db.execute("SELECT count(*) FROM strategy_evaluations").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM execution_commands").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM testnet_strategy_approvals").fetchone() == (0,)
    protected = terminal | {"state": "protected"}
    text_only = _failed_trial_diagnostic("synthetic-postgres-service", retained, protected)
    assert json.loads(text_only) == protected
    failed_backup = _failed_trial_diagnostic(tmp_path / "missing" / "operator.sqlite", retained, protected)
    assert "proof_backup_failed=FileNotFoundError" in failed_backup
    assert '"reason": "research_market_sample_unavailable"' in failed_backup
    missing_proof = tmp_path / "missing-proof.sqlite"
    failed_source = _failed_trial_diagnostic(database, missing_proof, protected)
    assert "proof_backup_failed=OperationalError" in failed_source
    assert '"reason": "research_market_sample_unavailable"' in failed_source
    assert not missing_proof.exists()
    assert list(tmp_path.glob("failed-paper-trial-*.sqlite")) == [retained]


def _approved_policy(database: Path | str, *, regime: str = "trend_up") -> dict[str, object]:
    digest = _record(database, _forward_report(database, _synthetic_report(regime)))
    entry = _receipt(_approve(database, digest, 0))["roster_entry"]
    return _policy() | {"strategies": [entry]}


def test_review_fences_stale_and_invalid_evidence_and_restores_prior_approval(tmp_path: Path) -> None:
    database = _database(tmp_path)
    first = _forward_report(database, _synthetic_report("trend_up"))
    first_digest = _record(database, first)
    assert _record(database, first) == first_digest
    approved = _receipt(_approve(database, first_digest, 0))
    first_entry = approved["roster_entry"]
    assert isinstance(first_entry, dict) and first_entry["evaluation_sha256"] == first_digest
    rejected = first | {"implementation_sha256": "0" * 64}
    result = _approve(database, _record(database, rejected), 1)
    assert result.returncode == 1 and not result.stdout and result.stderr == b"Strategy research command refused\n"
    incomplete = first | {"paper": None}
    assert _approve(database, _record(database, incomplete), 1).returncode == 1
    assert _receipt(_review("status", *_scope_args(database))) == approved

    second_digest = _record(
        database, _forward_report(database, _synthetic_report("trend_down", dataset="varied-synthetic-history"))
    )
    assert _approve(database, second_digest, 0).returncode == 1
    current = _receipt(_approve(database, second_digest, 1))
    assert current != approved
    old_roster = _policy() | {"strategies": [first_entry]}
    engine = create_engine(URL.create("sqlite", database=str(database)))
    try:
        ledger = ResearchLedger(sessionmaker(engine))
        policy = StrategyPolicy.from_launcher(
            json.dumps(old_roster).encode(),
            session_id=_SCOPE.session_id,
            account_ref=_SCOPE.account_ref,
            profile_ref=_SCOPE.profile_ref,
            native_symbols=(_SYMBOL,),
        )
        with pytest.raises(ValueError, match="strategy_approval_unavailable"):
            policy.require_execution_approvals(ledger, _SCOPE, (_SYMBOL,), time_ns() // 1_000_000)
        restored = _receipt(
            _review(
                "rollback",
                *_scope_args(database),
                "--expected-revision",
                "2",
                "--restore-revision",
                "1",
                "--review-ref",
                "sandbox-reviewed-rollback",
            )
        )
        active = ledger.approval(_SCOPE, _SYMBOL, _STRATEGY)
        assert active is not None
        assert restored["approval"] == {
            "symbol": _SYMBOL,
            "strategy_id": _STRATEGY,
            "revision": 3,
            "evaluation_digest": first_digest,
            "review_ref": "sandbox-reviewed-rollback",
            "restored_revision": 1,
            "decided_at_ms": active.decided_at_ms,
        }
        with pytest.raises(ValueError, match="strategy_approval_roster_mismatch"):
            policy.require_execution_approvals(ledger, _SCOPE, (_SYMBOL,), time_ns() // 1_000_000)
        updated = StrategyPolicy.from_launcher(
            json.dumps(_policy() | {"strategies": [restored["roster_entry"]]}).encode(),
            session_id=_SCOPE.session_id,
            account_ref=_SCOPE.account_ref,
            profile_ref=_SCOPE.profile_ref,
            native_symbols=(_SYMBOL,),
        )
        updated.require_execution_approvals(ledger, _SCOPE, (_SYMBOL,), time_ns() // 1_000_000)
        with pytest.raises(ValueError, match="strategy_approval_unavailable"):
            updated.require_execution_approvals(
                ledger,
                ResearchScope(_SCOPE.session_id, _SCOPE.account_ref, "different-profile"),
                (_SYMBOL,),
                time_ns() // 1_000_000,
            )
    finally:
        engine.dispose()

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT count(*) FROM strategy_evaluations").fetchone() == (4,)
        with pytest.raises(sqlite3.IntegrityError, match="strategy research history is retained"):
            connection.execute("DELETE FROM testnet_strategy_approvals")
        with pytest.raises(sqlite3.IntegrityError, match="strategy research history is retained"):
            connection.execute("UPDATE strategy_evaluations SET report_json='{}'")
    receipt = upgrade_sqlite(database)
    recovered = restore_sqlite(receipt.backup, tmp_path / "recovered.sqlite", receipt.backup_sha256)
    assert _receipt(_review("status", *_scope_args(recovered))) == restored
    assert not list(tmp_path.glob("failed-paper-trial-*.sqlite"))


def test_record_rejects_lookahead_before_storing_evaluation(tmp_path: Path) -> None:
    database = _database(tmp_path)
    report = _synthetic_report("trend_up")
    folds = report["walk_forward"]
    assert isinstance(folds, list)
    folds[0]["train_end_ms"] = folds[0]["end_ms"]
    path = tmp_path / "overlapping-train-test.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    result = _review("record", "--database", str(database), "--report", str(path))
    assert result.returncode == 1 and not result.stdout
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT count(*) FROM strategy_evaluations").fetchone() == (0,)
