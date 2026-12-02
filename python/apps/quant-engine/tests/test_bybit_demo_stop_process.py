"""Stop Demo entry and reconcile one managed cancellation through the native sandbox."""

import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from quant_engine.bybit_demo_owner import main
from quant_engine.market_data import WebSocketConnection
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_demo_cancel_process import (
    _CANCELLED,
    _CLIENT_ID,
    _OPEN,
    _PUBLISH,
    _CancelReports,
    _PriorOrderStrategy,
    _seed,
)
from test_bybit_demo_order_process import _FAULT, _RUNTIME, _new_runtime
from test_bybit_demo_owner_process import _FLAGS_DIRECTORY, _SESSION, _WIRE, _DemoSocket, _frame, _owner, _until_demo
from test_bybit_owner_process import _drain_until_shutdown
from test_paper_capability_process import fetch_capability, free_port


def _wait_status(client: httpx.Client, endpoint: Path, predicate, *, previous: str | None = None):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        try:
            token = fetch_capability(endpoint, _SESSION, str(client.base_url).rstrip("/"), environment="demo")
            if token != previous:
                response = client.get(
                    "/api/v1/demo/status?include_entry_control=true", headers={"Authorization": "Bearer " + token}
                )
                if response.status_code == 200 and predicate(response.json()):
                    return response.json(), token
        except (OSError, ValueError, httpx.HTTPError):
            pass
        time.sleep(0.03)
    raise AssertionError("Demo stop did not reach the reconciled state")


def test_demo_stop_cancels_only_managed_orders_and_recovers_without_replay(
    tmp_path: Path,
    venue_storage: tuple[Path | str, Engine],
) -> None:
    database, engine = venue_storage
    original = _seed(engine)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="bqds-", dir=Path("/tmp").resolve()) as directory:
        observation = Path(directory) / "private" / "observe.sock"
        control = observation.with_name("control.sock")
        with _owner(
            database,
            observation,
            port,
            frame=_frame(),
            flags=tmp_path,
            script=__file__,
            extra=("--entry-control-socket", str(control), "--stop-symbol", "BTCUSDT"),
        ) as worker:
            _until_demo(worker, lambda row: row.get("ready") is True)
            with (
                _drain_until_shutdown(worker) as logs,
                httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
            ):
                before, observer = _wait_status(client, observation, lambda row: row["ready"])
                operator = fetch_capability(control, _SESSION, origin, environment="demo")
                assert before["entry_control"]["control_enabled"] and before["entry_control"]["cancellation_enabled"]
                assert (
                    client.get("/api/v1/demo/book", headers={"Authorization": "Bearer " + observer}).json()[
                        "recent_fills"
                    ]
                    == []
                )
                body = {
                    "environment": "demo",
                    "session_id": _SESSION,
                    "request_id": "demo-stop-native",
                    "action": "stop",
                }
                path = "/api/v1/demo/entry-control"
                assert client.post(path, headers={"Authorization": "Bearer " + observer}, json=body).status_code == 401
                response = client.post(path, headers={"Authorization": "Bearer " + operator}, json=body)
                assert response.status_code == 200
                revision = response.json()["applied_revision"]
                pending, _ = _wait_status(client, observation, lambda row: row["entry_control"]["managed_pending"] == 1)
                assert pending["entry_control"]["mode"] == "stop"
                deadline = time.monotonic() + 5
                while not (tmp_path / _CANCELLED).exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                assert (tmp_path / _CANCELLED).exists()
                _, observer = _wait_status(
                    client, observation, lambda row: row["entry_control"]["latest_cancel_outcome"] == "handed_off"
                )
                with engine.connect() as db:
                    assert db.scalar(text("SELECT state FROM execution_commands")) == "accepted"
                # Lose the native transport before its signed terminal report appears.
                (tmp_path / _FAULT).touch()
                recovered, fresh = _wait_status(
                    client, observation, lambda row: row["entry_control"]["mode"] == "stop", previous=observer
                )
                assert recovered["entry_control"]["managed_pending"] == 1
                assert not recovered["entry_control"]["cancellation_enabled"]
                assert client.post(path, headers={"Authorization": "Bearer " + operator}, json=body).status_code == 401
                fresh_operator = fetch_capability(control, _SESSION, origin, environment="demo")
                replay = client.post(path, headers={"Authorization": "Bearer " + fresh_operator}, json=body)
                assert replay.status_code == 200 and replay.json()["applied_revision"] == revision
                (tmp_path / _PUBLISH).touch()
                _wait_status(client, observation, lambda row: row["entry_control"]["managed_pending"] == 0)
                receipt = client.get(
                    f"/api/v1/demo/cancellations/stop:{revision}:{original.id}",
                    headers={"Authorization": "Bearer " + fresh},
                )
                assert receipt.status_code == 200 and receipt.json()["state"] == "cancelled"
            assert worker.returncode == 0 and not logs.result()[1]
        assert not observation.exists() and not control.exists()
    assert (tmp_path / _RUNTIME).read_text().splitlines() == ["start"]
    with engine.connect() as db:
        assert db.scalar(text("SELECT state FROM execution_commands")) == "cancelled"
        assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 1
        assert db.scalar(text("SELECT count(*) FROM emergency_events WHERE event_id LIKE 'operator:entry:%'")) == 1
        assert db.scalar(text("SELECT count(*) FROM emergency_events WHERE state='cancel_open'")) == 1
        assert db.scalar(text("SELECT count(*) FROM native_protection_events")) >= 1


def test_demo_stop_without_cancel_scope_reports_managed_pending(
    tmp_path: Path,
    venue_storage: tuple[Path | str, Engine],
) -> None:
    database, engine = venue_storage
    original = _seed(engine)
    # A signed mock report exists, while no cancellation runtime is configured.
    (tmp_path / _OPEN).write_text(
        json.dumps(
            {
                "orderId": "demo-known-pending",
                "orderLinkId": _CLIENT_ID,
                "symbol": "BTCUSDT",
                "side": "Buy",
                "orderStatus": "New",
                "updatedTime": str(time.time_ns() // 1_000_000),
                "qty": "0.001",
                "cumExecQty": "0",
            }
        )
    )
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="bqdn-", dir=Path("/tmp").resolve()) as directory:
        observation = Path(directory) / "private" / "observe.sock"
        control = observation.with_name("control.sock")
        with _owner(
            database,
            observation,
            port,
            frame=_frame(),
            flags=tmp_path,
            script=__file__,
            extra=("--entry-control-socket", str(control)),
        ) as worker:
            _until_demo(worker, lambda row: row.get("ready") is True)
            with (
                _drain_until_shutdown(worker) as logs,
                httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
            ):
                operator = fetch_capability(control, _SESSION, origin, environment="demo")
                response = client.post(
                    "/api/v1/demo/entry-control",
                    headers={"Authorization": "Bearer " + operator},
                    json={
                        "environment": "demo",
                        "session_id": _SESSION,
                        "request_id": "demo-stop-unconfigured-cancel",
                        "action": "stop",
                    },
                )
                assert response.status_code == 200
                state, _ = _wait_status(client, observation, lambda row: row["entry_control"]["mode"] == "stop")
                facts = state["entry_control"]
                assert facts["managed_pending"] == 1 and facts["outside_native_scope"] == 1
                assert not facts["cancellation_enabled"] and facts["latest_cancel_outcome"] is None
            assert worker.returncode == 0 and not logs.result()[1]
    assert not (tmp_path / _RUNTIME).exists() and not (tmp_path / _CANCELLED).exists()
    with engine.connect() as db:
        assert db.scalar(text("SELECT state FROM execution_commands WHERE id=:id"), {"id": original.id}) == "accepted"
        assert db.scalar(text("SELECT count(*) FROM emergency_events WHERE state='cancel_open'")) == 0


if __name__ == "__main__":
    flags = Path(os.environ[_FLAGS_DIRECTORY])

    async def connect(url: str) -> WebSocketConnection:
        assert url == _WIRE
        return _DemoSocket(flags, first=False)

    main(
        transport=_CancelReports(flags),
        connector=connect,
        lock_directory=flags / "account-locks",
        runtime_factory=lambda binding, credential, symbols: _new_runtime(
            flags,
            binding,
            credential,
            symbols,
            strategy_factory=lambda loop: _PriorOrderStrategy(loop, flags),
        ),
    )
