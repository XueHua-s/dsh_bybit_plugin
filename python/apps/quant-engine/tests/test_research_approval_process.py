"""Exercise the local review CLI and the execution-side evidence fence."""

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time_ns

import pytest
from quant_data.migrations import upgrade_sqlite
from quant_data.research_ledger import ResearchLedger, ResearchScope
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine.bybit_strategy_policy import TestnetStrategyPolicy as StrategyPolicy
from quant_execution.bybit_klines import HOUR_MS
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from test_bybit_owner_process import _database, _process_environment
from test_bybit_strategy_plan_process import _policy

_SCOPE = ResearchScope("owner-fixture-session", "fixture-account", "fixture-profile")
_SYMBOL = "BTCUSDT"
_STRATEGY = "sma_cross"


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
    identity = _receipt(_review("identity", "--strategy-id", _STRATEGY))
    origin = (time_ns() // 1_000_000 // HOUR_MS - 260) * HOUR_MS

    def at(hour: int) -> int:
        return origin + hour * HOUR_MS

    def window(start: int, end: int, finished: int, tag: str) -> dict[str, object]:
        return {
            "artifact_sha256": tag * 64,
            "start_ms": at(start),
            "end_ms": at(end),
            "finished_at_ms": at(finished),
            "samples": end - start,
            "passed": True,
            "trades": 2,
            "net_return": 0.02,
            "max_drawdown": 0.01,
        }

    return {
        **identity,
        "format_version": 1,
        "hypothesis": "Synthetic research evidence for process tests",
        "symbol": _SYMBOL,
        "market": "linear",
        "interval": "1h",
        "model_version": "fixture-rules",
        "dataset_version": dataset,
        "data_sha256": "e" * 64,
        "cost_model_sha256": "b" * 64,
        "isolated": {
            "artifact_sha256": "1" * 64,
            "runtime_sha256": "a" * 64,
            "passed": True,
            "finished_at_ms": at(200),
            "credential_free": True,
            "network_disabled": True,
        },
        "backtest": window(0, 50, 201, "2"),
        "out_of_sample": {
            **window(50, 100, 202, "3"),
            "score": 0.5,
            "confidence": 0.9,
            "expected_cost_bps": 25.0,
            "regimes": [regime],
        },
        "walk_forward": [
            {**window(100, 140, 203, "4"), "train_start_ms": at(0), "train_end_ms": at(100)},
            {**window(140, 180, 204, "5"), "train_start_ms": at(40), "train_end_ms": at(140)},
        ],
        "native": {**window(0, 180, 205, "6"), "engine": "nautilus_trader"},
        "paper": {**window(206, 238, 239, "7"), "environment": "internal_paper"},
    }


def _record(database: Path | str, report: dict[str, object]) -> str:
    with TemporaryDirectory(prefix="bq-review-") as directory:
        path = Path(directory) / "synthetic-research-report.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        storage = "--database" if isinstance(database, Path) else "--postgres-service"
        digest = _receipt(_review("record", storage, str(database), "--report", str(path)))["evaluation_sha256"]
    assert isinstance(digest, str)
    return digest


def _approve(database: Path | str, digest: str, expected: int) -> subprocess.CompletedProcess[bytes]:
    return _review(
        "approve",
        *_scope_args(database),
        "--evaluation",
        digest,
        "--expected-revision",
        str(expected),
        "--review-ref",
        f"sandbox-review-{expected + 1}",
    )


def _approved_policy(database: Path | str, *, regime: str = "trend_up") -> dict[str, object]:
    digest = _record(database, _synthetic_report(regime))
    entry = _receipt(_approve(database, digest, 0))["roster_entry"]
    return _policy() | {"strategies": [entry]}


def test_review_fences_stale_and_invalid_evidence_and_restores_prior_approval(tmp_path: Path) -> None:
    database = _database(tmp_path)
    first = _synthetic_report("trend_up")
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

    second_digest = _record(database, _synthetic_report("trend_down", dataset="varied-synthetic-history"))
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
