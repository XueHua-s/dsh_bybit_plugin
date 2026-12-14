"""Run the Mainnet account owner in separate processes against in-memory venue fixtures."""

import asyncio
import hashlib
import hmac
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, closing, contextmanager
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from quant_data.mainnet_authorization import MainnetAuthorization
from quant_data.mainnet_authorization_contracts import MainnetActivationLimits
from quant_data.migrations import upgrade_sqlite
from quant_data.reconciliation_contracts import ReconciliationRecord
from quant_engine.bybit_mainnet_owner import main
from quant_engine.bybit_private_stream import BybitPrivateStream
from quant_engine.market_data import WebSocketConnection
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from test_bybit_mainnet_preflight import _FRAME, _KEY, _PROFILE, _SECRET, FixtureTransport
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _drain_until_shutdown, _process_environment, _until
from test_paper_capability_process import fetch_capability, free_port
from test_venue_history import history_fixture_page

_SESSION = "fixture-mainnet-session"
_ACCOUNT = "mainnet-fixture-account"
_EVENT = "inject-order-event"
_DISCONNECT = "disconnect-private-socket"
_FIXTURE_DIRECTORY = "BYBIT_TEST_MAINNET_DIRECTORY"
_LOSE_LEASE_AFTER_PREPARE = "mainnet-terminate-lease-after-prepare"
PAUSE_RECONCILIATION = "pause-reconciliation"
COMMITTED_RECONCILIATION = "committed-reconciliation"


class _Rest(FixtureTransport):
    def __init__(self) -> None:
        super().__init__(fixed_clock=False)

    def _result(self, path: str, params: Mapping[str, list[str]]) -> dict[str, object]:
        if "startTime" in params and path in ("/v5/order/history", "/v5/execution/list"):
            return history_fixture_page(path, params)
        if path in ("/v5/position/list", "/v5/order/realtime"):
            return {"category": params["category"][0], "list": [], "nextPageCursor": ""}
        if path == "/v5/account/transaction-log":
            return {"category": "linear", "list": [], "nextPageCursor": ""}
        return super()._result(path, params)


class _PrivateSocket:
    def __init__(self, directory: Path, first: bool) -> None:
        self._directory = directory
        self._first = first
        self._received_event = False
        self._closed = False
        self._incoming: asyncio.Queue[str] = asyncio.Queue()
        self._subscribed = False
        self._authorized = False

    async def send(self, data: str, /) -> None:
        message = json.loads(data)
        operation = message["op"]
        if operation == "auth":
            key, expires, signature = message["args"]
            expected = hmac.new(_SECRET, f"GET/realtime{expires}".encode(), hashlib.sha256).hexdigest()
            if key != _KEY or not hmac.compare_digest(signature, expected):
                raise AssertionError("invalid Mainnet fixture authentication")
            self._authorized = True
            self._incoming.put_nowait('{"op":"auth","success":true}')
        elif operation == "subscribe":
            if not self._authorized or message["args"] != ["order.linear", "execution.linear"]:
                raise AssertionError("invalid Mainnet fixture subscription")
            self._subscribed = True
            self._incoming.put_nowait('{"op":"subscribe","success":true}')
        elif operation == "ping":
            self._incoming.put_nowait(json.dumps({"op": "pong", "req_id": message["req_id"]}))
        else:
            raise AssertionError("unexpected Mainnet private-stream operation")

    async def recv(self) -> str:
        while not self._closed:
            if not self._incoming.empty():
                return self._incoming.get_nowait()
            if self._first and self._subscribed and (self._directory / _DISCONNECT).exists():
                raise ConnectionError("mainnet fixture interrupted")
            if self._first and self._subscribed and not self._received_event and (self._directory / _EVENT).exists():
                self._received_event = True
                return json.dumps(
                    {
                        "topic": "order.linear",
                        "data": [
                            {
                                "category": "linear",
                                "orderId": "fixture-outside-order",
                                "orderLinkId": "",
                                "updatedTime": str(time.time_ns() // 1_000_000),
                                "cumExecQty": "0",
                                "qty": "0.001",
                                "orderStatus": "New",
                                "side": "Buy",
                                "symbol": "BTCUSDT",
                            }
                        ],
                    }
                )
            await asyncio.sleep(0.01)
        raise ConnectionError("mainnet fixture closed")

    async def close(self) -> None:
        self._closed = True


def _database(path: Path) -> None:
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(path)


@contextmanager
def _owner(
    database: Path | str,
    session: str = _SESSION,
    status: tuple[Path, int] | None = None,
    control: tuple[Path, Path, dict[str, object]] | None = None,
    proposal: Path | None = None,
    policy: dict[str, object] | None = None,
    *,
    scope_args: tuple[str, ...] = (),
    telemetry_port: int | None = None,
    flags: Path | None = None,
    stdout: int = subprocess.PIPE,
) -> Iterator[subprocess.Popen[bytes]]:
    postgres = isinstance(database, str)
    if flags is None:
        assert isinstance(database, Path)
        flags = database.parent
    with ExitStack() as stack:
        reader, writer = os.pipe()
        stack.callback(os.close, reader)
        with os.fdopen(writer, "wb", buffering=0) as pipe:
            pipe.write(json.dumps(_FRAME).encode())
        inherited = [reader]
        control_args: list[str] = []
        if control is not None or policy is not None:
            policy_fd, policy_writer = os.pipe()
            stack.callback(os.close, policy_fd)
            with os.fdopen(policy_writer, "wb", buffering=0) as pipe:
                if policy is None:
                    assert control is not None
                    policy = control[2]
                pipe.write(json.dumps(policy).encode())
            inherited.append(policy_fd)
            control_args = ["--control-policy-fd", str(policy_fd)]
            if control is not None:
                control_args.extend(
                    [
                        "--control-capability-socket",
                        str(control[0]),
                        "--order-capability-socket",
                        str(control[1]),
                    ]
                )
        process = subprocess.Popen(
            [
                sys.executable,
                __file__,
                "--postgres-service" if postgres else "--database",
                str(database),
                "--session",
                session,
                "--account-ref",
                _ACCOUNT,
                "--profile-ref",
                _PROFILE.profile_ref,
                "--expected-uid",
                _PROFILE.expected_uid,
                "--expected-parent-uid",
                _PROFILE.expected_parent_uid or "",
                "--symbol",
                "BTCUSDT",
                *scope_args,
                "--credentials-fd",
                str(reader),
                "--reconcile-interval",
                "0.1",
                *(
                    []
                    if status is None
                    else ["--status-capability-socket", str(status[0]), "--status-port", str(status[1])]
                ),
                *([] if proposal is None else ["--proposal-capability-socket", str(proposal)]),
                *control_args,
                *([] if telemetry_port is None else ["--telemetry-port", str(telemetry_port)]),
            ],
            pass_fds=tuple(inherited),
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=subprocess.PIPE,
            env={**_process_environment(postgres), _FIXTURE_DIRECTORY: str(flags)},
            bufsize=0,
        )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)


def _stop(process: subprocess.Popen[bytes]) -> None:
    process.send_signal(signal.SIGTERM)
    output, errors = process.communicate(timeout=8)
    _assert_clean_shutdown(process, output, errors)


def _assert_clean_shutdown(process: subprocess.Popen[bytes], output: bytes, errors: bytes) -> None:
    for sensitive in (_SECRET, _KEY.encode(), _PROFILE.expected_uid.encode()):
        if sensitive in output or sensitive in errors:
            raise AssertionError("Mainnet owner output exposed private evidence")
    assert process.returncode == 0 and not errors
    stopped = json.loads(output.splitlines()[-1])
    assert stopped["state"] == "stopped" and stopped["protected"] and not stopped["order_submission_allowed"]


def _complete(row: dict[str, object]) -> bool:
    if row.get("order_submission_allowed") is not False or row.get("protected") is not True:
        raise AssertionError("Mainnet observation opened trading")
    return row.get("reconciliation_complete") is True


def test_mainnet_owner_recovers_private_disconnect_and_retains_protected_revisions(tmp_path: Path) -> None:
    primary, alternate = tmp_path / "mainnet-observation.sqlite", tmp_path / "other-observation.sqlite"
    _database(primary)
    _database(alternate)
    with _owner(primary) as process:
        initial = _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)[-1]
        assert initial["generation"] == 1 and initial["reconciliation_fresh"] is True
        assert initial["private_stream_healthy"] is True and initial["process_peak_rss_bytes"]
        assert isinstance(initial["reconciliation_latency_ms"], float)
        with _owner(alternate, "competing-alias") as competitor:
            output, errors = competitor.communicate(timeout=_COLD_START_TIMEOUT_SECONDS)
            assert competitor.returncode == 1 and not output and errors == b"Mainnet reconciliation worker failed\n"
        (tmp_path / _EVENT).touch()
        event = _until(
            process,
            lambda row: row.get("reconciliation_fresh") is True and row.get("reconciliation_reason") is not None,
        )[-1]
        assert event["generation"] == initial["generation"] and not _complete(event)
        (tmp_path / _DISCONNECT).touch()
        recovered = _until(process, lambda row: row["generation"] == 2 and _complete(row))[-1]
        assert recovered["private_stream_healthy"] is True and recovered["reconnects"] == 1
        _stop(process)

    (tmp_path / _EVENT).unlink()
    (tmp_path / _DISCONNECT).unlink()
    with _owner(primary) as restarted:
        final = _until(restarted, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)[-1]
        assert int(str(final["generation"])) > int(str(recovered["generation"]))
        assert int(str(final["reconciliation_revision"])) > int(str(recovered["reconciliation_revision"]))
        _stop(restarted)

    with closing(sqlite3.connect(primary)) as db:
        assert db.execute("SELECT environment, protected, protection_reason FROM account_sessions").fetchone() == (
            "mainnet",
            1,
            "mainnet_observer_stopped",
        )
        assert db.execute("SELECT COUNT(*) FROM native_execution_events").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM execution_commands").fetchone() == (0,)
        assert db.execute("SELECT COUNT(DISTINCT generation) FROM reconciliation_snapshots").fetchone() == (3,)
    with closing(sqlite3.connect(alternate)) as db:
        assert db.execute("SELECT COUNT(*) FROM account_sessions").fetchone() == (0,)


def test_live_owner_evidence_fences_grants_across_private_event_and_restart(tmp_path: Path) -> None:
    database = tmp_path / "mainnet-authority-process.sqlite"
    _database(database)
    engine = create_engine(f"sqlite:///{database}")
    limits = MainnetActivationLimits(("BTCUSDT",), "b" * 64, Decimal(2), Decimal(5), Decimal(15), 90)
    journal = MainnetAuthorization(sessionmaker(engine), _SESSION, _ACCOUNT, limits)
    try:
        with _owner(database) as process:
            _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            preview = journal.prepare("first-fixture", 30)
            _until(
                process,
                lambda row: (
                    _complete(row) and int(str(row["reconciliation_revision"])) > preview.reconciliation_revision
                ),
            )
            receipt = journal.confirm("first-fixture", preview.digest, approved_once_ref="synthetic-approved-once")
            assert receipt.confirmed_revision > preview.reconciliation_revision and journal.current() == receipt

            (tmp_path / _EVENT).touch()
            _until(process, lambda row: row.get("reconciliation_reason") is not None and not _complete(row))
            assert journal.current() is None

            (tmp_path / _DISCONNECT).touch()
            _until(process, lambda row: row["generation"] == 2 and _complete(row))
            assert journal.current() is None
            fresh = journal.prepare("second-fixture", 30)
            retired = journal.confirm("second-fixture", fresh.digest, approved_once_ref="new-synthetic-approval")
            assert journal.current() == retired
            _stop(process)
            assert journal.current() is None

        (tmp_path / _EVENT).unlink()
        (tmp_path / _DISCONNECT).unlink()
        with _owner(database) as restarted:
            _until(
                restarted,
                lambda row: int(str(row["generation"])) > 2 and _complete(row),
                timeout=_COLD_START_TIMEOUT_SECONDS,
            )
            assert (
                journal.confirm("second-fixture", fresh.digest, approved_once_ref="new-synthetic-approval") == retired
            )
            assert journal.current() is None
            _stop(restarted)
    finally:
        engine.dispose()
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT COUNT(*) FROM execution_commands").fetchone() == (0,)
        assert db.execute("SELECT COUNT(*) FROM mainnet_authorization_events WHERE kind='grant'").fetchone() == (2,)


def test_mainnet_owner_exposes_only_capability_scoped_observation(tmp_path: Path) -> None:
    database = tmp_path / "mainnet-api.sqlite"
    _database(database)
    with tempfile.TemporaryDirectory(prefix="bqmn-", dir=Path("/tmp").resolve()) as directory:
        socket_path = Path(directory) / "private" / "mainnet.sock"
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        with (
            _owner(database, status=(socket_path, port)) as process,
            httpx.Client(base_url=origin, timeout=3, trust_env=False) as client,
        ):
            _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            with _drain_until_shutdown(process) as captured:
                _check_observation(client, origin, socket_path)
            _assert_clean_shutdown(process, *captured.result())
        assert not socket_path.exists()


def _check_observation(client: httpx.Client, origin: str, socket_path: Path) -> None:
    token = fetch_capability(socket_path, _SESSION, origin, environment="mainnet")
    with pytest.raises(ValueError, match="broker_refused"):
        fetch_capability(socket_path, _SESSION, origin, environment="testnet")
    headers = {"Authorization": "Bearer " + token}
    status, book = "/api/v1/mainnet/status", "/api/v1/mainnet/book"
    assert client.get(status).status_code == 401
    assert client.get(book, headers={**headers, "Origin": origin}).status_code == 403
    assert client.get("/api/v1/testnet/status", headers=headers).status_code == 404
    assert client.post(status, headers=headers).status_code == 405
    owner = client.get(status, headers=headers).json()
    assert _complete(owner)
    assert "strategy_activity" not in owner
    detailed_owner = client.get(status, headers=headers, params={"include_strategy_activity": "true"}).json()
    assert detailed_owner["strategy_activity"] == {"queue_depth": 0, "risk_vetoes": 0, "latest": None}
    assert 0 <= owner["reconciliation_age_ms"] < 15_000
    observed = client.get(book, headers=headers)
    assert observed.status_code == 200
    snapshot = observed.json()
    assert snapshot["environment"] == "mainnet" and snapshot["source"] == "mainnet_reconciliation"
    assert snapshot["protected"] and snapshot["equity_usdt"] == "25"
    assert snapshot["account_equity_usd"] == snapshot["ledger_balance_usdt"] == "25"
    assert snapshot["realized_pnl_usdt"] == "0.125" and snapshot["unrealized_pnl_usdt"] == "0"
    assert snapshot["reconciliation_complete"] is True
    account = client.get("/api/v1/account", headers=headers).json()
    assert account["scope"]["protected"] and account["scope"]["reconciliation_complete"]
    assert account["balances"]["equity_usdt"] == "25"
    assert client.get("/api/v1/events", headers=headers).json()["status"]["environment"] == "mainnet"
    assert snapshot["positions"] == snapshot["orders"] == snapshot["recent_fills"] == []
    assert snapshot["reconciliation_revision"] >= owner["reconciliation_revision"]
    risk = "/api/v1/mainnet/risk"
    assert client.get(risk).status_code == 401
    assert client.post(risk, headers=headers).status_code == 405
    view = client.get(risk, headers=headers).json()
    assert view["environment"] == "mainnet" and view["session_id"] == _SESSION
    assert view["protected"] and view["reconciliation_complete"]
    assert view["limits"] is None and view["exposure"]["gross_position_usdt"] == "0"
    now_ms = time.time_ns() // 1_000_000
    history = client.get(
        "/api/v1/mainnet/venue-history",
        headers=headers,
        params={
            "kind": "fills",
            "start_ms": now_ms - 1000,
            "end_ms": now_ms,
        },
    )
    assert history.status_code == 200
    page = history.json()
    assert page["environment"] == "mainnet" and page["source"] == "bybit_history"
    assert page["rows"][0]["trade_id"] == "history-fill" and page["next_page"] is None
    if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1":
        _probe_host(origin, socket_path)


def _probe_host(origin: str, socket_path: Path) -> None:
    result = subprocess.run(
        ["node", "apps/dsh-plugin/test/mainnet-observation-process.ts", origin, str(socket_path), _SESSION],
        cwd=Path(__file__).resolve().parents[4],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=8,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stdout == b"built_host_mainnet_observation_ok\n"


if __name__ == "__main__":
    directory = Path(os.environ[_FIXTURE_DIRECTORY])
    attempts = 0
    reconcile = BybitPrivateStream.reconcile

    async def pause_after_commit(stream: BybitPrivateStream) -> ReconciliationRecord:
        snapshot = await reconcile(stream)
        pause = directory / PAUSE_RECONCILIATION
        if pause.exists():
            (directory / COMMITTED_RECONCILIATION).touch()
            while pause.exists():
                await asyncio.sleep(0.01)
        return snapshot

    setattr(BybitPrivateStream, "reconcile", pause_after_commit)  # noqa: B010 - replace fixture method only

    async def connector(url: str) -> WebSocketConnection:
        global attempts
        if url != "wss://stream.bybit.com/v5/private":
            raise AssertionError("Mainnet fixture used the wrong private endpoint")
        attempts += 1
        return _PrivateSocket(directory, first=attempts == 1)

    if "--control-policy-fd" in sys.argv:
        from quant_data.postgres_runtime import postgres_service_engine
        from quant_engine.bybit_mainnet_control import MainnetOwnedRuntime, MainnetRuntimeFactory
        from quant_engine.bybit_mainnet_execution import MainnetNativeAuthority
        from quant_engine.bybit_session import BybitAccountSession
        from quant_execution.bybit_mainnet_preflight import BybitMainnetReconciliationReader
        from test_bybit_mainnet_execution import _ExecutionReports, _Sandbox
        from test_bybit_operator_order import _terminate_fixture_owner

        sandbox: MainnetRuntimeFactory
        if (directory / "mainnet-conditional-exit-fixture").exists():
            from test_bybit_mainnet_conditional_exit import venue_fixture as conditional_fixture

            reports, sandbox = conditional_fixture(directory)
        elif (directory / "emergency-fixture").exists():
            from test_bybit_mainnet_emergency_process import venue_fixture

            reports, sandbox = venue_fixture(directory)
        elif (directory / "position-exit-fixture").exists():
            from test_bybit_mainnet_exit_process import venue_fixture as exit_fixture

            reports, sandbox = exit_fixture(directory)
        else:
            reports = _ExecutionReports()

            def after_prepare() -> None:
                if (directory / _LOSE_LEASE_AFTER_PREPARE).exists():
                    engine = postgres_service_engine(sys.argv[sys.argv.index("--postgres-service") + 1])
                    try:
                        _terminate_fixture_owner(engine, 0x42594D4F)
                    finally:
                        engine.dispose()

            async def default_sandbox(
                _session: BybitAccountSession,
                _reader: BybitMainnetReconciliationReader,
                _authority: MainnetNativeAuthority,
                _symbols: tuple[str, ...],
            ) -> MainnetOwnedRuntime:
                return _Sandbox(after_prepare, uncertain=False)

            sandbox = default_sandbox

        main(
            transport=reports,
            connector=connector,
            lock_directory=directory / "mainnet-locks",
            runtime_factory=sandbox,
        )
    else:
        reports = _Rest()
        if (directory / "zero-available-margin").exists():
            reports.available = "0"
        main(transport=reports, connector=connector, lock_directory=directory / "mainnet-locks")
