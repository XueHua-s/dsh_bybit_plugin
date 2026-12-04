"""Drive the native observer, private broker and emergency control in real processes."""

import os
import re
import subprocess
import tempfile
import time
from contextlib import closing
from math import isfinite
from pathlib import Path

import httpx
import pytest
from test_bybit_emergency_control import _control, _state
from test_bybit_operator_order import __file__ as order_fixture
from test_bybit_operator_order import _approval, _result
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _database, _drain_until_shutdown, _process, _until
from test_paper_capability_process import fetch_capability, free_port


def test_observer_serves_only_bound_testnet_status_and_durable_receipt(tmp_path: Path) -> None:
    database = _database(tmp_path)
    session = "owner-fixture-session"
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bqtn-", dir=Path("/tmp").resolve()) as directory:
        endpoint = Path(directory) / "private" / "testnet.sock"
        control = endpoint.with_name("entry.sock")
        with (
            _process(
                database,
                "--native-symbol",
                "BTCUSDT",
                "--status-capability-socket",
                str(endpoint),
                "--status-port",
                str(port),
                "--entry-control-socket",
                str(control),
                order=_approval(),
                script=str(order_fixture),
            ) as worker,
            closing(httpx.Client(base_url=origin, trust_env=False, timeout=2)) as client,
        ):
            _until(worker, lambda row: _result(row, "command_state", "filled"), timeout=_COLD_START_TIMEOUT_SECONDS)
            with _drain_until_shutdown(worker) as captured:
                token = _check_observer(database, endpoint, origin, session, client)
                _check_control(database, endpoint, control, origin, session, client, token)
            output, errors = captured.result()
            if worker.returncode != 0 or errors or token.encode() in output:
                raise AssertionError("native observer shutdown or output redaction failed")
        assert not endpoint.exists() and not control.exists()


def _check_observer(database: Path, endpoint: Path, origin: str, session: str, client: httpx.Client) -> str:
    token = fetch_capability(endpoint, session, origin, environment="testnet")
    with pytest.raises(ValueError, match="broker_refused"):
        fetch_capability(endpoint, session, origin)
    with pytest.raises(ValueError, match="broker_refused"):
        fetch_capability(endpoint, "wrong-session", origin, environment="testnet")
    headers = {"Authorization": "Bearer " + token}
    status_path = "/api/v1/testnet/status"
    assert client.get(status_path).status_code == 401
    assert client.get(status_path, headers={**headers, "Origin": origin}).status_code == 403
    assert client.get(status_path, headers={**headers, "Host": "different"}).status_code == 403
    assert client.post(status_path, headers=headers).status_code == 405
    status = client.get(status_path, headers=headers).json()
    assert status["environment"] == "testnet" and status["session_id"] == session
    assert status["scheduling_allowed"] is True and status["protected"] is True
    assert status["native_state"] == "connected" and status["entry_revision"] == 0
    book_path = "/api/v1/testnet/book"
    assert client.get(book_path).status_code == 401
    assert client.post(book_path, headers=headers).status_code == 405
    book = client.get(book_path, headers=headers)
    assert book.status_code == 200
    snapshot = book.json()
    assert snapshot["environment"] == "testnet" and snapshot["session_id"] == session
    assert snapshot["source"] == "testnet_reconciliation" and snapshot["generation"] == status["generation"]
    assert snapshot["reconciliation_revision"] >= status["reconciliation_revision"]
    assert snapshot["capture_time_ms"] >= snapshot["valuation_time_ms"] > 0
    assert snapshot["account_equity_usd"] == snapshot["ledger_balance_usdt"] == "100"
    assert snapshot["realized_pnl_usdt"] == "-0.125" and snapshot["unrealized_pnl_usdt"] == "0"
    assert client.get("/api/v1/account", headers=headers).json()["balances"]["account_equity_usd"] == "100"
    assert client.get("/api/v1/events", headers=headers).json()["status"]["ready"] is True
    assert len(snapshot["recent_fills"]) == 1
    fill = snapshot["recent_fills"][0]
    assert fill["symbol"] == "BTCUSDT" and fill["quantity"] == "0.001" and fill["side"] == "buy"
    assert "wallet" not in snapshot and "account_id" not in snapshot
    risk_path = "/api/v1/testnet/risk"
    assert client.get(risk_path).status_code == 401
    assert client.get(risk_path, headers={**headers, "Origin": origin}).status_code == 403
    assert client.post(risk_path, headers=headers).status_code == 405
    risk = client.get(risk_path, headers=headers).json()
    assert risk["environment"] == "testnet" and risk["session_id"] == session
    assert risk["limits"] == {
        "max_position_usdt": "12",
        "max_leverage": "1",
        "max_daily_loss_fraction": "0.05",
        "max_drawdown_fraction": "0.1",
        "max_account_exposure_usdt": "12",
    }
    assert risk["exposure"]["position_count"] == len(snapshot["positions"])
    assert float(risk["exposure"]["gross_position_usdt"]) >= abs(float(risk["exposure"]["net_position_usdt"]))
    latency = status["native_acceptance_latency_ms"]
    assert isinstance(latency, float) and isfinite(latency) and latency >= 0
    lookup = "/api/v1/testnet/commands/by-request"
    command = client.get(lookup, params={"request_id": "sandbox-ioc-1"}, headers=headers).json()
    assert command["state"] == "filled" and command["cumulative_filled"] == "0.001"
    assert command["session_id"] == session and command["request_id"] == "sandbox-ioc-1"
    _probe_host(origin, endpoint, session, "open")
    frozen = _state(_control(database, "freeze", "--request-id", "status-fixture-freeze"), "freeze")
    changed = client.get(status_path, headers=headers).json()
    assert changed["entry_revision"] == frozen and changed["scheduling_allowed"] is False
    assert changed["entry_mode"] == "freeze"
    assert changed["native_acceptance_latency_ms"] == latency
    protected = client.get(risk_path, headers=headers).json()
    assert protected["protected"] and any(
        event["kind"] == "emergency" and event["code"] == "freeze_new" for event in protected["events"]
    )
    _probe_host(origin, endpoint, session, "freeze")
    _check_history(client, headers)
    assert client.get(lookup, params={"request_id": "missing"}, headers=headers).status_code == 404
    return token


def _check_history(client: httpx.Client, headers: dict[str, str]) -> None:
    path = "/api/v1/testnet/venue-history"
    now = time.time_ns() // 1_000_000
    query = {"kind": "orders", "start_ms": now - 1000, "end_ms": now}
    assert client.get(path, params=query).status_code == 401
    assert client.get(path, params=query, headers={**headers, "Origin": "https://invalid.example"}).status_code == 403
    assert client.get(path, params={**query, "account_ref": "foreign"}, headers=headers).status_code == 422
    response = client.get(path, params=query, headers=headers)
    assert response.status_code == 200
    initial = response.json()
    assert initial["environment"] == "testnet" and initial["rows"][0]["status"] == "Cancelled"
    assert initial["rows"][0]["filled_quantity"] == "0.0001"
    following = {**query, "page": initial["next_page"]}
    assert client.get(path, params={**following, "kind": "fills"}, headers=headers).status_code == 422
    next_response = client.get(path, params=following, headers=headers)
    assert next_response.status_code == 200
    assert [row["order_id"] for row in next_response.json()["rows"]] == ["history-order-second"]


def _probe_host(origin: str, endpoint: Path, session: str, mode: str) -> None:
    if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1":
        return
    root = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        ["node", "apps/dsh-plugin/test/testnet-observation-process.ts", origin, str(endpoint), session, mode],
        cwd=root,
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=8,
        check=False,
    )
    frames = re.findall(rb"testnet-observation-process\.ts:\d+:\d+", result.stderr)
    assert result.returncode == 0 and result.stdout == b"built_host_testnet_observation_ok\n", (
        result.returncode,
        frames[:3],
    )


def _check_control(
    database: Path, endpoint: Path, control: Path, origin: str, session: str, client: httpx.Client, observation: str
) -> None:
    action_path = "/api/v1/testnet/entry-control"
    observing = {"Authorization": "Bearer " + observation}
    controller = fetch_capability(control, session, origin, environment="testnet")
    controlling = {"Authorization": "Bearer " + controller}
    if controller == observation:
        raise AssertionError("entry control and observation shared a capability")
    payload = {"environment": "testnet", "session_id": session, "action": "freeze", "request_id": "http-freeze"}
    assert client.post(action_path, json=payload, headers=observing).status_code == 401
    assert client.get("/api/v1/testnet/status", headers=controlling).status_code == 401
    assert client.get("/api/v1/events", headers=controlling).status_code == 401
    assert client.post(action_path, json=payload, headers={**controlling, "Origin": origin}).status_code == 403
    assert client.post(action_path, json={**payload, "session_id": "elsewhere"}, headers=controlling).status_code == 403
    assert client.post(action_path, json={**payload, "action": "open"}, headers=controlling).status_code == 422
    frozen = client.post(action_path, json=payload, headers=controlling)
    assert frozen.status_code == 200
    revision = frozen.json()["applied_revision"]
    assert frozen.json()["entry_mode"] == "freeze" and revision == _state(_control(database, "status"), "freeze")
    assert client.post(action_path, json=payload, headers=controlling).json() == frozen.json()
    assert client.post(action_path, json={**payload, "action": "stop"}, headers=controlling).status_code == 409
    if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1":
        root = Path(__file__).resolve().parents[4]
        result = subprocess.run(
            ["node", "apps/dsh-plugin/test/testnet-control-process.ts", origin, str(endpoint), str(control), session],
            cwd=root,
            env={"PATH": os.environ["PATH"]},
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert result.returncode == 0 and result.stdout == b"built_host_testnet_control_ok\n"
    else:
        stopped = client.post(
            action_path, json={**payload, "request_id": "http-stop", "action": "stop"}, headers=controlling
        )
        assert stopped.status_code == 200
    assert _state(_control(database, "status"), "stop") > revision
    assert client.get("/api/v1/testnet/status", headers=observing).json()["scheduling_allowed"] is False
