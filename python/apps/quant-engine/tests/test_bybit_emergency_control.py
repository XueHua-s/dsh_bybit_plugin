"""Exercise credential-free emergency control against a separate native worker."""

import json
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

import httpx
import pytest
from quant_engine.bybit_owner_bootstrap import main
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from test_bybit_operator_cancel import __file__ as cancel_fixture
from test_bybit_operator_cancel import _account, _admit_resting
from test_bybit_operator_exit import __file__ as exit_fixture
from test_bybit_operator_exit import _approval as exit_approval
from test_bybit_operator_order import _approval, _create_runtime, _create_stream, _OrderTransport, _result
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _database, _process, _process_environment, _until
from test_paper_capability_process import fetch_capability, free_port

_SESSION = "owner-fixture-session"
_ACCOUNT = "fixture-account"


class _DelayedPreflight(_OrderTransport):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        if url.endswith("/instruments-info"):
            path = Path(sys.argv[sys.argv.index("--database") + 1])
            path.with_suffix(".preflight-started").touch()
            deadline = time.monotonic() + 2 * _COLD_START_TIMEOUT_SECONDS
            while not path.with_suffix(".preflight-release").exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError("fixture preflight timed out")
                time.sleep(0.01)
        return super().get(url, query, headers, timeout_seconds)


def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _DelayedPreflight())


def _control(database: Path | str, action: str, *extra: str) -> subprocess.CompletedProcess[bytes]:
    executable = Path(sys.executable).with_name("quant-engine-testnet-control")
    return subprocess.run(
        [
            str(executable),
            action,
            "--database" if isinstance(database, Path) else "--postgres-service",
            str(database),
            "--session",
            _SESSION,
            "--account-ref",
            _ACCOUNT,
            *extra,
        ],
        env=_process_environment(isinstance(database, str)),
        capture_output=True,
        check=False,
        timeout=_COLD_START_TIMEOUT_SECONDS,
    )


def _state(result: subprocess.CompletedProcess[bytes], mode: str) -> int:
    assert result.returncode == 0 and not result.stderr
    receipt = json.loads(result.stdout)
    assert receipt["environment"] == "testnet"
    assert receipt["state"]["mode"] == mode
    return int(receipt["state"]["revision"])


def _terminate(worker: subprocess.Popen[bytes]) -> None:
    worker.send_signal(signal.SIGTERM)
    _, errors = worker.communicate(timeout=8)
    assert worker.returncode == 0 and not errors


def _stop_over_owner_http(port: int, status: Path, control: Path) -> int:
    origin = f"http://127.0.0.1:{port}"
    observer = fetch_capability(status, _SESSION, origin, environment="testnet")
    book = httpx.get(
        origin + "/api/v1/testnet/book",
        headers={"Authorization": "Bearer " + observer},
        timeout=3,
        trust_env=False,
    )
    assert book.status_code == 200
    orders = book.json()["orders"]
    assert len(orders) == 1
    assert orders[0]["symbol"] == "BTCUSDT" and orders[0]["state"] == "open"
    assert orders[0]["quantity"] == "0.001" and orders[0]["filled_quantity"] == "0"
    token = fetch_capability(control, _SESSION, origin, environment="testnet")
    response = httpx.post(
        origin + "/api/v1/testnet/entry-control",
        headers={"Authorization": "Bearer " + token},
        json={"environment": "testnet", "session_id": _SESSION, "request_id": "http-owner-stop", "action": "stop"},
        timeout=3,
        trust_env=False,
    )
    assert response.status_code == 200 and response.json()["entry_mode"] == "stop"
    revision: int = response.json()["entry_revision"]
    assert response.json()["applied_revision"] == revision
    return revision


def test_freeze_and_resume_invalidate_an_order_already_in_signed_preflight(tmp_path: Path) -> None:
    database = _database(tmp_path)
    approval = _approval() | {"expires_at_ms": time.time_ns() // 1_000_000 + 90_000}
    with _process(database, "--native-symbol", "BTCUSDT", order=approval, script=__file__) as worker:
        deadline = time.monotonic() + _COLD_START_TIMEOUT_SECONDS
        while not database.with_suffix(".preflight-started").exists():
            assert worker.poll() is None and time.monotonic() < deadline
            time.sleep(0.01)
        frozen = _state(_control(database, "freeze", "--request-id", "operator-freeze"), "freeze")
        assert frozen == _state(_control(database, "freeze", "--request-id", "operator-freeze"), "freeze")
        assert (
            _control(
                database, "resume", "--request-id", "wrong-resume", "--expected-revision", str(frozen + 1)
            ).returncode
            == 1
        )
        resumed = _state(
            _control(database, "resume", "--request-id", "operator-resume", "--expected-revision", str(frozen)),
            "open",
        )
        assert resumed > frozen
        database.with_suffix(".preflight-release").touch()
        row = _until(worker, lambda row: _result(row, "outcome", "refused"))[-1]
        assert _result(row, "reasons", ["operator_entry_frozen_or_changed"])
        assert row["protected"] and row["native_acceptance_latency_ms"] is None
        _terminate(worker)
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT COUNT(*) FROM execution_commands").fetchone() == (0,)
    with _process(
        database,
        "--native-symbol",
        "BTCUSDT",
        order=_approval() | {"entry_revision": resumed},
        script=__file__,
    ) as replacement:
        row = _until(replacement, lambda row: _result(row, "command_state", "filled"))[-1]
        assert _result(row, "outcome", "handed_off")
        _terminate(replacement)


@pytest.mark.parametrize("running", [True, False])
def test_stop_drains_the_original_order_and_stays_frozen_across_restart(tmp_path: Path, running: bool) -> None:
    path = _database(tmp_path)
    engine = create_engine(f"sqlite:///{path}")
    try:
        sessions = sessionmaker(engine)
        original = _admit_resting(sessions, _account(sessions))
    finally:
        engine.dispose()
    revision = None
    if not running:
        revision = _state(_control(path, "stop", "--request-id", "operator-stop"), "stop")
        assert (
            _control(path, "resume", "--request-id", "premature", "--expected-revision", str(revision)).returncode == 1
        )
    with tempfile.TemporaryDirectory(prefix="bqctrl-", dir=Path("/tmp").resolve()) as directory:
        status = Path(directory) / "private" / "status.sock"
        control = status.with_name("entry.sock")
        port = free_port()
        sockets = (
            (
                "--status-port",
                str(port),
                "--status-capability-socket",
                str(status),
                "--entry-control-socket",
                str(control),
            )
            if running
            else ()
        )
        with _process(path, "--native-symbol", "BTCUSDT", *sockets, script=str(cancel_fixture)) as worker:
            if running:
                _until(
                    worker,
                    lambda row: (
                        row.get("reconciliation_complete") is True
                        and row.get("native_node_state") == "connected"
                        and control.exists()
                    ),
                )
                revision = _stop_over_owner_http(port, status, control)
            row = _until(worker, _drained)[-1]
            assert row["protected"]
            _terminate(worker)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT id, state, cumulative_filled FROM execution_commands").fetchall() == [
            (original.id, "cancelled", "0")
        ]
        assert db.execute("SELECT COUNT(*) FROM emergency_events WHERE state = 'cancel_open'").fetchone() == (1,)
    with _process(path) as replacement:
        row = _until(replacement, _drained, timeout=_COLD_START_TIMEOUT_SECONDS)[-1]
        assert row["protected"]
        _terminate(replacement)
    recorded_revision = _state(_control(path, "status"), "stop")
    assert recorded_revision == revision
    assert (
        _state(
            _control(path, "resume", "--request-id", "operator-resume", "--expected-revision", str(revision)), "open"
        )
        > recorded_revision
    )


def _drained(row: Mapping[str, object]) -> bool:
    control = row.get("entry_control")
    return isinstance(control, dict) and control.get("mode") == "stop" and control.get("managed_pending") == 0


def test_entry_freeze_preserves_explicit_reduce_only_authority(tmp_path: Path) -> None:
    path = _database(tmp_path)
    engine = create_engine(f"sqlite:///{path}")
    try:
        _account(sessionmaker(engine)).open()
    finally:
        engine.dispose()
    frozen_revision = _state(_control(path, "freeze", "--request-id", "operator-freeze"), "freeze")

    def filled(row: dict[str, object]) -> bool:
        exit_result = row.get("operator_exit")
        return isinstance(exit_result, dict) and exit_result.get("command_state") == "filled"

    with _process(
        path,
        "--native-symbol",
        "BTCUSDT",
        order=exit_approval("reduce_only"),
        action_flag="--approved-exit-fd",
        script=str(exit_fixture),
    ) as worker:
        row = _until(worker, filled)[-1]
        control = row["entry_control"]
        assert isinstance(control, dict) and control["revision"] == frozen_revision and control["frozen"] is True
        assert row["protected"]
        _terminate(worker)


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_create_runtime)
