"""Publish native feedback through the real observer and periodic model registry."""

import asyncio
import json
import secrets
import tempfile
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest
from quant_data.migrations import upgrade_sqlite
from quant_data.model_evidence_store import ModelEvidenceDocument, ModelEvidenceStore
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine import research_model_schedule
from quant_engine import research_testnet_feedback as feedback
from quant_engine import testnet_position_contract as performance
from quant_engine.bybit_status_api import TestnetStatus as _Status
from quant_engine.bybit_status_api import create_testnet_status_app
from quant_engine.local_capability import LocalCapabilityBroker
from quant_engine.local_http_server import LoopbackCapabilityServer
from quant_engine.paper_config import Capability
from quant_engine.research_history import artifact_digest
from quant_engine.research_model_schedule import ModelReviewSchedule, ModelScheduleSpec
from quant_engine.research_strategy_models import StrategyRef
from quant_engine.strategy_regime import Regime
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.bybit_preflight import ProviderUnavailable
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import sessionmaker
from test_paper_capability_process import free_port
from test_research_approval_process import _receipt, _review
from test_research_model_schedule import _schedule_fixture

_SESSION = "scheduled-native-testnet"
_SYMBOL = "BTCUSDT"
_EVALUATION = "sha256:" + "a" * 64
_OTHER_EVALUATION = "sha256:" + "b" * 64
_STRATEGY = StrategyRef(strategy_id="sma_cross", version="0.1.0")


def _position(
    start: int, offset: int, pnl: str, *, regime: Regime = Regime.TREND_UP, evaluation: str = _EVALUATION
) -> performance.TestnetClosedPosition:
    return performance.TestnetClosedPosition(
        strategy=_STRATEGY,
        evaluation_ref=evaluation,
        opening_request_id=f"decision-{start}-{offset}",
        side="long",
        opened_at_ms=start + offset,
        closed_at_ms=start + offset + 1,
        first_revision=2,
        confirmed_revision=4,
        gross_pnl_usdt=str(Decimal(pnl) + Decimal("0.14")),
        funding_usdt="-0.1",
        fees_usdt="0.04",
        net_pnl_usdt=pnl,
        sampled_drawdown_usdt="0.04",
        mark_samples=2,
        opening_regime=regime,
        entry_notional_usdt="100",
        entry_slippage_bps="0.05",
    )


def _window(
    start_ms: int,
    end_ms: int,
    positions: list[performance.TestnetClosedPosition],
    *,
    partial: bool = False,
    session_id: str = _SESSION,
    opened_since_ms: int | None = None,
) -> performance.TestnetStrategyPerformance:
    return performance.TestnetStrategyPerformance(
        session_id=session_id,
        symbol=_SYMBOL,
        start_ms=start_ms,
        end_ms=end_ms,
        opened_since_ms=opened_since_ms,
        covered_ms=end_ms - start_ms - int(partial),
        gap_count=int(partial),
        read_limit_reached=False,
        open_position_seen=False,
        unattributed_closures=0,
        ambiguous_movements=0,
        closed_positions_omitted=0,
        closed_positions=positions,
    )


def _retained(store: ModelEvidenceStore, policy: ModelScheduleSpec) -> dict[str, object]:
    receipt = store.latest_scheduled_review(policy.digest())
    assert receipt is not None
    return json.loads(str(store.evidence(receipt.evidence_sha256)["report_text"]))


def _unexpected_status() -> _Status:
    raise AssertionError("feedback has a dedicated observation route")


def test_scheduled_testnet_feedback_is_bounded_durable_and_scoped(
    venue_storage: tuple[Path | str, Engine],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database, engine = venue_storage
    base, spec_file, template, market = _schedule_fixture(database, tmp_path)
    read_policy = feedback.TestnetFeedbackPolicy(session_id=_SESSION, minimum_closed_positions=2)
    schedule = base.model_copy(update={"testnet_feedback": read_policy})
    assert base.digest() != schedule.digest()
    spec_file.write_text(schedule.model_dump_json())
    first_end = schedule.first_end_ms
    now = first_end + 4 * HOUR_MS + 5_000
    monkeypatch.setattr(ModelReviewSchedule, "_clock", staticmethod(lambda: now))
    monkeypatch.setattr(research_model_schedule, "BybitPaperMarket", lambda _: market)
    store = ModelEvidenceStore(sessionmaker(engine))
    token = secrets.token_urlsafe(32)
    attempts: list[tuple[int, int]] = []
    scope = "mismatched-session"
    stop = Event()

    def observed(
        symbol: str, start_ms: int, end_ms: int, opened_since_ms: int | None
    ) -> performance.TestnetStrategyPerformance:
        assert symbol == _SYMBOL
        attempts.append((start_ms, end_ms))
        pnl = "0.3" if end_ms == first_end else "-0.1"
        first = _position(start_ms, 10, pnl)
        if end_ms == first_end + HOUR_MS:
            assert opened_since_ms is not None and opened_since_ms < start_ms - 20
            first = first.model_copy(update={"opened_at_ms": start_ms - 20})
        return _window(
            start_ms,
            end_ms,
            [
                first,
                _position(start_ms, 20, pnl),
                _position(start_ms, 30, "1", evaluation=_OTHER_EVALUATION),
                _position(start_ms, 40, "1", regime=Regime.RANGE),
            ],
            partial=end_ms == first_end + 2 * HOUR_MS,
            session_id=scope,
            opened_since_ms=opened_since_ms,
        )

    with tempfile.TemporaryDirectory(prefix="bqtf-", dir="/tmp") as directory:
        port = free_port()
        authority = f"127.0.0.1:{port}"
        origin = "http://" + authority
        socket_path = Path(directory).resolve() / "private" / "observe.sock"
        principal = Capability(token.encode("ascii"), _SESSION, frozenset({"observe"}))
        broker = LocalCapabilityBroker(socket_path, principal, origin, environment="testnet")
        app = create_testnet_status_app(
            principal,
            authority,
            _unexpected_status,
            lambda _: None,
            read_strategy_performance=observed,
        )
        server = LoopbackCapabilityServer(app, port, (broker,), label="schedule_feedback_fixture")
        observer = feedback.TestnetFeedbackObserver(socket_path, origin)

        def run() -> dict[str, object]:
            # Recreate the worker on every run so continuity depends on committed evidence.
            worker = ModelReviewSchedule(schedule, store, read_testnet_feedback=observer.read)
            return worker.execute(template.read_bytes(), watch=False, stop=stop, emit=lambda _: None)

        async def exercise() -> None:
            nonlocal now, scope
            with pytest.raises(ProviderUnavailable, match="observation_unavailable"):
                await asyncio.to_thread(run)
            assert not market.attempts and not attempts
            await server.open()
            try:
                with pytest.raises(ValueError, match="window_scope_invalid"):
                    await asyncio.to_thread(run)
                assert store.latest_scheduled_review(schedule.digest()) is None and not market.attempts
                scope = _SESSION
                with pytest.raises(ProviderUnavailable, match="transport_failed"):
                    await asyncio.to_thread(run)
                assert store.latest_scheduled_review(schedule.digest()) is None
                first = await asyncio.to_thread(run)
                assert first["state"] == "completed" and attempts[:3] == [(first_end - HOUR_MS, first_end)] * 3
                current = _retained(store, schedule)["testnet_feedback"]
                assert isinstance(current, dict)
                assert current["coverage"]["state"] == "complete" and len(current["cohorts"]) == 3
                assert current["observations_sha256"] == artifact_digest(current["windows"])
                assert all(row["stability"] == "insufficient_evidence" for row in current["cohorts"])

                now += HOUR_MS
                result = await asyncio.to_thread(run)
                assert attempts[-1] == (first_end, first_end + HOUR_MS)
                summary = result["testnet_feedback"]
                assert isinstance(summary, dict) and summary["deteriorating_cohorts"] == 1
                retained = _retained(store, schedule)
                assert retained.pop("artifact_sha256") == artifact_digest(retained)
                assert token not in json.dumps(retained)
                assert retained["predictions"] and retained["metrics"]
                compared = retained["testnet_feedback"]
                assert isinstance(compared, dict)
                (decline,) = [row for row in compared["cohorts"] if row["stability"] == "deteriorating"]
                assert decline["strategy"] == _STRATEGY.model_dump()
                assert decline["opening_regime"] == "trend_up" and decline["evaluation_ref"] == _EVALUATION
                assert (
                    decline["profitability"] == "loss_making"
                    and decline["research_action"] == "review_strategy_parameters"
                )
                assert (decline["net_return_bps"], decline["prior_net_return_bps"], decline["change_bps"]) == (
                    "-10",
                    "30",
                    "-40",
                )
                assert decline["funding_usdt"] == "-0.2" and decline["fees_usdt"] == "0.08"
                assert decline["worst_sampled_position_drawdown_usdt"] == "0.04"
                assert decline["mean_position_entry_slippage_bps"] == "0.05"

                now += HOUR_MS
                partial = await asyncio.to_thread(run)
                partial_summary = partial["testnet_feedback"]
                assert isinstance(partial_summary, dict) and partial_summary["coverage"] == "partial"
                assert partial_summary["deteriorating_cohorts"] == 0
                incomplete = _retained(store, schedule)["testnet_feedback"]
                assert isinstance(incomplete, dict)
                assert {row["profitability"] for row in incomplete["cohorts"]} == {"insufficient_evidence"}
                assert incomplete["coverage"]["gap_count"] == 1
                assert ModelReviewSchedule(schedule, store).status()["testnet_feedback"] == partial_summary
            finally:
                await server.close()

        asyncio.run(exercise())
    assert not socket_path.exists()
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM research_model_review_runs")) == 3
        assert db.scalar(text("SELECT count(*) FROM research_model_versions")) == 1
        assert db.scalar(text("SELECT count(*) FROM testnet_strategy_approvals")) == 0
        assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 0
    if isinstance(database, Path):
        expected = _retained(store, schedule)
        engine.dispose()
        backup = upgrade_sqlite(database)
        target = restore_sqlite(backup.backup, tmp_path / "research-restored.sqlite", backup.backup_sha256)
        restored = create_engine(URL.create("sqlite", database=str(target)))
        try:
            assert _retained(ModelEvidenceStore(sessionmaker(restored)), schedule) == expected
            status = _receipt(
                _review("model-schedule", "--database", str(target), "--spec", str(spec_file), "--status")
            )
            summary = status["testnet_feedback"]
            assert isinstance(summary, dict) and summary["coverage"] == "partial"
        finally:
            restored.dispose()


def test_feedback_uses_adjacent_native_windows_and_preserves_missing_opening_facts() -> None:
    policy = feedback.TestnetFeedbackPolicy(session_id=_SESSION, minimum_closed_positions=2)
    start = 1_750_000_000_000
    end = start + 2 * performance.POSITION_QUERY_WINDOW_MS + HOUR_MS
    calls: list[tuple[int, int]] = []

    def read(
        session_id: str, symbol: str, left: int, right: int, opened_since_ms: int | None
    ) -> performance.TestnetStrategyPerformance:
        assert (session_id, symbol) == (_SESSION, _SYMBOL)
        calls.append((left, right))
        opening_unknown = _position(left, 10, "0.2").model_copy(
            update={"opening_regime": None, "entry_notional_usdt": None, "entry_slippage_bps": None}
        )
        assert opened_since_ms == left - performance.POSITION_OPENING_LOOKBACK_MS
        return _window(left, right, [opening_unknown, _position(left, 20, "0.1")], opened_since_ms=opened_since_ms)

    windows = feedback.collect_testnet_feedback(read, policy, _SYMBOL, start, end, Event())
    day = performance.POSITION_QUERY_WINDOW_MS
    assert calls == [(start, start + day), (start + day, start + 2 * day), (start + 2 * day, end)]
    original = ModelEvidenceDocument("frozen_review", "a" * 64, '{"artifact_sha256":"legacy"}', {})
    stored = feedback.attach_testnet_feedback(original, {}, windows, policy, _SYMBOL, end)
    report = json.loads(stored.report_text)["testnet_feedback"]
    (unknown,) = [item for item in report["cohorts"] if item["opening_regime"] == "unknown"]
    assert unknown["net_pnl_usdt"] == "0.6" and unknown["net_return_bps"] is None
    assert unknown["profitability"] == "insufficient_evidence" and unknown["mean_position_entry_slippage_bps"] is None
    stop = Event()
    stop.set()
    assert feedback.collect_testnet_feedback(read, policy, _SYMBOL, start, end, stop) == ()
    assert calls[-1] == (start + 2 * day, end)
