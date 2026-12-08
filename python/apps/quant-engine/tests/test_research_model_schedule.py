"""Exercise timing, retry and archived bytes through the research registry."""

import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest
from quant_data.migrations import upgrade_sqlite
from quant_data.model_evidence_store import ModelEvidenceDocument, ModelEvidenceStore
from quant_data.postgres_owner import PostgresOwner
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine import research_model_experiment, research_model_review, research_model_schedule
from quant_engine.research_cli import main as research_main
from quant_engine.research_history import HistoricalInput, artifact_digest
from quant_engine.research_model_review import FrozenReviewSpec
from quant_engine.research_model_schedule import ModelReviewSchedule, ModelScheduleSpec
from quant_engine.research_model_study import ModelStudySpec
from quant_execution.bybit_klines import HOUR_MS, ClosedCandle
from quant_execution.bybit_paper_market import BybitPaperMarket, PublicResearchHistory
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.models import InstrumentSpec
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from test_bybit_operator_order import _terminate_fixture_owner
from test_bybit_owner_process import _database
from test_research_approval_process import _receipt, _review
from test_research_history import _input
from test_research_model_artifacts import _files, _import


class _Market(BybitPaperMarket):
    def __init__(self, source: HistoricalInput) -> None:
        self._source = source
        self.attempts: list[tuple[int, int]] = []

    def history(self, first_ms: int, end_ms: int) -> PublicResearchHistory:
        self.attempts.append((first_ms, end_ms))
        if len(self.attempts) == 1:
            raise ProviderUnavailable("transport_failed")
        job = self._source
        rules = job.instrument
        instrument = InstrumentSpec(
            job.symbol,
            "BTC",
            rules.price_increment,
            rules.size_increment,
            rules.min_quantity,
            rules.max_quantity,
            rules.min_notional,
        )
        return PublicResearchHistory(
            instrument,
            job.funding_interval_hours,
            tuple(
                ClosedCandle(row.start_ms, row.open, row.high, row.low, row.close, row.volume)
                for row in job.candles
                if first_ms <= row.start_ms < end_ms
            ),
            tuple((row.timestamp_ms, row.rate) for row in job.funding if first_ms <= row.timestamp_ms < end_ms),
        )


def _schedule_fixture(
    database: Path | str, tmp_path: Path, *, extra_hours: int = 0
) -> tuple[ModelScheduleSpec, Path, Path, _Market]:
    source = {"source": "bybit_testnet_public"}
    training = _input(historical_bars=44, holdout_bars=38, fold_bars=38) | source
    template = tmp_path / "training.json"
    template_bytes = json.dumps(training).encode()
    template.write_bytes(template_bytes)
    files = _files(
        tmp_path / "study", template, "model-study", {"format_version": 1, "horizon_hours": 4, "penalties": [0.1, 1.0]}
    )
    saved = _receipt(_import("model-record", database, template, files, "--hypothesis", "Periodic frozen validation"))
    later = HistoricalInput.model_validate(
        _input(historical_bars=106 + extra_hours, holdout_bars=38, fold_bars=38) | source
    )
    market = _Market(later)
    first_end = later.candles[-12 - extra_hours].start_ms
    policy = ModelScheduleSpec.model_validate(
        {
            "format_version": 1,
            "model_version_sha256": saved["version_sha256"],
            "training_evidence_sha256": saved["evidence_sha256"],
            "first_end_ms": first_end,
            "cadence_hours": 1,
            "forecast_gap_increase_bps": 5,
            "native_gap_increase_bps": 20,
        }
    )
    config = tmp_path / "schedule.json"
    config.write_text(policy.model_dump_json(), encoding="utf-8")
    return policy, config, template, market


def test_review_schedule_waits_retries_recovers_and_exports_its_exact_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = _database(tmp_path)
    policy, config, template, market = _schedule_fixture(database, tmp_path)
    assert policy.digest() == artifact_digest(
        policy.model_dump(exclude={"run_candidate_experiments", "testnet_feedback"})
    )
    template_bytes = template.read_bytes()
    first_end = policy.first_end_ms
    due = first_end + 4 * HOUR_MS + 5_000
    now = due - 1
    monkeypatch.setattr(ModelReviewSchedule, "_clock", staticmethod(lambda: now))
    monkeypatch.setattr(research_model_schedule, "BybitPaperMarket", lambda _: market)
    engine = create_engine(URL.create("sqlite", database=str(database)))
    store = ModelEvidenceStore(sessionmaker(engine))
    worker = ModelReviewSchedule(policy, store)
    calls: list[dict[str, object]] = []
    stop = Event()
    assert worker.execute(template_bytes, watch=False, stop=stop, emit=calls.append)["state"] == "waiting"
    assert market.attempts == []
    now = due
    with pytest.raises(ValueError, match="template_or_window_mismatch"):
        worker.execute(template_bytes + b"\n", watch=False, stop=stop, emit=calls.append)
    with pytest.raises(ProviderUnavailable):
        worker.execute(template_bytes, watch=False, stop=stop, emit=calls.append)
    assert worker.status()["next_end_ms"] == first_end
    assert store.latest_scheduled_review(policy.digest()) is None
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TRIGGER reject_review_run BEFORE INSERT ON research_model_review_runs "
            "BEGIN SELECT RAISE(ABORT, 'test publication failure'); END;"
        )
    with pytest.raises(IntegrityError, match="test publication failure"):
        worker.execute(template_bytes, watch=False, stop=stop, emit=calls.append)
    assert worker.status()["next_end_ms"] == first_end
    with engine.begin() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM research_model_evidence").scalar_one() == 1
        connection.exec_driver_sql("DROP TRIGGER reject_review_run")
    assert worker.execute(template_bytes, watch=False, stop=stop, emit=calls.append)["state"] == "completed"
    assert market.attempts[0] == market.attempts[1] == market.attempts[2]
    now = due + HOUR_MS
    restarted = ModelReviewSchedule(policy, store)
    assert restarted.execute(template_bytes, watch=False, stop=stop, emit=calls.append)["state"] == "completed"
    assert restarted.status()["next_end_ms"] == first_end + 2 * HOUR_MS
    completed = store.latest_scheduled_review(policy.digest())
    assert completed is not None and completed.end_ms == first_end + HOUR_MS
    archive = store.scheduled_input(policy.digest(), completed.end_ms)
    assert hashlib.sha256(archive).hexdigest() == completed.dataset_sha256
    report = json.loads(str(store.evidence(completed.evidence_sha256)["report_text"]))
    assert report["spec"]["end_ms"] == completed.end_ms
    assert report["dataset_bytes_sha256"] == completed.dataset_sha256
    args = ("model-schedule", "--database", str(database), "--spec", str(config))
    dumped = _review(*args, "--input-at", str(completed.end_ms))
    assert dumped.returncode == 0 and dumped.stdout == archive
    assert _receipt(_review(*args, "--review-at", str(completed.end_ms)))["evidence_sha256"] == (
        completed.evidence_sha256
    )
    assert _receipt(_review(*args, "--status"))["next_end_ms"] == first_end + 2 * HOUR_MS
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("select count(*) from research_model_review_runs").fetchone() == (2,)
        assert db.execute("select count(*) from testnet_strategy_approvals").fetchone() == (0,)
        for command in (
            "UPDATE research_model_review_runs SET end_ms=end_ms",
            "DELETE FROM research_model_review_runs",
            "INSERT OR REPLACE INTO research_model_review_runs SELECT * FROM research_model_review_runs",
        ):
            with pytest.raises(sqlite3.IntegrityError, match="scheduled model review is retained"):
                db.execute(command)
    engine.dispose()
    backup = upgrade_sqlite(database)
    restored = restore_sqlite(backup.backup, tmp_path / "restored.sqlite", backup.backup_sha256)
    restored_export = _review(
        "model-schedule", "--database", str(restored), "--spec", str(config), "--input-at", str(completed.end_ms)
    )
    assert restored_export.returncode == 0 and restored_export.stdout == archive


@pytest.mark.parametrize("venue_storage", ["sqlite", "postgres"], indirect=True)
def test_scheduled_experiment_measures_disjoint_holdout_once_after_restart(
    venue_storage: tuple[Path | str, Engine], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target, engine = venue_storage
    base, _, template, market = _schedule_fixture(target, tmp_path, extra_hours=96)
    policy = base.model_copy(update={"run_candidate_experiments": True, "cadence_hours": 24})
    first_end = policy.first_end_ms
    now = first_end + 4 * HOUR_MS + 5_000
    stop = Event()
    monkeypatch.setattr(ModelReviewSchedule, "_clock", staticmethod(lambda: now))
    monkeypatch.setattr(research_model_schedule, "BybitPaperMarket", lambda _: market)
    monkeypatch.setattr(research_model_review, "_checks", lambda *_: {"forecast_error": {"triggered": True}})
    store = ModelEvidenceStore(sessionmaker(engine))
    study = research_model_experiment.run_model_study
    attempts: list[str] = []

    def run(job: HistoricalInput, spec: ModelStudySpec) -> dict[str, object]:
        report = study(job, spec)
        attempts.append(job.dataset_version)
        if len(attempts) == 1:
            stop.set()
        return report

    monkeypatch.setattr(research_model_experiment, "run_model_study", run)

    def execute(worker: ModelReviewSchedule) -> dict[str, object]:
        return worker.execute(template.read_bytes(), watch=False, stop=stop, emit=lambda _: None)

    worker = ModelReviewSchedule(policy, store)
    with pytest.raises(ProviderUnavailable):
        execute(worker)
    queued = execute(worker)["candidate_experiment"]
    assert isinstance(queued, dict) and queued["state"] == "queued" and queued["trigger_end_ms"] == first_end
    assert worker.status()["next_end_ms"] == first_end + 24 * HOUR_MS
    now += 24 * HOUR_MS
    restarted = ModelReviewSchedule(policy, store)
    assert execute(restarted)["candidate_experiment"] == queued
    assert not attempts

    now += 24 * HOUR_MS
    assert execute(restarted)["state"] == "stopped"
    assert restarted.status()["candidate_experiment"] == queued
    stop.clear()
    published = execute(ModelReviewSchedule(policy, store))
    summary = published["candidate_experiment"]
    assert isinstance(summary, dict) and summary["state"] == "completed"
    assert summary["holdout_first_feature_ms"] > queued["trigger_last_label_ms"]
    assert summary["holdout_samples"] == 35
    assert "study" not in summary and len(attempts) == 2 and attempts[0] == attempts[1]
    receipt = store.latest_scheduled_review(policy.digest())
    assert receipt is not None and receipt.end_ms == first_end + 48 * HOUR_MS
    assert receipt.dataset_sha256 == summary["dataset_sha256"]
    report = json.loads(str(store.evidence(receipt.evidence_sha256)["report_text"]))
    assert report.pop("artifact_sha256") == artifact_digest(report)
    study_report = report["scheduled_experiment"]["study"]
    assert study_report.pop("artifact_sha256") == artifact_digest(study_report) == summary["study_sha256"]
    candidate = study_report["holdout"]
    assert candidate["metrics"]["mae_bps"] == summary["candidate"]["forecast_mae_bps"]
    assert candidate["native"]["metrics"]["net_return"] == summary["candidate"]["native_net_return"]
    assert report["native"]["metrics"]["net_return"] == summary["incumbent"]["native_net_return"]

    now += 24 * HOUR_MS
    assert execute(ModelReviewSchedule(policy, store))["candidate_experiment"] == summary
    assert len(attempts) == 2 and len(store.versions("BTCUSDT", 10)) == 1
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM testnet_strategy_approvals")) == 0


@pytest.mark.parametrize("venue_storage", ["postgres"], indirect=True)
def test_postgres_schedule_loses_owner_before_publication_and_restarts_on_same_window(
    venue_storage: tuple[Path | str, Engine],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    service, engine = venue_storage
    assert isinstance(service, str)
    policy, config, template, market = _schedule_fixture(service, tmp_path)
    first_end = policy.first_end_ms
    now = first_end + 4 * HOUR_MS + 5_000
    monkeypatch.setattr(ModelReviewSchedule, "_clock", staticmethod(lambda: now))
    monkeypatch.setattr(research_model_schedule, "BybitPaperMarket", lambda _: market)
    args = ("model-schedule", "--postgres-service", f"{service}-alias", "--spec", str(config))
    monkeypatch.setattr(sys, "argv", ["quant-engine-research", *args, "--template", str(template)])
    digest = policy.digest()
    namespace, slot = 0x60000000 | int(digest[:7], 16), int(digest[7:14], 16)
    with closing(PostgresOwner.acquire(engine, (namespace, slot))):
        with pytest.raises(SystemExit) as busy:
            research_main()
        assert busy.value.code == 1 and not market.attempts
    with pytest.raises(SystemExit) as unavailable:
        research_main()
    assert unavailable.value.code == 1 and len(market.attempts) == 1

    real_review = research_model_schedule.review_model

    def review_then_terminate(
        job: HistoricalInput,
        review: FrozenReviewSpec,
        registered: dict[str, object],
        training: dict[str, object],
        dataset_sha: str,
    ) -> ModelEvidenceDocument:
        evidence = real_review(job, review, registered, training, dataset_sha)
        _terminate_fixture_owner(engine, namespace)
        return evidence

    with monkeypatch.context() as fault:
        fault.setattr(research_model_schedule, "review_model", review_then_terminate)
        with pytest.raises(SystemExit) as lost:
            research_main()
        assert lost.value.code == 1 and capsys.readouterr().out == ""
    store = ModelEvidenceStore(sessionmaker(engine))
    assert store.latest_scheduled_review(digest) is None
    assert _receipt(_review(*args, "--status"))["next_end_ms"] == first_end
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM research_model_evidence")) == 1

    research_main()
    completed = json.loads(capsys.readouterr().out)
    assert completed["state"] == "completed" and completed["latest"]["end_ms"] == first_end
    assert market.attempts[0] == market.attempts[1] == market.attempts[2]
    archived = _review(*args, "--input-at", str(first_end))
    assert archived.returncode == 0 and not archived.stderr
    assert hashlib.sha256(archived.stdout).hexdigest() == completed["latest"]["dataset_sha256"]
    assert _receipt(_review(*args, "--status"))["next_end_ms"] == first_end + HOUR_MS
