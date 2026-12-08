"""Publish only selected, bounded scheduled evidence through the local observation API."""

from pathlib import Path
from threading import Event

import pytest
from market_http_fixture import create_test_app, market_client
from quant_data.model_evidence_store import ModelEvidenceStore
from quant_engine import research_model_schedule
from quant_engine.research_lab_model import ResearchModelLedger
from quant_engine.research_model_schedule import ModelReviewSchedule
from quant_engine.research_scheduled_review import ScheduledResearchPin
from quant_engine.research_testnet_feedback import TestnetFeedbackPolicy as _FeedbackPolicy
from quant_engine.service import EngineService
from quant_engine.testnet_position_contract import TestnetStrategyPerformance as _Performance
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.bybit_preflight import ProviderUnavailable
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from test_research_lab_api import _offline_connector
from test_research_model_schedule import _schedule_fixture
from test_research_testnet_feedback import _SESSION, _position, _window

_ROUTE = "/api/v1/research/scheduled-reviews"


def test_unconfigured_review_feed_is_authenticated_and_empty() -> None:
    with market_client(
        create_test_app(("BTCUSDT",), service=EngineService(("BTCUSDT",), connector=_offline_connector))
    ) as client:
        assert client.get(_ROUTE, headers={"Authorization": "Bearer invalid"}).status_code == 401
        assert client.post(_ROUTE, json={}).status_code == 405
        assert client.get(_ROUTE).json() == {"research_only": True, "deployment_eligible": False, "items": []}


@pytest.mark.parametrize("venue_storage", ["sqlite", "postgres"], indirect=True)
def test_scheduled_review_reads_pinned_public_and_signed_evidence_without_positions(
    venue_storage: tuple[Path | str, Engine], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database, engine = venue_storage
    base, _, template, market = _schedule_fixture(database, tmp_path)
    policy = base.model_copy(
        update={"testnet_feedback": _FeedbackPolicy(session_id=_SESSION, minimum_closed_positions=2)}
    )
    first_end = policy.first_end_ms
    now = first_end + 4 * HOUR_MS + 5_000
    monkeypatch.setattr(ModelReviewSchedule, "_clock", staticmethod(lambda: now))
    monkeypatch.setattr(research_model_schedule, "BybitPaperMarket", lambda _: market)
    store = ModelEvidenceStore(sessionmaker(engine))
    pin = ScheduledResearchPin(symbol="BTCUSDT", schedule_sha256=policy.digest())

    def observe(session: str, symbol: str, start: int, end: int, lookback: int | None = None) -> _Performance:
        assert session == _SESSION and symbol == pin.symbol
        positions = []
        for group in range(8):
            digest = f"sha256:{group:064x}"
            pnl = "-0.10" if group == 7 and end > first_end else "0.30"
            positions.extend(
                _position(start, offset, pnl, evaluation=digest) for offset in (10 + group * 3, 11 + group * 3)
            )
        return _window(start, end, positions, opened_since_ms=lookback)

    with market_client(
        create_test_app(
            ("BTCUSDT",),
            service=EngineService(("BTCUSDT",), connector=_offline_connector),
            model_ledger=ResearchModelLedger(database),
            review_schedules=(pin,),
        )
    ) as client:
        assert client.get(_ROUTE).json()["items"] == []
        worker = ModelReviewSchedule(policy, store, read_testnet_feedback=observe)

        def run() -> dict[str, object]:
            return worker.execute(template.read_bytes(), watch=False, stop=Event(), emit=lambda _: None)

        with pytest.raises(ProviderUnavailable, match="transport_failed"):
            run()
        assert run()["state"] == "completed"
        now += HOUR_MS
        assert run()["state"] == "completed"
        expected = store.latest_scheduled_review(pin.schedule_sha256)
        assert expected is not None
        response = client.get(_ROUTE)
        assert response.status_code == 200, response.text
        assert (
            _SESSION not in response.text and "decision-" not in response.text and '"predictions"' not in response.text
        )
        [review] = response.json()["items"]
        assert review["evidence_sha256"] == expected.evidence_sha256
        assert review["symbol"] == pin.symbol and review["schedule_sha256"] == pin.schedule_sha256
        assert review["ready_at_ms"] == review["recorded_at_ms"] == now
        assert review["valid_until_ms"] == now + HOUR_MS
        assert review["window_end_ms"] == first_end + HOUR_MS
        assert review["forecast"]["samples"] > 0
        feedback = review["testnet_feedback"]
        assert feedback["coverage"] == "complete" and feedback["total_cohorts"] == 8
        assert len(feedback["cohorts"]) == 6
        first = feedback["cohorts"][0]
        assert first["stability"] == "deteriorating" and first["change_bps"] == "-40"
        assert first["funding_usdt"] == "-0.2" and first["fees_usdt"] == "0.08"
        assert first["opening_regime"] == "trend_up" and first["closed_positions"] == 2

    mismatch = ScheduledResearchPin(symbol="ETHUSDT", schedule_sha256=pin.schedule_sha256)
    with market_client(
        create_test_app(
            ("ETHUSDT",),
            service=EngineService(("ETHUSDT",), connector=_offline_connector),
            model_ledger=ResearchModelLedger(database),
            review_schedules=(mismatch,),
        )
    ) as client:
        rejected = client.get(_ROUTE)
        assert rejected.status_code == 503 and expected.evidence_sha256 not in rejected.text
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM research_model_review_runs")) == 2
        assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 0
