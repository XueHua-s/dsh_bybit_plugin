"""Observe and replace a scheduled research worker through its installed CLI contract."""

import asyncio
import json
import secrets
import signal
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

import pytest
from quant_data.model_evidence_store import ModelEvidenceStore
from quant_engine import research_model_review, research_model_schedule, research_model_schedule_status
from quant_engine.bybit_status_api import create_testnet_status_app
from quant_engine.local_capability import LocalCapabilityBroker
from quant_engine.local_http_server import LoopbackCapabilityServer
from quant_engine.paper_config import Capability
from quant_engine.research_cli import main
from quant_engine.research_history import HistoricalInput
from quant_engine.research_model_schedule import ModelReviewSchedule
from quant_engine.research_model_schedule_status import ScheduleWorkerStatus
from quant_engine.research_testnet_feedback import TestnetFeedbackPolicy as _FeedbackPolicy
from quant_engine.testnet_position_contract import TestnetStrategyPerformance as _Performance
from quant_execution.bybit_klines import HOUR_MS
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import sessionmaker
from test_bybit_owner_process import _database, _process_environment
from test_paper_capability_process import free_port
from test_research_approval_process import _receipt, _review
from test_research_model_schedule import _Market, _schedule_fixture
from test_research_testnet_feedback import _SESSION, _position, _unexpected_status, _window


@contextmanager
def _run_watch(fixture: Path, clock: Path, args: tuple[str, ...]) -> Iterator[subprocess.Popen[bytes]]:
    with subprocess.Popen(
        [sys.executable, __file__, str(fixture), str(clock), *args],
        env=_process_environment("--postgres-service" in args),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.kill()


def _until_worker(
    child: subprocess.Popen[bytes], observer: ScheduleWorkerStatus, matches: Callable[[dict[str, object]], bool]
) -> dict[str, object]:
    until = monotonic() + 16.0
    while monotonic() < until and child.poll() is None:
        status = observer.read()
        if status.get("pid") == child.pid and matches(status):
            return status
        sleep(0.05)
    pytest.fail(f"worker exited or missed expected phase: {child.poll()}, {observer.read()}")


@pytest.mark.parametrize("venue_storage", ["sqlite", "postgres"], indirect=True)
def test_research_watch_reports_retry_and_recovers_after_a_process_is_killed(
    venue_storage: tuple[Path | str, Engine], tmp_path: Path
) -> None:
    database, engine = venue_storage
    base, spec, template, market = _schedule_fixture(database, tmp_path)
    policy = base.model_copy(
        update={"testnet_feedback": _FeedbackPolicy(session_id=_SESSION, minimum_closed_positions=2)}
    )
    spec.write_text(policy.model_dump_json())
    first_end = policy.first_end_ms
    first_ready = first_end + 4 * HOUR_MS + 5_000
    fixture, clock = tmp_path / "later.json", tmp_path / "clock"
    fixture.write_text(market._source.model_dump_json())

    def set_clock(at_ms: int) -> None:
        staged = clock.with_suffix(".next")
        staged.write_text(str(at_ms))
        staged.replace(clock)

    set_clock(first_ready)
    directory = tmp_path / "status"
    directory.mkdir(mode=0o700)
    observer = ScheduleWorkerStatus(directory, policy.digest())
    store = ModelEvidenceStore(sessionmaker(engine))
    with patch.object(ModelReviewSchedule, "_clock", staticmethod(lambda: first_ready + 2 * HOUR_MS)):
        assert ModelReviewSchedule(policy, store).status()["due_windows"] == 3
    status_args = (
        "model-schedule",
        "--database" if isinstance(database, Path) else "--postgres-service",
        str(database),
        "--spec",
        str(spec),
        "--status-directory",
        str(directory),
    )
    assert observer.read() == {"state": "unavailable"}
    with TemporaryDirectory(prefix="bq-watch-", dir="/tmp") as root:
        socket = Path(root).resolve() / "private" / "observe.sock"
        port = free_port()
        authority = f"127.0.0.1:{port}"
        origin = "http://" + authority
        token = secrets.token_urlsafe(32)
        principal = Capability(token.encode("ascii"), _SESSION, frozenset({"observe"}))
        broker = LocalCapabilityBroker(socket, principal, origin, environment="testnet")

        def observed(symbol: str, left: int, right: int, lookback: int | None) -> _Performance:
            assert symbol == "BTCUSDT"
            pnl = "0.30" if right == first_end else "-0.10"
            return _window(left, right, [_position(left, i, pnl) for i in (10, 20)], opened_since_ms=lookback)

        app = create_testnet_status_app(
            principal, authority, _unexpected_status, lambda _: None, read_strategy_performance=observed
        )
        server = LoopbackCapabilityServer(app, port, (broker,), label="research_watch_testnet_fixture")
        watch = (
            *status_args,
            "--template",
            str(template),
            "--watch",
            "--testnet-observation-socket",
            str(socket),
            "--testnet-observation-origin",
            origin,
        )

        async def exercise() -> None:
            with _run_watch(fixture, clock, watch) as first:
                retry = await asyncio.to_thread(_until_worker, first, observer, lambda row: row["state"] == "retrying")
                assert retry["next_end_ms"] == first_end and int(str(retry["rss_bytes"])) > 0
                assert float(str(retry["cpu_seconds"])) >= 0 and store.latest_scheduled_review(policy.digest()) is None
                with _run_watch(fixture, clock, watch) as duplicate:
                    output, errors = await asyncio.to_thread(duplicate.communicate, timeout=8)
                    assert duplicate.returncode == 1 and not output and errors == b"Strategy research command refused\n"
                assert observer.read()["pid"] == first.pid
                await server.open()
                try:
                    await asyncio.to_thread(_until_worker, first, observer, lambda row: row["phase"] == "waiting")
                    saved = store.latest_scheduled_review(policy.digest())
                    assert saved is not None and saved.end_ms == first_end
                    first.kill()
                    output, errors = await asyncio.to_thread(first.communicate, timeout=7)
                    assert first.returncode == -signal.SIGKILL and not errors and token.encode("ascii") not in output
                    assert observer.read()["state"] == "stale"
                    set_clock(first_ready + HOUR_MS)
                    with _run_watch(fixture, clock, watch) as second:
                        await asyncio.to_thread(_until_worker, second, observer, lambda row: row["phase"] == "waiting")
                        assert observer.read()["next_end_ms"] == first_end + 2 * HOUR_MS
                        second.send_signal(signal.SIGTERM)
                        output, errors = await asyncio.to_thread(second.communicate, timeout=8)
                        assert second.returncode == 0 and not errors and token.encode("ascii") not in output
                        assert observer.read()["state"] == "stopped"
                finally:
                    await server.close()

        asyncio.run(exercise())
    status = _receipt(_review(*status_args, "--status"))
    assert isinstance(status["worker"], dict) and status["worker"]["state"] == "stopped"
    feedback = status["testnet_feedback"]
    assert isinstance(feedback, dict) and feedback["deteriorating_cohorts"] == 1
    assert int(str(status["due_windows"])) >= 0
    with engine.connect() as connection:
        assert connection.scalars(text("SELECT end_ms FROM research_model_review_runs ORDER BY end_ms")).all() == [
            first_end,
            first_end + HOUR_MS,
        ]
        assert connection.scalar(text("SELECT count(*) FROM execution_commands")) == 0


def test_worker_observation_expires_and_cannot_change_schedule_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "status"
    directory.mkdir(mode=0o700)
    status = ScheduleWorkerStatus(directory, "a" * 64)
    now = research_model_schedule_status._now_ms()
    monkeypatch.setattr(research_model_schedule_status, "_now_ms", lambda: now)
    status.record("waiting", now, now + 20)
    (path,) = directory.glob("*.json")
    assert path.stat().st_mode & 0o777 == 0o600 and status.read()["state"] == "running"
    now += research_model_schedule_status._STALE_AFTER_MS + 1
    assert status.read()["state"] == "stale"
    snapshot = json.loads(path.read_text())
    path.write_text(json.dumps(snapshot | {"schedule_sha256": "b" * 64}))
    assert status.read() == {"state": "unavailable"}


def test_status_write_failure_can_recover_without_leaking_exception_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = tmp_path / "status"
    directory.mkdir(mode=0o700)
    status = ScheduleWorkerStatus(directory, "a" * 64)
    at = research_model_schedule_status._now_ms()

    def unavailable(*_paths: object) -> None:
        raise OSError("private directory contents")

    with monkeypatch.context() as probe:
        probe.setattr(research_model_schedule_status.os, "replace", unavailable)
        status.record("waiting", at, at + 20)
        status.record("waiting", at, at + 20)
    assert status.read() == {"state": "unavailable"}
    assert capsys.readouterr().err == "Research worker observation could not be written\n"
    assert list(directory.iterdir()) == []
    status.record("waiting", at, at + 20)
    assert status.read()["state"] == "running"


def test_an_incompatible_model_is_visible_before_market_collection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = _database(tmp_path)
    policy, _, template, market = _schedule_fixture(database, tmp_path)
    engine = create_engine(URL.create("sqlite", database=str(database)))
    try:
        store = ModelEvidenceStore(sessionmaker(engine))
        monkeypatch.setattr(research_model_review, "implementation_digest", lambda: "a" * 64)
        monkeypatch.setattr(research_model_schedule, "BybitPaperMarket", lambda _: market)
        worker = ModelReviewSchedule(policy, store)
        assert worker.status()["runtime_compatible"] is False
        with pytest.raises(ValueError, match="scheduled_review_runtime_mismatch"):
            worker.execute(template.read_bytes(), watch=False, stop=Event(), emit=lambda _: None)
        assert not market.attempts and store.latest_scheduled_review(policy.digest()) is None
    finally:
        engine.dispose()


if __name__ == "__main__":
    fixture = HistoricalInput.model_validate_json(Path(sys.argv.pop(1)).read_bytes())
    clock_path = Path(sys.argv.pop(1))
    market = _Market(fixture)
    with (
        patch.object(research_model_schedule, "BybitPaperMarket", lambda _: market),
        patch.object(research_model_schedule, "WATCH_POLL_SECONDS", 0.1),
        patch.object(research_model_schedule, "_RETRY_SECONDS", 0.2),
        patch.object(ModelReviewSchedule, "_clock", staticmethod(lambda: int(clock_path.read_text()))),
    ):
        main()
