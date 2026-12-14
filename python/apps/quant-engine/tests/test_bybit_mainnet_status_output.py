"""Keep protected Mainnet reconciliation independent of its CLI output consumer."""

import os
import signal
import sqlite3
import time
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest
from test_bybit_mainnet_owner import _SESSION, _complete, _database, _owner
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS
from test_paper_capability_process import fetch_capability, free_port


def test_mainnet_owner_reconciles_and_stops_with_a_full_status_pipe(tmp_path: Path) -> None:
    database = tmp_path / "mainnet-status-output.sqlite"
    _database(database)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"

    with TemporaryDirectory(prefix="bqmo-", dir=Path("/tmp").resolve()) as directory, ExitStack() as pipes:
        socket_path = Path(directory) / "private" / "observe.sock"
        reader, writer = os.pipe()
        pipes.callback(os.close, reader)
        pipes.callback(os.close, writer)
        os.set_blocking(writer, False)
        for block in (b" " * os.fpathconf(writer, "PC_PIPE_BUF"), b" "):
            with pytest.raises(BlockingIOError):
                while True:
                    os.write(writer, block)
        os.set_blocking(writer, True)

        with (
            _owner(database, status=(socket_path, port), stdout=writer) as process,
            httpx.Client(base_url=origin, timeout=3, trust_env=False) as client,
        ):
            deadline = time.monotonic() + _COLD_START_TIMEOUT_SECONDS
            while not socket_path.is_socket() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            assert socket_path.is_socket()
            capability = fetch_capability(socket_path, _SESSION, origin, environment="mainnet")
            headers = {"Authorization": "Bearer " + capability}

            observed: set[int] = set()
            while len(observed) < 2 and time.monotonic() < deadline:
                status = client.get("/api/v1/mainnet/status", headers=headers).raise_for_status().json()
                if _complete(status):
                    observed.add(status["reconciliation_revision"])
                time.sleep(0.05)
            assert len(observed) == 2
            process.send_signal(signal.SIGTERM)
            assert process.wait(timeout=8) == 0
        assert not socket_path.exists()

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT protected, protection_reason FROM account_sessions").fetchone() == (
            1,
            "mainnet_observer_stopped",
        )
        assert connection.execute("SELECT COUNT(*) FROM execution_commands").fetchone() == (0,)
