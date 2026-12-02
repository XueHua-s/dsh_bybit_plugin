"""Prove forward model signals, label causality and native paper publication."""

import asyncio
import json
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from quant_data.model_evidence_store import ModelEvidenceStore
from quant_engine.bybit_operator_frame import require_object
from quant_engine.research_cli import main as research_main
from quant_engine.research_history import HistoricalInput, artifact_digest
from quant_engine.research_model_paper import FrozenPaperModel, run_model_paper_trial
from quant_engine.research_model_review import _RetainedFit
from quant_engine.research_model_study import _sample
from quant_engine.research_paper_trial import PaperTrialFailure, PaperTrialSpec
from quant_engine.research_ridge import RidgeFit
from quant_execution.bybit_klines import HOUR_MS, WINDOW, ClosedCandle, ClosedKlines
from quant_execution.bybit_paper_market import PaperMarketSample
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import Session, sessionmaker
from test_bybit_owner_process import _database
from test_research_approval_process import _receipt, _review, _scope_args
from test_research_history import _input
from test_research_model_artifacts import _files, _import
from test_research_paper_trial import _Market

_SOURCE = {"source": "bybit_testnet_public"}
_HORIZON = 4
_D = Decimal
type _Registry = tuple[Path, sessionmaker[Session], dict[str, object], dict[str, object], bytes]


@pytest.fixture
def model_registry(tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[_Registry]:
    database = _database(tmp_path)
    engine = create_engine(URL.create("sqlite", database=str(database)))
    sessions = sessionmaker(engine)
    try:
        yield (
            database,
            sessions,
            *_retained_model(database, tmp_path, sessions, getattr(request, "param", "trade") == "trade"),
        )
    finally:
        engine.dispose()


def _retained_model(
    database: Path | str, tmp_path: Path, sessions: sessionmaker[Session], trades: bool
) -> tuple[dict[str, object], dict[str, object], bytes]:
    template = tmp_path / "training.json"
    document = _input(historical_bars=44, holdout_bars=38, fold_bars=38) | _SOURCE
    if trades:
        require_object(document["costs"]).update({"taker_fee_bps": "3", "half_spread_bps": "1"})
    raw = json.dumps(document).encode("utf-8")
    template.write_bytes(raw)
    files = _files(
        tmp_path / "study",
        template,
        "model-study",
        {"format_version": 1, "horizon_hours": _HORIZON, "penalties": [0.1, 1.0]},
    )
    registered = _receipt(_import("model-record", database, template, files, "--hypothesis", "Prospective ridge paper"))
    store = ModelEvidenceStore(sessions)
    return store.version(str(registered["version_sha256"])), store.evidence(str(registered["evidence_sha256"])), raw


def _clocked_sample(job: HistoricalInput, entry: int, digest: str) -> PaperMarketSample:
    rows = job.candles[entry - WINDOW : entry]
    at = job.candles[entry].start_ms
    window = ClosedKlines(
        job.symbol,
        at,
        tuple(ClosedCandle(row.start_ms, row.open, row.high, row.low, row.close, row.volume) for row in rows),
        digest,
    )
    quote = _Market("complete").sample().depth
    return PaperMarketSample(
        replace(quote, timestamp_ns=at * 1_000_000), window, _D("0.00005"), at + 8 * HOUR_MS, entry, 8 * HOUR_MS
    )


def test_model_paper_keeps_delayed_forecasts_and_realizes_only_closed_outcomes(
    model_registry: _Registry,
) -> None:
    _, _, manifest, training, template = model_registry
    model = FrozenPaperModel(manifest, training, template)
    with pytest.raises(ValueError, match="fit_scope_mismatch"):
        FrozenPaperModel(manifest, training, template + b"\n")
    archived = HistoricalInput.model_validate_json(template)
    later = HistoricalInput.model_validate(_input(historical_bars=92, holdout_bars=38, fold_bars=38) | _SOURCE)
    with pytest.raises(PaperTrialFailure, match="overlaps_original_holdout"):
        model.signal(_clocked_sample(later, len(archived.candles) - 1, "b" * 64))
    entry = len(archived.candles) + 7
    first = _clocked_sample(later, entry, "a" * 64)
    signal = model.signal(first)
    actual_fit = _RetainedFit.model_validate(require_object(manifest["manifest"])["fit"])
    ridge = RidgeFit(actual_fit.mean, actual_fit.scale, actual_fit.intercept, actual_fit.coefficients)
    reference = _sample(later, entry, _HORIZON)
    assert signal.facts["forecast_bps"] == ridge.predict(reference.inputs)
    assert signal.facts["feature_sha256"] == artifact_digest(reference.inputs)
    assert signal.facts["signal_cutoff_ms"] == reference.cutoff_ms
    assert signal.exposure_fraction == later.costs.exposure_fraction
    same_hour = model.signal(replace(first, candles=replace(first.candles, digest="c" * 64)))
    assert same_hour == signal
    model.signal(_clocked_sample(later, entry + _HORIZON, "d" * 64))
    assert model.outcome_summary()["resolved_forecasts"] == 0
    model.signal(_clocked_sample(later, entry + _HORIZON + 1, "e" * 64))
    report = model.outcome_summary()
    assert report["forecast_hours"] == 3 and report["resolved_forecasts"] == 1 and report["open_forecasts"] == 2
    outcomes = report["forecast_outcomes"]
    assert isinstance(outcomes, list)
    assert _D(outcomes[0]["observed_bps"]) == reference.label_bps
    assert outcomes[0]["outcome_candle_sha256"] == "e" * 64


class _ModelMarket(_Market):
    def sample(self) -> PaperMarketSample:
        return replace(super().sample(), funding_period_ms=8 * HOUR_MS)


@pytest.mark.parametrize(
    ("model_registry", "trades", "fail_seal"),
    [("trade", True, False), ("abstain", False, False), ("trade", True, True)],
    indirect=["model_registry"],
)
def test_native_model_trial_seals_research_only_evidence_and_keeps_paper_rows_immutable(
    model_registry: _Registry,
    trades: bool,
    fail_seal: bool,
) -> None:
    database, sessions, manifest, training, template = model_registry
    model = FrozenPaperModel(manifest, training, template)
    session = "ridge-paper-test"
    spec = PaperTrialSpec(session, model.training_evidence_sha256, 2, 1)
    if fail_seal:
        with closing(sqlite3.connect(database)) as db:
            db.execute(
                "CREATE TRIGGER test_reject_terminal BEFORE INSERT ON research_paper_events "
                "WHEN NEW.event='complete' BEGIN SELECT RAISE(ABORT, 'test terminal write failure'); END;"
            )
    result = asyncio.run(run_model_paper_trial(database, spec, _ModelMarket("complete"), model, asyncio.Event()))
    if fail_seal:
        assert result["state"] == "protected" and result["observations"] == 2
        assert "model_evidence_sha256" not in result
        with closing(sqlite3.connect(database)) as db:
            assert db.execute("select protected from paper_sessions where id=?", (session,)).fetchone() == (1,)
            paper_evidence = db.execute("select count(*) from research_model_evidence where kind='model_paper'")
            assert paper_evidence.fetchone() == (0,)
            assert db.execute("select count(*) from paper_native_events").fetchone()[0] > 0
        return
    assert result["state"] == "complete", result
    assert result["source_model_version_sha256"] == model.version_sha256
    sealed = str(result["model_evidence_sha256"])
    evidence = ModelEvidenceStore(sessions).evidence(sealed)
    assert evidence["kind"] == "model_paper" and evidence["state"] == "research_only"
    report = json.loads(str(evidence["report_text"]))
    assert (report["simulated_filled_orders"] >= 1) is trades
    assert report["forecast_hours"] in {1, 2} and report["resolved_forecasts"] == 0
    sealed_journal = _receipt(_review("paper-evidence", "--database", str(database), "--session", session))
    assert report["paper_evidence_sha256"] == sealed_journal["paper_evidence_sha256"]
    assert (
        "evaluation_sha256" not in result
        and _review("evaluation", "--database", str(database), "--evaluation", sealed).returncode == 1
    )
    assert (
        _review(
            "approve",
            *_scope_args(database),
            "--evaluation",
            sealed,
            "--archive",
            str(database.parent / "training.json"),
            "--paper-session",
            session,
            "--expected-revision",
            "0",
            "--review-ref",
            "review-model-paper",
        ).returncode
        == 1
    )
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("select count(*) from testnet_strategy_approvals").fetchone() == (0,)
        assert db.execute("select count(*) from strategy_evaluations").fetchone() == (0,)
        assert (db.execute("select count(*) from paper_native_events").fetchone()[0] > 0) is trades
        assert db.execute("PRAGMA recursive_triggers").fetchone() == (0,)
        with pytest.raises(sqlite3.IntegrityError, match="research paper evidence is retained"):
            db.execute("INSERT OR REPLACE INTO research_paper_events SELECT * FROM research_paper_events LIMIT 1")


@pytest.mark.parametrize("venue_storage", ["postgres"], indirect=True)
def test_postgres_model_paper_keeps_native_receipt_linked_to_frozen_training(
    venue_storage: tuple[Path | str, Engine],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    service, engine = venue_storage
    assert isinstance(service, str)
    sessions = sessionmaker(engine)
    manifest, training, _ = _retained_model(service, tmp_path, sessions, True)
    version, training_key = str(manifest["version_sha256"]), str(training["evidence_sha256"])
    session = "ridge-postgres-paper"
    monkeypatch.setattr("quant_engine.research_cli.BybitPaperMarket", lambda _: _ModelMarket("complete"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "quant-engine-research",
            "model-paper-trial",
            "--postgres-service",
            service,
            "--session",
            session,
            "--version",
            version,
            "--evidence",
            training_key,
            "--template",
            str(tmp_path / "training.json"),
            "--observations",
            "2",
            "--interval-seconds",
            "1",
        ],
    )
    research_main()
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "complete" and result["observations"] == 2
    assert result["source_model_version_sha256"] == version and result["training_evidence_sha256"] == training_key
    alias = ("--postgres-service", f"{service}-alias")
    digest = result["model_evidence_sha256"]
    recorded = _receipt(_review("model-evidence", *alias, "--evidence", digest))
    assert recorded["kind"] == "model_paper" and recorded["state"] == "research_only"
    saved = _receipt(_review("paper-evidence", *alias, "--session", session))
    report = json.loads(str(recorded["report_text"]))
    assert report["paper_evidence_sha256"] == saved["paper_evidence_sha256"]
    assert report["simulated_filled_orders"] > 0 and report["training_evidence_sha256"] == training_key
