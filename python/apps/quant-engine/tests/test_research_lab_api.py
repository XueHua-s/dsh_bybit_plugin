"""Research operation receipts are scoped, reproducible and separate from approvals."""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
import test_research_model_artifacts
import uvicorn
from alembic import command
from market_http_fixture import MARKET_CAPABILITY, create_test_app, market_client
from quant_data.migrations import migration_config, upgrade_sqlite
from quant_data.model_evidence_store import ModelEvidenceDocument
from quant_data.research_artifacts import (
    CANDIDATE_VALIDATION_REVISION,
    RESEARCH_ARTIFACT_REVISION,
    ResearchArtifactStore,
)
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine.local_capability import LocalCapabilityBroker
from quant_engine.research_factor import research_factor
from quant_engine.research_history import HistoricalInput
from quant_engine.research_lab_model import ResearchModelLedger
from quant_engine.research_strategy_api import load_strategy_datasets
from quant_engine.service import EngineService
from quant_execution.bybit_klines import HOUR_MS
from sqlalchemy import text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.exc import DBAPIError, IntegrityError
from test_bybit_owner_process import _process_environment
from test_paper_capability_process import free_port
from test_research_approval_process import _receipt, _review
from test_research_history import _input
from test_research_model_artifacts import _import
from test_service import Socket

_ROOT = "/api/v1/research"
model_study = test_research_model_artifacts.study


@pytest.fixture
def artifacts(tmp_path: Path) -> Path:
    path = tmp_path / "artifacts.sqlite"
    config = migration_config()
    config.set_main_option("sqlalchemy.url", URL.create("sqlite", database=str(path)).render_as_string())
    command.upgrade(config, "0014_paper_journal_guards")
    with pytest.raises(ValueError, match="requires_migration"):
        ResearchArtifactStore(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    upgrade = upgrade_sqlite(path, RESEARCH_ARTIFACT_REVISION)
    assert upgrade.backup_sha256 == before
    with closing(sqlite3.connect(path)) as database:
        assert database.execute("select version_num from alembic_version").fetchone() == (RESEARCH_ARTIFACT_REVISION,)
    return path


async def _offline_connector(_url: str) -> Socket:
    return Socket()


def _offline_engine() -> EngineService:
    return EngineService(("BTCUSDT",), connector=_offline_connector)


def _future_archive(tmp_path: Path) -> Path:
    rows = _input(historical_bars=95, holdout_bars=38, fold_bars=38)
    archive = tmp_path / "later.json"
    archive.write_text(json.dumps(rows | {"dataset_version": "mock-later-window"}))
    return archive


def _independent_archive(archive: Path) -> Path:
    original = HistoricalInput.model_validate_json(archive.read_bytes())
    offset = 20 * 24 * HOUR_MS
    later = archive.with_name("independent.json")
    later.write_text(
        json.dumps(
            original.model_dump(mode="json")
            | {
                "dataset_version": "mock-independent-window",
                "candles": [
                    row.model_dump(mode="json") | {"start_ms": row.start_ms + offset} for row in original.candles
                ],
                "funding": [
                    row.model_dump(mode="json") | {"timestamp_ms": row.timestamp_ms + offset}
                    for row in original.funding
                ],
            }
        )
    )
    return later


def test_factor_report_respects_partition_cutoffs(tmp_path: Path) -> None:
    archive = _future_archive(tmp_path)
    job, scope = load_strategy_datasets([archive])[0]
    summary, facts = research_factor(job, scope, "ROC5", 4)
    first = summary.windows[0]
    assert first.samples >= 30 and first.status == "observed" and first.pearson_ic is not None
    assert first.earliest_cutoff_ms is not None and first.earliest_cutoff_ms < first.start_ms
    assert first.latest_label_ms is not None and first.latest_label_ms < first.end_ms
    raw = json.loads(archive.read_bytes())
    for bar in raw["candles"]:
        if bar["start_ms"] >= first.end_ms:
            bar.update({"close": "1000", "high": "1000"})
    archive.write_text(json.dumps(raw))
    later, changed_scope = load_strategy_datasets([archive])[0]
    changed, changed_facts = research_factor(later, changed_scope, "ROC5", 4)
    assert changed.dataset.archive_bytes_sha256 != summary.dataset.archive_bytes_sha256
    assert changed.windows[0] == first and changed_facts[0] == facts[0]
    assert changed.windows[1].sample_sha256 != summary.windows[1].sample_sha256


def test_candidate_is_idempotent_and_research_only_after_database_restore(tmp_path: Path, artifacts: Path) -> None:
    archive = _future_archive(tmp_path)
    datasets = load_strategy_datasets([archive])
    version = datasets[0][1].dataset_version
    store = ResearchArtifactStore(artifacts)
    try:
        with market_client(
            create_test_app(
                ("BTCUSDT",), service=_offline_engine(), strategy_datasets=datasets, research_artifacts=store
            )
        ) as client:
            response = client.post(
                f"{_ROOT}/factors", json={"dataset_version": version, "factor": "ROC5", "horizon_hours": 4}
            )
            assert response.status_code == 200
            factor = response.json()
            assert "observations" not in response.text
            request = {
                "dataset_version": version,
                "factor_report_sha256": factor["report_sha256"],
                "strategy": {"strategy_id": "sma_cross", "version": "0.1.0"},
                "expected_relationship": "negative",
                "parameters": [{"name": "fast", "value": 12}],
            }
            assert client.post(f"{_ROOT}/candidates", json=request | {"code": "text"}).status_code == 422
            assert (
                client.post(
                    f"{_ROOT}/candidates", json=request | {"parameters": [{"name": "fast", "value": 55}]}
                ).status_code
                == 422
            )
            assert (
                client.post(
                    f"{_ROOT}/candidates", json=request | {"parameters": [{"name": "max_exposure", "value": 1}]}
                ).status_code
                == 422
            )
            assert (
                client.post(f"{_ROOT}/candidates", json=request | {"factor_report_sha256": "e" * 64}).status_code == 404
            )
            response = client.post(f"{_ROOT}/candidates", json=request)
            assert response.status_code == 200
            candidate = response.json()
            assert candidate["summary"]["status"] == "awaiting_independent_validation"
            assert candidate["summary"]["evidence_last_label_ms"] == max(
                row["latest_label_ms"] for row in factor["summary"]["windows"]
            )
            assert candidate["summary"]["required_validation"][-2:] == ["paper", "review"]
            assert candidate["deployment_eligible"] is False and candidate["research_only"] is True
            assert candidate == client.post(f"{_ROOT}/candidates", json=request).json()
            assert client.get(f"{_ROOT}/reports/factor/{candidate['report_sha256']}").status_code == 404
            item = {key: candidate[key] for key in ("report_sha256", "created_at_ms", "summary")}
            assert client.get(f"{_ROOT}/candidates").json() == {"items": [item]}
            comparison = {"candidate_report_sha256": candidate["report_sha256"], "dataset_version": version}
            assert client.post(f"{_ROOT}/candidate-validations", json=comparison).status_code == 503
    finally:
        store.close()

    upgrade_sqlite(artifacts, CANDIDATE_VALIDATION_REVISION)
    expanded = load_strategy_datasets([archive, _independent_archive(archive)])
    with market_client(
        create_test_app(
            ("BTCUSDT",),
            service=_offline_engine(),
            strategy_datasets=expanded,
            research_artifacts=ResearchArtifactStore(artifacts),
        )
    ) as client:
        assert client.get(f"{_ROOT}/candidates").json() == {"items": [item]}
        assert client.post(f"{_ROOT}/candidate-validations", json=comparison).status_code == 422
        request = comparison | {"dataset_version": expanded[1][1].dataset_version}
        response = client.post(f"{_ROOT}/candidate-validations", json=request)
        assert response.status_code == 200, response.text
        verified = response.json()
        assert verified["research_only"] is True and verified["deployment_eligible"] is False
        assert client.post(f"{_ROOT}/candidate-validations", json=request).json() == verified
        native = verified["summary"]["windows"][-1]
        assert native["phase"] == "native"
        assert native["candidate"]["filled_orders"] > 0 and native["baseline"]["filled_orders"] > 0
        assert native["candidate"]["trace_sha256"] != native["baseline"]["trace_sha256"]
        with closing(sqlite3.connect(artifacts)) as database:
            for statement in (
                "UPDATE research_artifacts SET digest=digest",
                "DELETE FROM research_artifacts",
                "INSERT OR REPLACE INTO research_artifacts SELECT * FROM research_artifacts",
            ):
                with pytest.raises(sqlite3.IntegrityError, match="research artifacts are retained"):
                    database.execute(statement)
            assert database.execute("select count(*) from research_artifacts").fetchone() == (3,)
            assert database.execute("select count(*) from testnet_strategy_approvals").fetchone() == (0,)

    config = migration_config()
    config.set_main_option("sqlalchemy.url", URL.create("sqlite", database=str(artifacts)).render_as_string())
    with pytest.raises(RuntimeError, match="candidate validation contains user data"):
        command.downgrade(config, "0025_testnet_account_scope")

    backup = tmp_path / "backup.sqlite"
    with closing(sqlite3.connect(artifacts)) as source, closing(sqlite3.connect(backup)) as copy:
        source.backup(copy)
    restored = tmp_path / "restored.sqlite"
    restore_sqlite(backup, restored, hashlib.sha256(backup.read_bytes()).hexdigest())
    with market_client(
        create_test_app(("BTCUSDT",), service=_offline_engine(), research_artifacts=ResearchArtifactStore(restored))
    ) as restored_client:
        assert (
            restored_client.get(f"{_ROOT}/reports/strategy_candidate/{candidate['report_sha256']}").json() == candidate
        )
        assert restored_client.get(f"{_ROOT}/candidates").json() == {"items": [item]}
        path = f"{_ROOT}/reports/strategy_candidate_validation/{verified['report_sha256']}"
        assert restored_client.get(path).json() == verified


@pytest.mark.parametrize("venue_storage", ["postgres"], indirect=True)
def test_postgres_research_artifacts_reject_same_database_alias_and_retain_receipts(
    venue_storage: tuple[Path | str, Engine],
    tmp_path: Path,
    market_socket: Path,
) -> None:
    service, engine = venue_storage
    assert isinstance(service, str)
    alias = f"{service}-alias"
    refused = subprocess.run(
        [
            str(Path(sys.executable).with_name("quant-engine")),
            "--symbols",
            "BTCUSDT",
            "--capability-socket",
            str(market_socket),
            "--postgres-service",
            alias,
            "--research-artifacts-postgres-service",
            service,
        ],
        env=_process_environment(True),
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert refused.returncode == 2 and b"must be a separate database" in refused.stderr and not refused.stdout

    original = _future_archive(tmp_path)
    datasets = load_strategy_datasets([original, _independent_archive(original)])
    version = datasets[0][1].dataset_version
    factor_request = {"dataset_version": version, "factor": "ROC5", "horizon_hours": 4}
    with market_client(
        create_test_app(
            ("BTCUSDT",),
            service=_offline_engine(),
            strategy_datasets=datasets,
            research_artifacts=ResearchArtifactStore(service),
        )
    ) as client:
        response = client.post(f"{_ROOT}/factors", json=factor_request)
        assert response.status_code == 200
        factor = response.json()
        request = {
            "dataset_version": version,
            "factor_report_sha256": factor["report_sha256"],
            "strategy": {"strategy_id": "sma_cross", "version": "0.1.0"},
            "expected_relationship": "negative",
            "parameters": [{"name": "fast", "value": 12}],
        }
        proposed = client.post(f"{_ROOT}/candidates", json=request)
        assert proposed.status_code == 200
        receipt = proposed.json()
        assert receipt["research_only"] and not receipt["deployment_eligible"]
        assert client.post(f"{_ROOT}/candidates", json=request).json() == receipt
        compared = client.post(
            f"{_ROOT}/candidate-validations",
            json={
                "candidate_report_sha256": receipt["report_sha256"],
                "dataset_version": datasets[1][1].dataset_version,
            },
        )
        assert compared.status_code == 200, compared.text
        verified = compared.json()

    for sql in ("UPDATE research_artifacts SET digest=digest", "DELETE FROM research_artifacts"):
        with engine.begin() as db, pytest.raises(IntegrityError, match="research artifacts are retained"):
            db.exec_driver_sql(sql)
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM research_artifacts")) == 3
        assert db.scalar(text("SELECT count(*) FROM testnet_strategy_approvals")) == 0
    with market_client(
        create_test_app(
            ("BTCUSDT",),
            service=_offline_engine(),
            strategy_datasets=datasets,
            research_artifacts=ResearchArtifactStore(alias),
        )
    ) as restarted:
        assert restarted.get(f"{_ROOT}/reports/factor/{factor['report_sha256']}").json() == factor
        assert restarted.get(f"{_ROOT}/reports/strategy_candidate/{receipt['report_sha256']}").json() == receipt
        path = f"{_ROOT}/reports/strategy_candidate_validation/{verified['report_sha256']}"
        assert restarted.get(path).json() == verified


def test_model_review_is_scope_checked_and_source_ledger_is_read_only(
    tmp_path: Path, artifacts: Path, model_study: tuple[Path, Path, tuple[Path, Path, Path]]
) -> None:
    training, original_archive, files = model_study
    saved = _receipt(_import("model-record", training, original_archive, files, "--hypothesis", "Frozen factor study"))
    original_bytes = training.read_bytes()
    archive = _future_archive(tmp_path)
    datasets = load_strategy_datasets([archive])
    raw = json.loads(archive.read_text())
    review = {
        "format_version": 1,
        "end_ms": raw["candles"][-4]["start_ms"],
        "forecast_gap_increase_bps": 5,
        "native_gap_increase_bps": 20,
    }
    request = {
        "dataset_version": datasets[0][1].dataset_version,
        "version_sha256": saved["version_sha256"],
        "training_evidence_sha256": saved["evidence_sha256"],
        "review": review,
    }
    with market_client(
        create_test_app(
            ("BTCUSDT",),
            service=_offline_engine(),
            strategy_datasets=datasets,
            research_artifacts=ResearchArtifactStore(artifacts),
            model_ledger=ResearchModelLedger(training),
        )
    ) as client:
        overlapping = json.loads(original_archive.read_bytes())["candles"][-4]["start_ms"]
        assert (
            client.post(
                f"{_ROOT}/model-evaluations", json=request | {"review": review | {"end_ms": overlapping}}
            ).status_code
            == 422
        )
        assert (
            client.post(f"{_ROOT}/model-evaluations", json=request | {"training_evidence_sha256": "a" * 64}).status_code
            == 404
        )
        response = client.post(f"{_ROOT}/model-evaluations", json=request)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["summary"]["first_signal_cutoff_ms"] > result["summary"]["last_original_label_ms"]
        assert result["summary"]["review"] == review
        assert result["summary"]["forecast"]["samples"] >= 30 and "predictions" not in response.text
        readback = client.get(f"{_ROOT}/reports/model_evaluation/{result['report_sha256']}")
        assert readback.json() == result
        evidence = client.get(f"{_ROOT}/reports/registered_model_evidence/{saved['evidence_sha256']}")
        assert evidence.status_code == 200
        assert evidence.json()["summary"]["version_sha256"] == saved["version_sha256"]
        assert "report_text" not in evidence.text and "hypothesis" not in evidence.text
    assert training.read_bytes() == original_bytes


@pytest.mark.parametrize("venue_storage", ["postgres"], indirect=True)
def test_postgres_model_registry_deduplicates_and_serves_evidence_read_only(
    model_study: tuple[Path, Path, tuple[Path, Path, Path]], venue_storage: tuple[Path | str, Engine]
) -> None:
    _, archive, files = model_study
    service, engine = venue_storage
    assert isinstance(service, str)
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(
            pool.map(
                lambda _: _receipt(
                    _import(
                        "model-record",
                        service,
                        archive,
                        files,
                        "--hypothesis",
                        "Frozen factor study",
                    )
                ),
                range(2),
            )
        )
    original, replay = receipts
    assert original == replay and original["state"] == "research_only"
    version, evidence = str(original["version_sha256"]), str(original["evidence_sha256"])
    retained = _receipt(_review("model-evidence", "--postgres-service", f"{service}-alias", "--evidence", evidence))
    assert retained["report_text"] == files[1].read_text(encoding="utf-8")

    with closing(ResearchModelLedger(f"{service}-alias")) as ledger:
        with pytest.raises(DBAPIError) as rejected:
            ledger.records.record(
                {"symbol": "BTCUSDT", "other_version": True},
                ModelEvidenceDocument("purged_model", "a" * 64, "{}", {}),
                1,
            )
        assert getattr(rejected.value.orig, "sqlstate", None) == "25006"
        with market_client(create_test_app(("BTCUSDT",), service=_offline_engine(), model_ledger=ledger)) as client:
            response = client.get(f"{_ROOT}/reports/registered_model_evidence/{evidence}")
            assert response.status_code == 200
            assert response.json()["summary"]["version_sha256"] == version
            assert response.json()["deployment_eligible"] is False
            assert "report_text" not in response.text and "hypothesis" not in response.text
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM research_model_versions")) == 1
        assert db.scalar(text("SELECT count(*) FROM research_model_evidence")) == 1


@pytest.mark.skipif(os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1", reason="requires built DSH Host")
def test_research_lab_through_built_host(
    tmp_path: Path, artifacts: Path, model_study: tuple[Path, Path, tuple[Path, Path, Path]], market_socket: Path
) -> None:
    training, original_archive, files = model_study
    saved = _receipt(
        _import("model-record", training, original_archive, files, "--hypothesis", "Offline process study")
    )
    archive = _future_archive(tmp_path)
    datasets = load_strategy_datasets([archive, _independent_archive(archive)])
    target = json.loads(archive.read_bytes())["candles"][-4]["start_ms"]
    upgrade_sqlite(artifacts, CANDIDATE_VALIDATION_REVISION)
    store, models = ResearchArtifactStore(artifacts), ResearchModelLedger(training)
    port = free_port()
    authority = f"127.0.0.1:{port}"
    broker = LocalCapabilityBroker(market_socket, MARKET_CAPABILITY, f"http://{authority}", environment="market")
    app = create_test_app(
        ("BTCUSDT",),
        authority=authority,
        broker=broker,
        service=_offline_engine(),
        strategy_datasets=datasets,
        research_artifacts=store,
        model_ledger=models,
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server.started
        process = subprocess.run(
            [
                "node",
                "apps/dsh-plugin/test/research-lab-process.ts",
                f"http://127.0.0.1:{port}",
                datasets[0][1].dataset_version,
                str(saved["version_sha256"]),
                str(saved["evidence_sha256"]),
                str(target),
                datasets[1][1].dataset_version,
                str(market_socket),
            ],
            env={"PATH": os.environ["PATH"]},
            cwd=Path(__file__).resolve().parents[4],
            capture_output=True,
            timeout=25,
            check=False,
        )
        assert process.returncode == 0, process.stderr.decode()
        assert json.loads(process.stdout)["ok"] is True
    finally:
        server.should_exit = True
        worker.join(timeout=5)
        store.close()
        models.close()
    assert not worker.is_alive()
    assert not market_socket.exists()
