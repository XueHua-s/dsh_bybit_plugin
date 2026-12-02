"""Drive the operator entry point in an isolated process with injected venue sockets."""

import asyncio
import fcntl
import json
import os
import select
import signal
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path

import pytest
from nautilus_trader.adapters.sandbox.config import SandboxExecutionClientConfig
from nautilus_trader.adapters.sandbox.factory import SandboxLiveExecClientFactory
from nautilus_trader.config import LiveExecEngineConfig, LoggingConfig, TradingNodeConfig
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.identifiers import TraderId
from nautilus_trader.model.instruments import CryptoPerpetual
from quant_data.migrations import upgrade_sqlite
from quant_engine.bybit_owner_bootstrap import main
from quant_engine.bybit_private_stream import BybitPrivateStream
from quant_engine.bybit_session import BybitSession
from quant_engine.local_database_lock import open_database_lock
from quant_engine.market_data import WebSocketConnection
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_native_node import NativeTestnetRuntime, NativeTestnetStrategy
from sqlalchemy import create_engine, text

_FIXTURE = {"api_key": "fixture-owner-key", "api_secret": "fixture-owner-secret-bytes"}
_COLD_START_TIMEOUT_SECONDS = 20


class _Transport:
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert headers["X-BAPI-API-KEY"] == _FIXTURE["api_key"]
        if url.endswith("/v5/user/query-api"):
            result: dict[str, object] = {"userID": "81234567"}
        elif url.endswith("/wallet-balance"):
            coin = {
                "coin": "USDT",
                "walletBalance": "100",
                "equity": "100",
                "usdValue": "100",
                "unrealisedPnl": "0",
                "cumRealisedPnl": "-0.125",
                "bonus": "0",
                "borrowAmount": "0",
                "spotBorrow": "0",
                "locked": "0",
                "marginCollateral": True,
                "collateralSwitch": True,
            }
            result = {
                "list": [
                    {"accountType": "UNIFIED", "totalEquity": "100", "totalAvailableBalance": "100", "coin": [coin]}
                ]
            }
        else:
            result = {"category": "linear", "list": []}
        return json.dumps({"retCode": 0, "result": result}).encode()


class _Socket:
    def __init__(self, disconnect: bool) -> None:
        self.queue: asyncio.Queue[str | None] = asyncio.Queue()
        self.disconnect = disconnect

    async def send(self, data: str) -> None:
        packet = json.loads(data)
        op = packet["op"]
        self.queue.put_nowait(json.dumps({"op": op, "success": True}))
        if op == "subscribe" and self.disconnect:
            asyncio.get_running_loop().call_later(0.35, self.queue.put_nowait, None)

    async def recv(self) -> str:
        payload = await self.queue.get()
        if payload is None:
            raise ConnectionError("fixture disconnect")
        return payload

    async def close(self) -> None:
        self.queue.put_nowait(None)


def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _Transport())


def _stream(session: BybitSession, provider: BybitReadOnlyProvider) -> BybitPrivateStream:
    opened = 0

    async def connect(_: str) -> WebSocketConnection:
        nonlocal opened
        opened += 1
        return _Socket(disconnect=opened == 1)

    return BybitPrivateStream(session, provider, connector=connect, retry_seconds=0.05)


class _SandboxNative(NativeTestnetRuntime):
    def __init__(
        self, node: TradingNode, strategy: NativeTestnetStrategy, *, symbol: str, transport_lost: Callable[[], bool]
    ) -> None:
        super().__init__(node, strategy, startup_timeout=2)
        self._symbol = symbol
        self._seen = False
        self._transport_lost = transport_lost

    def _transport_connected(self) -> bool:
        if not self._strategy.is_running or self._symbol == "SOLUSDT" or self._transport_lost():
            return False
        active = not (self._symbol == "ETHUSDT" and self._seen)
        self._seen = True
        return active


def _native(
    binding: BybitAccountBinding,
    credential: BybitCredentialMaterial,
    symbols: tuple[str, ...],
    *,
    strategy_factory: Callable[[asyncio.AbstractEventLoop], NativeTestnetStrategy] = NativeTestnetStrategy,
    instrument: CryptoPerpetual | None = None,
    transport_lost: Callable[[], bool] = lambda: False,
) -> NativeTestnetRuntime:
    if binding.expected_uid != "81234567":
        raise SystemExit(77)  # The worker must refuse before invoking a node factory.
    assert credential.api_key == _FIXTURE["api_key"] and credential.api_secret == _FIXTURE["api_secret"]
    assert symbols in {("BTCUSDT",), ("ETHUSDT",), ("SOLUSDT",)}
    # Simulate unsanitized native diagnostics written directly to the process fds.
    os.write(1, credential.api_key.encode())
    os.write(2, credential.api_secret.encode())
    loop = asyncio.get_running_loop()
    strategy = strategy_factory(loop)
    node = TradingNode(
        TradingNodeConfig(
            trader_id=TraderId("TESTNET-001"),
            logging=LoggingConfig(log_level="OFF"),
            exec_engine=LiveExecEngineConfig(reconciliation=False, inflight_check_interval_ms=0),
            exec_clients={
                "BYBIT": SandboxExecutionClientConfig(
                    venue="BYBIT", starting_balances=["100 USDT"], base_currency="USDT", book_type="L1_MBP"
                )
            },
            timeout_post_stop=0.01,
        ),
        loop=loop,
    )
    if instrument is not None:
        node.cache.add_instrument(instrument)
    node.trader.add_strategy(strategy)
    node.add_exec_client_factory("BYBIT", SandboxLiveExecClientFactory)
    node.build()
    return _SandboxNative(node, strategy, symbol=symbols[0], transport_lost=transport_lost)


def _args(database: Path | str, fd: int) -> list[str]:
    return [
        "--database" if isinstance(database, Path) else "--postgres-service",
        str(database),
        "--session",
        "owner-fixture-session",
        "--profile-ref",
        "fixture-profile",
        "--account-ref",
        "fixture-account",
        "--expected-uid",
        "81234567",
        "--credentials-fd",
        str(fd),
        "--reconcile-interval",
        "0.05",
    ]


def _process_environment(postgres: bool = False) -> dict[str, str]:
    environment = {"PATH": os.environ["PATH"]}
    if postgres:
        for name in ("PGSERVICEFILE", "PGPASSWORD", "DYLD_FALLBACK_LIBRARY_PATH"):
            if name in os.environ:
                environment[name] = os.environ[name]
    return environment


@contextmanager
def _process(
    database: Path | str,
    *extra: str,
    order: dict[str, object] | None = None,
    script: str = __file__,
    action_flag: str = "--approved-order-fd",
    extra_frames: tuple[tuple[str, dict[str, object]], ...] = (),
):
    reader, writer = os.pipe()
    with closing(os.fdopen(reader, "rb")), closing(os.fdopen(writer, "wb", buffering=0)), ExitStack() as descriptors:
        order_args: list[str] = []
        pass_fds = (reader,)
        frames = extra_frames if order is None else (*extra_frames, (action_flag, order))
        for flag, payload in frames:
            order_reader, order_writer = os.pipe()
            descriptors.callback(os.close, order_reader)
            with closing(os.fdopen(order_writer, "wb", buffering=0)) as frame:
                frame.write(json.dumps(payload).encode())
            pass_fds += (order_reader,)
            order_args += [flag, str(order_reader)]
        process = subprocess.Popen(
            [sys.executable, script, *_args(database, reader), *extra, *order_args],
            env=_process_environment(isinstance(database, str)),
            pass_fds=pass_fds,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        os.write(writer, json.dumps(_FIXTURE).encode())
    try:
        yield process
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)


@contextmanager
def _drain_until_shutdown(worker: subprocess.Popen[bytes]) -> Iterator[Future[tuple[bytes, bytes]]]:
    # The fixture reports at every reconciliation. Drain its pipes while exercising HTTP.
    with ThreadPoolExecutor(max_workers=1) as pool:
        captured = pool.submit(worker.communicate, timeout=90)
        try:
            yield captured
        finally:
            if worker.poll() is None:
                worker.send_signal(signal.SIGTERM)
            try:
                captured.result(timeout=8)
            except TimeoutError:
                if worker.poll() is None:
                    worker.kill()
                raise AssertionError("native fixture did not shut down on SIGTERM") from None


def _until(
    process: subprocess.Popen[bytes], matches: Callable[[dict[str, object]], bool], *, timeout: float = 8
) -> list[dict[str, object]]:
    assert process.stdout is not None
    received = []
    until = time.monotonic() + timeout
    while time.monotonic() < until and process.poll() is None:
        if not select.select([process.stdout], [], [], 0.2)[0]:
            continue
        raw = process.stdout.readline()
        if not raw:
            break
        status = json.loads(raw)
        received.append(status)
        if matches(status):
            return received
    raise AssertionError("Testnet worker never reported the expected status")


def _until_recovered(process: subprocess.Popen[bytes]) -> list[dict[str, object]]:
    # Every caller starts a new interpreter before the fixture's first reconnect.
    return _until(
        process,
        lambda row: row.get("reconnects") == 1 and row.get("reconciliation_complete") is True,
        timeout=_COLD_START_TIMEOUT_SECONDS,
    )


def _database(tmp_path: Path) -> Path:
    database = tmp_path / "operator.sqlite"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(database)
    return database


def test_private_owner_reconciles_reconnects_excludes_competitors_and_fences_on_sigterm(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with _process(database) as owner:
        observations = _until_recovered(owner)
        assert any(row.get("generation") == 1 for row in observations)
        last = observations[-1]
        assert last["generation"] == 2
        assert last["protected"] is True
        with _process(database) as contender:
            stdout, stderr = contender.communicate(timeout=_COLD_START_TIMEOUT_SECONDS)
            assert contender.returncode == 1
            assert not stdout and stderr == b"Testnet reconciliation worker failed\n"
        owner.send_signal(signal.SIGTERM)
        stdout, stderr = owner.communicate(timeout=8)
        assert owner.returncode == 0
        assert not stderr
        assert json.loads(stdout.splitlines()[-1]) == {"environment": "testnet", "state": "stopped", "protected": True}
        assert all(value.encode() not in stdout + stderr for value in _FIXTURE.values())

    engine = create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT generation, protected, reconciliation_revision FROM account_sessions")
            ).one()
            assert row.generation == 3
            assert row.protected == 1
            assert row.reconciliation_revision >= 1
    finally:
        engine.dispose()


def test_replacement_process_recovers_the_crashed_owners_database(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with _process(database) as owner:
        before = _until_recovered(owner)[-1]
        owner.kill()
        owner.communicate(timeout=5)
        assert owner.returncode == -signal.SIGKILL
    with _process(database) as replacement:
        after = _until_recovered(replacement)[-1]
        assert int(str(after["generation"])) > int(str(before["generation"]))
        assert int(str(after["reconciliation_revision"])) > int(str(before["reconciliation_revision"]))
        assert after["protected"] is True
        replacement.send_signal(signal.SIGTERM)
        output, errors = replacement.communicate(timeout=8)
        assert replacement.returncode == 0 and not errors
        assert json.loads(output.splitlines()[-1])["state"] == "stopped"


def test_cli_rejects_regular_file_instead_of_inherited_pipe(tmp_path: Path) -> None:
    fake = tmp_path / "regular"
    fake.write_text(json.dumps(_FIXTURE))
    with fake.open("rb") as stream:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "quant_engine.bybit_owner_bootstrap",
                *_args(tmp_path / "no.sqlite", stream.fileno()),
            ],
            pass_fds=(stream.fileno(),),
            capture_output=True,
            check=False,
            timeout=_COLD_START_TIMEOUT_SECONDS,
        )
    assert result.returncode == 1
    assert not result.stdout and result.stderr == b"Testnet reconciliation worker failed\n"


def test_native_owner_starts_sandbox_on_main_loop_and_stops_protected(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with _process(database, "--native-symbol", "BTCUSDT") as owner:
        status = _until(
            owner,
            lambda row: (
                row.get("native_node_state") == "connected"
                and row["reconciliation_complete"] is True
                and row["equity_history_ready"] is True
                and isinstance(revision := row["reconciliation_revision"], int)
                and revision >= 3
            ),
            timeout=_COLD_START_TIMEOUT_SECONDS,
        )[-1]
        assert status["protected"] is True
        assert status["native_market_queue"] == 0
        assert status["native_execution_event_queue"] == 0
        assert status["native_acceptance_latency_ms"] is None
        assert isinstance(status["process_peak_rss_bytes"], int) and status["process_peak_rss_bytes"] > 0
        assert isinstance(status["process_cpu_percent"], float) and status["process_cpu_percent"] >= 0
        assert isinstance(status["reconciliation_latency_ms"], float) and status["reconciliation_latency_ms"] >= 0
        owner.send_signal(signal.SIGTERM)
        output, stderr = owner.communicate(timeout=8)
        assert owner.returncode == 0 and not stderr
        assert json.loads(output.splitlines()[-1]) == {"environment": "testnet", "state": "stopped", "protected": True}


def test_native_transport_loss_fails_protected_and_replacement_recovers(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with _process(database, "--native-symbol", "ETHUSDT", "--native-restart-limit", "0") as owner:
        # Includes interpreter/Nautilus startup, before the injected transport loss.
        output, stderr = owner.communicate(timeout=_COLD_START_TIMEOUT_SECONDS)
        assert owner.returncode == 1 and stderr == b"Testnet reconciliation worker failed\n"
        facts = [json.loads(line) for line in output.splitlines()]
        assert {row["native_node_state"] for row in facts} >= {"connected", "failed"}
        assert facts[-1]["native_node_reason"] == "native_transport_lost"
        assert all(row["protected"] for row in facts)
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT protected, protection_reason FROM account_sessions").fetchone() == (
            1,
            "native_transport_lost",
        )
    with _process(database, "--native-symbol", "BTCUSDT") as replacement:
        after = _until(
            replacement, lambda row: row.get("native_node_state") == "connected", timeout=_COLD_START_TIMEOUT_SECONDS
        )[-1]
        assert after["generation"] > facts[-1]["generation"]
        assert after["protected"] is True
        replacement.send_signal(signal.SIGTERM)
        _, errors = replacement.communicate(timeout=8)
        assert replacement.returncode == 0 and not errors


def test_native_owner_denies_wrong_uid_before_constructing_node(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with _process(database, "--native-symbol", "BTCUSDT", "--expected-uid", "300000") as owner:
        output, errors = owner.communicate(timeout=8)
        assert owner.returncode == 1 and not output
        assert errors == b"Testnet reconciliation worker failed\n"
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT protected, protection_reason FROM account_sessions").fetchone() == (
            1,
            "native_identity_unverified",
        )


def test_native_startup_timeout_exits_protected(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with _process(database, "--native-symbol", "SOLUSDT", "--native-restart-limit", "0") as owner:
        # The subprocess imports Nautilus before its two-second startup deadline begins.
        output, errors = owner.communicate(timeout=15)
        assert owner.returncode == 1 and errors == b"Testnet reconciliation worker failed\n"
        facts = [json.loads(line) for line in output.splitlines()]
        assert {row["native_node_state"] for row in facts} == {"connecting", "failed"}
        assert facts[-1]["native_node_reason"] == "native_startup_timeout"
        assert all(row["protected"] for row in facts)


def test_native_retry_budget_ends_in_protection_after_repeated_faults(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with _process(database, "--native-symbol", "ETHUSDT", "--native-restart-limit", "1") as owner:
        output, errors = owner.communicate(timeout=12)
        assert owner.returncode == 1 and errors == b"Testnet reconciliation worker failed\n"
    facts = [json.loads(line) for line in output.splitlines()]
    assert all(row["protected"] for row in facts)
    faults = [row for row in facts if row.get("native_node_state") == "failed"]
    assert [row["native_restart_count"] for row in faults] == [0, 1]
    assert faults[1]["generation"] > faults[0]["generation"]
    assert sum(row.get("state") == "native_recovering" for row in facts) == 1
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT protected, protection_reason FROM account_sessions").fetchone() == (
            1,
            "native_transport_lost",
        )


def test_stop_during_native_backoff_retains_lock_until_shutdown(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with _process(database, "--native-symbol", "ETHUSDT") as owner:
        status = _until(owner, lambda row: row.get("state") == "native_recovering")[-1]
        assert status["protected"] is True and status["native_restart_count"] == 0
        with open_database_lock(database, "bybit-owner") as lock, pytest.raises(BlockingIOError):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        owner.send_signal(signal.SIGTERM)
        output, errors = owner.communicate(timeout=8)
        assert owner.returncode == 0 and not errors
        assert [json.loads(line) for line in output.splitlines()] == [
            {"environment": "testnet", "state": "stopped", "protected": True}
        ]
    with open_database_lock(database, "bybit-owner") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_stream, native_factory=_native)
