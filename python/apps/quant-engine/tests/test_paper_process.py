"""Independent HTTP process, private capability pipe, SIGTERM and crash protection."""

import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import httpx
import psutil
import pytest
from alembic import command
from quant_data.migrations import migration_config
from quant_data.runtime_order_metrics import read_postgres_order_totals
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from test_admission import config_at, proposal


def _state(process: psutil.Process) -> str:
    # Process.is_running compares the captured PID/create-time identity, not just PID existence.
    if not process.is_running():
        return "exited_or_reused"
    try:
        return process.status()
    except psutil.NoSuchProcess:
        return "exited_or_reused"


def _describe(processes: tuple[psutil.Process, ...]) -> list[tuple[int, float, str]]:
    return [(process.pid, process.create_time(), _state(process)) for process in processes]


def _wait_inactive(processes: tuple[psutil.Process, ...], role: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while True:
        active = tuple(
            process for process in processes if _state(process) not in {"exited_or_reused", psutil.STATUS_ZOMBIE}
        )
        if not active:
            return
        assert time.monotonic() < deadline, f"{role}_shutdown_deadline: {_describe(active)}"
        time.sleep(0.01)


@dataclass(frozen=True)
class PaperChildren:
    """Observe native reaping separately from the stdlib tracker's asynchronous exit."""

    native: tuple[psutil.Process, ...]
    trackers: tuple[psutil.Process, ...]

    @classmethod
    def capture(cls, owner_pid: int) -> "PaperChildren":
        native, trackers = [], []
        for child in psutil.Process(owner_pid).children(recursive=True):
            arguments = child.cmdline()
            # server() starts an unflagged interpreter; data argv must never relax native reaping.
            is_tracker = (
                len(arguments) == 3
                and arguments[:2] == [sys.executable, "-c"]
                and re.fullmatch(r"from multiprocessing\.resource_tracker import main;main\([0-9]+\)", arguments[2])
                is not None
            )
            (trackers if is_tracker else native).append(child)
        assert native, "native_child_not_observed"
        assert trackers, "resource_tracker_not_observed"
        return cls(tuple(native), tuple(trackers))

    def assert_native_reaped(self) -> None:
        """Service stop joins its worker; an unreaped native zombie must fail."""
        remaining = tuple(process for process in self.native if process.is_running())
        assert not remaining, f"native_not_reaped: {_describe(remaining)}"

    def assert_shutdown(self, *, graceful: bool) -> None:
        if graceful:
            self.assert_native_reaped()
        else:
            # A killed owner cannot reap its orphan; the watchdog must still end execution.
            _wait_inactive(self.native, "native", 8)
        # CPython deliberately does not wait for this process; EOF cleanup may outlive the owner.
        _wait_inactive(self.trackers, "resource_tracker", 3)


@contextmanager
def server(
    database: Path | str, session: str, *, authenticated: bool = True
) -> Iterator[tuple[subprocess.Popen[bytes], str, dict[str, str]]]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    read_fd, write_fd = os.pipe()
    capability = b"synthetic-process-capability-0001"
    os.write(write_fd, capability)
    os.close(write_fd)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "quant_engine.paper_bootstrap",
            "--database" if isinstance(database, Path) else "--postgres-service",
            str(database),
            "--session",
            session,
            "--capability-fd",
            str(read_fd),
            "--port",
            str(port),
        ],
        pass_fds=(read_fd,),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.close(read_fd)
    headers = {"Authorization": "Bearer " + capability.decode()} if authenticated else {}
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 12
        while True:
            try:
                response = httpx.get(url + "/api/v1/trading/status", headers=headers, timeout=0.5, trust_env=False)
                assert response.status_code in {200, 401}
                break
            except httpx.TransportError:
                if process.poll() is not None or time.monotonic() > deadline:
                    raise AssertionError("paper_process_not_ready") from None
                time.sleep(0.05)
        yield process, url, headers
    finally:
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
                raise AssertionError("paper_process_shutdown_deadline") from None


@pytest.mark.parametrize("pause_tracker", [False, True])
def test_process_private_auth_http_independent_lifetime_and_sigterm(tmp_path: Path, pause_tracker: bool) -> None:
    config = config_at(tmp_path)
    with server(config.database, config.session_id) as (process, url, headers):
        unauth = httpx.get(url + "/api/v1/trading/status", timeout=2, trust_env=False)
        assert unauth.status_code == 401
        session = {"environment": "internal_paper", "session_id": config.session_id}
        started = httpx.post(url + "/api/v1/trading/start", headers=headers, json=session, timeout=8, trust_env=False)
        assert started.status_code == 200
        assert started.json()["ready"]
        assert started.json()["order_observation_latency_ms"] is None
        children = PaperChildren.capture(process.pid)
        # Each httpx call closes its own client; native worker remains owned by service.
        submitted = httpx.post(
            url + "/api/v1/trading/commands", headers=headers, json=proposal().model_dump(), timeout=5, trust_env=False
        )
        assert submitted.status_code == 202
        receipt = submitted.json()
        deadline = time.monotonic() + 8
        while True:
            response = httpx.get(
                url + "/api/v1/trading/commands/by-request/req-1", headers=headers, timeout=3, trust_env=False
            )
            assert response.status_code == 200
            if response.json()["state"] == "filled":
                break
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert response.json()["command_id"] == receipt["command_id"]
        book = httpx.get(url + "/api/v1/trading/book", headers=headers, timeout=2, trust_env=False)
        assert book.status_code == 200
        assert book.json()["positions"][0]["quantity"] == "0.001"
        assert book.json()["orders"] == []
        status = httpx.get(url + "/api/v1/trading/status", headers=headers, timeout=2, trust_env=False)
        assert status.json()["native_process_alive"]
        assert status.json()["order_observation_latency_ms"] >= 0
        try:
            if pause_tracker:
                for tracker in children.trackers:
                    tracker.send_signal(signal.SIGSTOP)
                deadline = time.monotonic() + 2
                while any(_state(tracker) != psutil.STATUS_STOPPED for tracker in children.trackers):
                    assert time.monotonic() < deadline, "resource_tracker_not_paused"
                    time.sleep(0.01)
            process.send_signal(signal.SIGTERM)
            process.wait(timeout=12)
            assert process.returncode in {0, -signal.SIGTERM}
            children.assert_native_reaped()
            if pause_tracker:
                assert all(_state(tracker) == psutil.STATUS_STOPPED for tracker in children.trackers)
        finally:
            if pause_tracker:
                for tracker in children.trackers:
                    try:
                        tracker.send_signal(signal.SIGCONT)
                    except psutil.NoSuchProcess:
                        pass
        children.assert_shutdown(graceful=True)
    with server(config.database, config.session_id) as (_process, url, headers):
        response = httpx.get(url + "/api/v1/trading/status", headers=headers, timeout=2, trust_env=False)
        assert response.json()["state"] == "protected"
        refused = httpx.post(url + "/api/v1/trading/start", headers=headers, json=session, timeout=2, trust_env=False)
        assert refused.status_code == 503


def test_postgres_ownership_loss_fences_running_process_and_preserves_receipt(
    postgres_engine: Engine, postgres_service: str
) -> None:
    with postgres_engine.connect() as db:
        config = migration_config()
        config.attributes["connection"] = db
        command.upgrade(config, "head")
    session_id = "session-fixture"
    session = {"environment": "internal_paper", "session_id": session_id}
    endpoint = "/api/v1/trading"
    with server(postgres_service, session_id) as (owner, url, headers):
        with (
            pytest.raises(AssertionError, match="paper_process_not_ready"),
            server(f"{postgres_service}-alias", session_id),
        ):
            pytest.fail("a second owner acquired the same database")
        with httpx.Client(base_url=url, headers=headers, timeout=6, trust_env=False) as api:
            assert api.post(endpoint + "/start", json=session).json()["ready"]
            children = PaperChildren.capture(owner.pid)
            submitted = api.post(endpoint + "/commands", json=proposal().model_dump())
            assert submitted.status_code == 202
            deadline = time.monotonic() + 6
            while True:
                receipt = api.get(endpoint + "/commands/by-request/req-1").json()
                if receipt.get("state") == "filled":
                    break
                assert time.monotonic() < deadline
                time.sleep(0.05)
            assert receipt["command_id"] == submitted.json()["command_id"]
            totals = read_postgres_order_totals(postgres_engine, "internal_paper", session_id)
            assert totals is not None and totals.not_rejected == 1 and totals.rejected == 0
            with postgres_engine.begin() as db:
                lease = db.scalar(
                    text("""
                    SELECT lock.pid FROM pg_catalog.pg_locks AS lock
                    JOIN pg_catalog.pg_stat_activity AS activity ON activity.pid = lock.pid
                    WHERE activity.application_name = current_schema() AND lock.granted
                      AND lock.locktype = 'advisory' AND lock.classid = 1113149780::oid
                      AND lock.objid = 1::oid AND lock.objsubid = 2
                """)
                )
                assert isinstance(lease, int)
                assert db.scalar(text("SELECT pg_catalog.pg_terminate_backend(:backend)"), {"backend": lease}) is True
            deadline = time.monotonic() + 6
            while True:
                status = api.get(endpoint + "/status").json()
                if status.get("state") == "protected":
                    assert status["ready"] is False
                    break
                assert time.monotonic() < deadline
                time.sleep(0.05)
            blocked = api.post(endpoint + "/commands", json=proposal("after-failover").model_dump())
            assert blocked.status_code == 503 and blocked.json() == {"detail": "paper_unavailable"}

        with (
            server(f"{postgres_service}-alias", session_id) as (_, new_url, new_headers),
            httpx.Client(base_url=new_url, headers=new_headers, timeout=5, trust_env=False) as successor,
        ):
            assert successor.get(endpoint + "/status").json()["state"] == "protected"
            assert successor.post(endpoint + "/start", json=session).status_code == 503
            assert successor.get(endpoint + "/commands/by-request/req-1").json() == receipt
        with postgres_engine.connect() as db:
            assert db.scalar(text("SELECT COUNT(*) FROM execution_commands")) == 1
    children.assert_shutdown(graceful=True)


def test_emergency_stop_is_durable_and_reaps_worker(tmp_path: Path) -> None:
    config = config_at(tmp_path)
    endpoint = "/api/v1/trading/"
    session = {"environment": "internal_paper", "session_id": config.session_id}
    with (
        server(config.database, config.session_id) as (process, origin, headers),
        httpx.Client(base_url=origin + endpoint, headers=headers, timeout=10, trust_env=False) as client,
    ):
        assert client.post("start", json=session).json()["state"] == "running"
        children = PaperChildren.capture(process.pid)
        assert client.post("commands", json=proposal().model_dump()).status_code == 202
        deadline = time.monotonic() + 8
        while client.get("commands/by-request/req-1").json()["state"] != "filled":
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert client.post("emergency-stop", json={**session, "session_id": "other"}).status_code == 403
        stopped = client.post("emergency-stop", json=session)
        assert stopped.status_code == 200
        assert stopped.json()["state"] == "stopped" and not stopped.json()["native_process_alive"]
        children.assert_native_reaped()
        result = client.get("book").json()
        assert result["protected"] and result["source"] == "paper_durable"
        assert result["equity_usdt"] is None and result["valuation_time_ms"] is None
        assert result["positions"][0]["quantity"] == "0.001"
        assert client.post("start", json=session).status_code == 503
    with (
        server(config.database, config.session_id) as (_process, origin, headers),
        httpx.Client(base_url=origin + endpoint, headers=headers, timeout=5, trust_env=False) as client,
    ):
        result = client.get("book").json()
        assert result["protected"] and result["positions"][0]["quantity"] == "0.001"
        assert client.post("start", json=session).status_code == 503


def test_crash_preserves_session_and_never_auto_restarts(tmp_path: Path) -> None:
    config = config_at(tmp_path)
    with server(config.database, config.session_id) as (process, url, headers):
        # No native child started here; crash is a durable ownership/session boundary.
        before = httpx.get(url + "/api/v1/trading/status", headers=headers, timeout=2, trust_env=False)
        assert before.json()["state"] == "idle"
        process.kill()
        process.wait(timeout=3)
    with server(config.database, config.session_id) as (_process, url, headers):
        after = httpx.get(url + "/api/v1/trading/status", headers=headers, timeout=2, trust_env=False)
        assert after.json()["state"] == "protected"
        assert not after.json()["native_process_alive"]


def test_crash_after_dispatch_preserves_order_and_reaps_orphan(tmp_path: Path) -> None:
    config = config_at(tmp_path)
    with server(config.database, config.session_id) as (process, url, headers):
        session = {"environment": "internal_paper", "session_id": config.session_id}
        started = httpx.post(url + "/api/v1/trading/start", headers=headers, json=session, timeout=8, trust_env=False)
        assert started.status_code == 200
        # Crossing LIMIT dispatch leaves filled/nonflat or uncertain state across crash;
        # neither state authorizes replay into an empty Sandbox.
        resting = proposal("crash-order").model_dump()
        submitted = httpx.post(
            url + "/api/v1/trading/commands", headers=headers, json=resting, timeout=5, trust_env=False
        )
        assert submitted.status_code == 202
        command_id = submitted.json()["command_id"]
        children = PaperChildren.capture(process.pid)
        process.kill()
        process.wait(timeout=3)
        children.assert_shutdown(graceful=False)
    with server(config.database, config.session_id) as (_process, url, headers):
        status = httpx.get(url + "/api/v1/trading/status", headers=headers, timeout=2, trust_env=False)
        assert status.json()["state"] == "protected"
        record = httpx.get(url + "/api/v1/trading/commands/" + command_id, headers=headers, timeout=2, trust_env=False)
        assert record.status_code == 200
        assert record.json()["command_id"] == command_id
        assert not status.json()["native_process_alive"]


def _paper_decision(snapshot: dict, session_id: str, request_id: str, *, close: bool = False) -> dict:
    candidate = snapshot["candidates"][0]
    evidence = candidate["selector_evidence"][0]
    body = {
        "schema_version": "1",
        "environment": "internal_paper",
        "request_id": request_id,
        "session_id": session_id,
        "fixture_id": snapshot["fixture_id"],
        "bundle_digest": snapshot["bundle_digest"],
        "cycle_id": f"cycle-{request_id}",
        "universe_digest": snapshot["bundle_digest"],
        "expires_at_ns": snapshot["expires_at_ns"],
        "decision": {
            "decision_id": f"decision-{request_id}",
            "symbol": candidate["symbol"],
            "strategy_id": evidence["strategy_id"],
            "strategy_version": evidence["version"],
            "action": "flat" if close else "long",
            "target_exposure": 0.0 if close else 0.01,
            "evidence_digest": evidence["evidence_digest"],
        },
    }
    body["payload_digest"] = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()
    return body


def _filled_cycle(client: httpx.Client, body: dict) -> dict:
    posted = client.post("ai-cycles", json=body)
    assert posted.status_code == 202, posted.text
    request_id = body["request_id"]
    receipt = posted.json()
    assert receipt["request_id"] == request_id and receipt["payload_digest"] == body["payload_digest"]
    deadline = time.monotonic() + 8
    while receipt["status"] not in {"filled", "risk_rejected", "rejected", "protected", "unknown"}:
        assert time.monotonic() < deadline, "ai_cycle_terminal_deadline"
        time.sleep(0.05)
        recovered = client.get(f"ai-cycles/by-request/{request_id}")
        assert recovered.status_code == 200, recovered.text
        receipt = recovered.json()
    assert receipt["status"] == "filled", receipt
    assert isinstance(receipt["command_id"], str) and isinstance(receipt["native_client_order_id"], str)
    return receipt


def test_bootstrap_refreshes_fixture_and_preserves_durable_ai_cycles(tmp_path: Path) -> None:
    config = config_at(tmp_path)
    fixture_path = "fixtures/builtin-synthetic"
    with (
        server(config.database, config.session_id) as (process, url, headers),
        httpx.Client(base_url=url + "/api/v1/trading/", headers=headers, timeout=8, trust_env=False) as client,
    ):
        snapshot = client.get(fixture_path)
        assert snapshot.status_code == 200, snapshot.text
        old = snapshot.json()
        assert [item["symbol"] for item in old["candidates"]] == ["BTCUSDT"]
        session = {"environment": "internal_paper", "session_id": config.session_id}
        started = client.post("start", json=session, timeout=12)
        assert started.status_code == 200 and started.json()["ready"] is True, started.text
        native_workers = PaperChildren.capture(process.pid).native
        original = _paper_decision(old, config.session_id, "first-window")
        receipt = _filled_cycle(client, original)
        assert client.get("ai-cycles/by-request/first-window").json() == receipt

        deadline = time.monotonic() + max(0, (old["expires_at_ns"] - time.time_ns()) / 1_000_000_000) + 12
        while True:
            snapshot = client.get(fixture_path)
            if snapshot.status_code == 200 and snapshot.json()["bundle_digest"] != old["bundle_digest"]:
                refreshed = snapshot.json()
                break
            assert snapshot.status_code in {200, 404}, snapshot.text
            assert time.monotonic() < deadline, "synthetic_publication_deadline"
            time.sleep(0.25)
        assert refreshed["observed_at_ns"] >= old["expires_at_ns"]
        assert refreshed["candidates"][0]["ask"] != old["candidates"][0]["ask"]
        assert refreshed["candidates"][0]["bars"][-1]["close"] == refreshed["candidates"][0]["ask"]
        assert PaperChildren.capture(process.pid).native == native_workers
        assert client.get("status").json()["ready"] is True
        assert client.get("ai-cycles/by-request/first-window").json() == receipt
        assert client.post("ai-cycles", json=original).json() == receipt
        assert (
            client.post("ai-cycles", json=_paper_decision(old, config.session_id, "retired-window")).status_code == 422
        )
        assert (
            client.post("ai-cycles", json=_paper_decision(refreshed, config.session_id, "first-window")).status_code
            == 409
        )

        closed = _filled_cycle(client, _paper_decision(refreshed, config.session_id, "second-window", close=True))
        assert closed["command_id"] != receipt["command_id"]
        assert not client.get("book").json()["positions"]
        engine = create_engine(f"sqlite:///{config.database}")
        try:
            with engine.connect() as db:
                assert (
                    db.execute(text("SELECT count(*) FROM execution_commands WHERE state='filled'")).scalar_one() == 2
                )
        finally:
            engine.dispose()
        unauthenticated = httpx.get(url + "/api/v1/trading/" + fixture_path, timeout=3, trust_env=False)
        assert unauthenticated.status_code == 401
