"""Prospective evidence must come from a fresh clocked native paper session."""

import asyncio
import json
import sqlite3
import sys
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from time import sleep, time_ns

import pytest
from quant_data.admission_contracts import PaperFundingSettlement
from quant_data.paper_trial_store import PaperTrialStore
from quant_data.postgres_owner import PAPER_OWNER_LOCK, PostgresOwner
from quant_data.research_ledger import ResearchLedger
from quant_engine import research_paper_trial
from quant_engine.research_cli import main as research_main
from quant_engine.research_evaluation import EvaluationReport
from quant_engine.research_paper_trial import PaperTrialSpec, run_paper_trial
from quant_execution.bybit_klines import HOUR_MS, WINDOW, ClosedCandle, ClosedKlines
from quant_execution.bybit_paper_market import PaperMarketSample
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.models import InstrumentSpec
from quant_execution.paper_models import PaperDepth
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import sessionmaker
from test_bybit_operator_order import _terminate_fixture_owner
from test_bybit_owner_process import _database
from test_research_approval_process import _receipt, _record, _review, _synthetic_report

_D = Decimal
_NS_PER_MS = 1_000_000
_SESSION = "isolated-forward-test"
_FUNDED = {"funding_debit", "funding_credit"}


class _Market:
    def __init__(self, case: str) -> None:
        self._case = case
        self._sample = 0
        self._deadline = time_ns() // _NS_PER_MS + HOUR_MS

    def instrument(self) -> InstrumentSpec:
        return InstrumentSpec("BTCUSDT", "BTC", _D("0.1"), _D("0.001"), _D("0.001"), _D(100), _D(5))

    def funding(self, settled_at_ms: int) -> PaperFundingSettlement:
        assert self._case in _FUNDED and settled_at_ms == self._deadline
        rate = _D("-0.0002") if self._case == "funding_credit" else _D("0.0002")
        return PaperFundingSettlement("BTCUSDT", settled_at_ms, rate, _D(10009))

    def sample(self) -> PaperMarketSample:
        self._sample += 1
        stamp = time_ns() // _NS_PER_MS
        if self._case in _FUNDED:
            if self._sample == 1:
                # Leave time for the spawned owner to become ready and record the first sample.
                self._deadline = stamp + 20_000
            if self._sample >= 3 and stamp <= self._deadline:
                sleep((self._deadline - stamp + 5) / 1000)
                stamp = time_ns() // _NS_PER_MS
        end = stamp // HOUR_MS * HOUR_MS
        rows = tuple(
            ClosedCandle(
                end - (WINDOW - index) * HOUR_MS,
                _D(10000 + index),
                _D(10001 + index),
                _D(9999 + index),
                _D(10000 + index),
                _D(400),
            )
            for index in range(WINDOW)
        )
        depth_time = (stamp - 60_000) * _NS_PER_MS if self._case == "stale" else time_ns()
        rolled = stamp >= self._deadline or (self._case == "funding_change" and self._sample > 2)
        next_funding = self._deadline + int(rolled) * HOUR_MS
        return PaperMarketSample(
            PaperDepth(_D("9999.9"), _D(10000), _D("0.2"), _D("0.2"), depth_time, "BTCUSDT"),
            ClosedKlines("BTCUSDT", end, rows, "a" * 64),
            _D("0.0001"),
            next_funding,
            self._sample,
            HOUR_MS,
        )


@pytest.mark.parametrize("case", ["complete", "funding_change", "stale", "funding_debit", "funding_credit"])
def test_research_trial_seals_only_order_evidence_from_its_own_fresh_paper_session(tmp_path: Path, case: str) -> None:
    database = _database(tmp_path)
    digest = _record(database, _synthetic_report("trend_up") | {"paper": None})
    engine = create_engine(URL.create("sqlite", database=str(database)))
    completed = case == "complete" or case in _FUNDED
    try:
        sessions = sessionmaker(engine)
        ledger = ResearchLedger(sessions)
        report = EvaluationReport.model_validate_json(ledger.evaluation(digest))
        result = asyncio.run(
            run_paper_trial(database, PaperTrialSpec(_SESSION, digest, 2, 1), _Market(case), report, asyncio.Event())
        )
        assert result["source_evaluation_sha256"] == digest
        if completed:
            assert result["state"] == "complete", result
            assert result["observations"] == 2
            sealed = result["evaluation_sha256"]
            assert isinstance(sealed, str) and sealed != digest
            measured = EvaluationReport.model_validate_json(ledger.evaluation(sealed))
            assert measured.paper is not None and measured.paper.trades >= 1
            assert measured.paper.artifact_sha256 == result["paper_evidence_sha256"]
            assert measured.native is not None and measured.native == report.native
            assert measured.paper.start_ms > measured.native.finished_at_ms
            exported = _receipt(_review("evaluation", "--database", str(database), "--evaluation", sealed))
            assert exported == measured.model_dump(mode="json")
            evidence = _receipt(_review("paper-evidence", "--database", str(database), "--session", _SESSION))
            assert evidence["paper_evidence_sha256"] == measured.paper.artifact_sha256
            rows = evidence["events"]
            assert isinstance(rows, list)
            assert [row[0] for row in rows] == (
                ["started", "sample", "funding", "sample"] if case in _FUNDED else ["started", "sample", "sample"]
            )
        else:
            assert result["state"] == "protected", result
            assert result["reason"] == (
                "research_trial_funding_boundary" if case == "funding_change" else "research_market_sample_unavailable"
            )
            assert "evaluation_sha256" not in result
            if case == "stale":
                assert result["market_issue"] == "paper_sample_nonadvancing"
        assert _receipt(_review("paper-status", "--database", str(database), "--session", _SESSION)) == result
    finally:
        engine.dispose()
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT count(*) FROM testnet_strategy_approvals").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM strategy_evaluations").fetchone() == (2 if completed else 1,)
        if completed:
            observations = [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT payload_json FROM research_paper_events WHERE event='sample' ORDER BY sequence"
                )
            ]
            filled_ids = [row["command_id"] for row in observations if Decimal(row["filled_quantity"]) > 0]
            assert len(observations[0]["candles"]) == WINDOW
            assert "candles" not in observations[1]
            assert filled_ids and all(
                db.execute(
                    "SELECT count(*) FROM paper_native_events WHERE command_id=? AND cumulative_filled != '0'",
                    (command_id,),
                ).fetchone()[0]
                > 0
                for command_id in filled_ids
            )
            with pytest.raises(sqlite3.IntegrityError, match="research paper evidence is retained"):
                db.execute("DELETE FROM research_paper_events")
            if case in _FUNDED:
                row = db.execute(
                    "SELECT sequence, payload_json FROM research_paper_events WHERE event='funding'"
                ).fetchall()
                assert len(row) == 1 and row[0][0] == 2
                cash = json.loads(row[0][1])
                qty, mark, rate = (Decimal(cash[field]) for field in ("position_quantity", "mark", "rate"))
                amount = Decimal(cash["cash_delta"])
                assert qty > 0 and amount
                assert amount == -(qty * mark * rate)
                assert (amount > 0) == (case == "funding_credit")
                assert Decimal(cash["balance_before"]) == Decimal(observations[0]["balance"])
                assert Decimal(cash["balance_after"]) == Decimal(cash["balance_before"]) + amount


@pytest.mark.parametrize("venue_storage", ["postgres"], indirect=True)
@pytest.mark.parametrize("case", ["funding_credit", "lease_loss"])
def test_postgres_research_trial_preserves_native_evidence_and_fences_publication(
    venue_storage: tuple[Path | str, Engine],
    case: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    service, engine = venue_storage
    assert isinstance(service, str)
    digest = _record(service, _synthetic_report("trend_up") | {"paper": None})
    market = _Market("funding_credit" if case == "funding_credit" else "complete")
    monkeypatch.setattr("quant_engine.research_cli.BybitPaperMarket", lambda _: market)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "quant-engine-research",
            "paper-trial",
            "--postgres-service",
            service,
            "--session",
            _SESSION,
            "--evaluation",
            digest,
            "--observations",
            "2",
            "--interval-seconds",
            "1",
        ],
    )
    with closing(PostgresOwner.acquire(engine, PAPER_OWNER_LOCK)):
        with pytest.raises(SystemExit) as busy:
            research_main()
        assert busy.value.code == 1 and capsys.readouterr().out == ""
        with engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM research_paper_events")) == 0

    if case == "lease_loss":
        original = PaperTrialStore.complete

        def terminate_before_publication(journal: PaperTrialStore, now_ns: int, evidence: str, report: str) -> None:
            _terminate_fixture_owner(engine, PAPER_OWNER_LOCK[0])
            original(journal, now_ns, evidence, report)

        monkeypatch.setattr(PaperTrialStore, "complete", terminate_before_publication)
        with pytest.raises(SystemExit) as protected:
            research_main()
        assert protected.value.code == 1
    else:
        research_main()
    result = json.loads(capsys.readouterr().out)
    assert result["observations"] == 2
    alias = ("--postgres-service", f"{service}-alias", "--session", _SESSION)
    assert _receipt(_review("paper-status", *alias)) == result
    evidence = _receipt(_review("paper-evidence", *alias))
    rows = evidence["events"]
    assert isinstance(rows, list)
    assert [row[0] for row in rows] == (
        ["started", "sample", "funding", "sample"] if case == "funding_credit" else ["started", "sample", "sample"]
    )
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM paper_native_events WHERE cumulative_filled != '0'")) > 0
        assert db.scalar(text("SELECT count(*) FROM strategy_evaluations")) == (2 if case == "funding_credit" else 1)
        assert db.scalar(text("SELECT protected FROM paper_sessions WHERE id=:id"), {"id": _SESSION}) == 1
    if case == "funding_credit":
        assert result["state"] == "complete"
        cash = json.loads(rows[2][2])
        assert Decimal(cash["cash_delta"]) > 0
        assert result["paper_evidence_sha256"] == evidence["paper_evidence_sha256"]
    else:
        assert result["state"] == "protected" and result["reason"] == "database_ownership_lost"
        assert "evaluation_sha256" not in result


def test_public_observation_retries_transient_rollover_and_seals_sanitized_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    elapsed = 0.0
    read_attempts = 0

    def advance() -> float:
        return elapsed

    async def wait(stop: asyncio.Event, seconds: float) -> bool:
        nonlocal elapsed
        elapsed += seconds
        return stop.is_set()

    def delayed_quote() -> str:
        nonlocal read_attempts
        read_attempts += 1
        if read_attempts <= 5:
            raise ProviderUnavailable("strategy_kline_window_incomplete")
        return "fresh"

    def unavailable() -> str:
        raise ProviderUnavailable("untrusted raw error text")

    monkeypatch.setattr(research_paper_trial, "monotonic", advance)
    monkeypatch.setattr(research_paper_trial, "_wait_for_stop", wait)
    budget = PaperTrialSpec(_SESSION, "unused", 45, 600).market_retry_seconds
    assert budget == 300
    assert (
        asyncio.run(
            research_paper_trial._read_market(
                delayed_quote, asyncio.Event(), budget_seconds=budget, failure="unavailable"
            )
        )
        == "fresh"
    )
    assert read_attempts == 6 and elapsed == 30

    elapsed = 0
    with pytest.raises(research_paper_trial.PaperTrialFailure, match="market_failure") as error:
        asyncio.run(
            research_paper_trial._read_market(unavailable, asyncio.Event(), budget_seconds=5, failure="market_failure")
        )
    assert elapsed == 5 and error.value.market_issue == "unavailable"
    stop = asyncio.Event()
    stop.set()
    with pytest.raises(research_paper_trial.PaperTrialFailure, match="interrupted"):
        asyncio.run(research_paper_trial._read_market(delayed_quote, stop, budget_seconds=5, failure="unavailable"))
    assert read_attempts == 6
