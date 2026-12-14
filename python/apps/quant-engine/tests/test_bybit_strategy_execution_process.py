"""Exercise authorized strategy requests through the actual native sandbox owner."""

import json
import os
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
from nautilus_trader.model.events import OrderEvent, OrderFilled
from quant_data.migrations import upgrade_sqlite
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine.bybit_owner_bootstrap import main
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_klines import KLINE_PATH
from quant_execution.bybit_native_node import NativeTestnetRuntime
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from test_bybit_emergency_control import _control, _state
from test_bybit_operator_order import _approval, _create_stream, _instrument, _OrderStrategy
from test_bybit_owner_process import (
    _COLD_START_TIMEOUT_SECONDS,
    _database,
    _drain_until_shutdown,
    _native,
    _process,
    _until,
)
from test_bybit_strategy_plan_process import __file__ as _owner_fixture
from test_bybit_strategy_plan_process import _host_read, _policy, _StrategyTransport
from test_operator_telemetry import active_label, await_metrics, receiver
from test_paper_capability_process import fetch_capability, free_port
from test_research_approval_process import _approve, _approved_policy

_STRATEGY = "/api/v1/testnet/strategy-requests"
_EXECUTION_EVIDENCE = "/api/v1/testnet/strategy-executions"
_ACTIVATE = "/api/v1/strategies/activate"
_ACTIVATIONS = "/api/v1/strategies/activations"
_STATUS = "/api/v1/testnet/status"
_SESSION = "owner-fixture-session"
_FAULT_MARKER = "stop-first-native-transport"
_LOCAL_FILL_MARKER = "sandbox-order-filled"
_REPORT_MARKER = "release-signed-fill"
_HOLD_PLAN = "hold-strategy-plan"


def _grant(**fields: object) -> dict[str, object]:
    return {
        "environment": "testnet",
        "session_id": _SESSION,
        "profile_ref": "fixture-profile",
        "account_ref": "fixture-account",
        "grant_id": "sandbox-strategy-grant",
        "entry_revision": 0,
        "expires_at_ms": time.time_ns() // 1_000_000 + 120_000,
        "symbols": ["BTCUSDT"],
        "max_attempts": 1,
        "risk_policy": _approval()["risk_policy"],
        **fields,
    }


def test_strategy_request_reaches_native_fill_and_recovers_without_a_new_grant(
    venue_storage: tuple[Path | str, Engine],
) -> None:
    database, engine = venue_storage
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bqse-", dir=Path("/tmp").resolve()) as directory:
        observe = Path(directory) / "private" / "observe.sock"
        proposal = observe.with_name("proposal.sock")
        control = observe.with_name("control.sock")
        base_args = (
            "--native-symbol",
            "BTCUSDT",
            "--status-capability-socket",
            str(observe),
            "--status-port",
            str(port),
            "--entry-control-socket",
            str(control),
        )
        with _process(
            database,
            *base_args,
            "--strategy-proposal-socket",
            str(proposal),
            script=str(_owner_fixture),
            extra_frames=(("--strategy-policy-fd", _policy()), ("--strategy-execution-fd", _grant())),
        ) as unapproved:
            output, errors = unapproved.communicate(timeout=_COLD_START_TIMEOUT_SECONDS)
            assert unapproved.returncode == 1 and not output and errors == b"Testnet reconciliation worker failed\n"
        assert not observe.exists() and not proposal.exists()
        with engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM account_sessions")) == 0
        approved_policy = _approved_policy(database)
        with (
            _process(
                database,
                *base_args,
                "--strategy-proposal-socket",
                str(proposal),
                script=str(_owner_fixture),
                extra_frames=(("--strategy-policy-fd", approved_policy), ("--strategy-execution-fd", _grant())),
            ) as owner,
            httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
        ):
            _until(
                owner,
                lambda row: row.get("equity_history_ready") is True and row.get("native_node_state") == "connected",
                timeout=_COLD_START_TIMEOUT_SECONDS,
            )
            with _drain_until_shutdown(owner) as captured:
                with engine.connect() as db:
                    digest = db.scalar(text("SELECT evaluation_digest FROM testnet_strategy_approvals"))
                    assert isinstance(digest, str)
                assert _approve(database, digest, 1).returncode == 1  # The running owner retains its approval view.
                read_headers = _headers(observe, origin)
                submit_headers = _headers(proposal, origin)
                control_headers = _headers(control, origin)
                activation = _exercise_activation(client, read_headers, submit_headers, control_headers, digest)
                _verify_activation_sdk(origin, observe, control)
                with engine.connect() as db:
                    assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 0
                request_id = "sandbox-strategy-request"
                payload = {"request_id": request_id, "symbols": ["BTCUSDT"], "entry_revision": 0}
                assert client.post(_STRATEGY, json=payload, headers=read_headers).status_code == 401
                assert (
                    client.post(_STRATEGY, json=payload | {"quantity": 100}, headers=submit_headers).status_code == 422
                )
                assert (
                    client.post(_STRATEGY, json=payload, headers={**submit_headers, "Origin": origin}).status_code
                    == 403
                )
                host_request = _through_host(origin, observe, proposal)
                if host_request is not None:
                    request_id = host_request
                    payload["request_id"] = request_id
                else:
                    response = client.post(_STRATEGY, json=payload, headers=submit_headers)
                    assert response.status_code == 202 and response.json()["outcome"] == "queued"
                params = {"request_id": request_id}
                settled = _wait_filled(client, params, read_headers)
                assert settled["outcome"] == "handed_off" and settled["cumulative_filled"] == "0.001"
                assert client.get("/api/v1/testnet/strategy-history").status_code == 401
                assert client.get("/api/v1/testnet/strategy-history", headers=submit_headers).status_code == 401
                history = client.get("/api/v1/testnet/strategy-history", headers=read_headers)
                assert history.status_code == 200
                observed = history.json()
                assert client.get("/api/v1/decisions", headers=read_headers).json() == observed
                assert client.get(_EXECUTION_EVIDENCE, params=params, headers=submit_headers).status_code == 401
                assert (
                    client.get(_EXECUTION_EVIDENCE, params={"request_id": "absent"}, headers=read_headers).status_code
                    == 404
                )
                evidence = client.get(_EXECUTION_EVIDENCE, params=params, headers=read_headers)
                assert evidence.status_code == 200
                evidence_data = evidence.json()
                (leg,) = evidence_data["legs"]
                assert evidence_data["source"] == "signed_reconciliation"
                assert leg["command_id"] == settled["command_id"] and leg["evaluation_ref"] == "sha256:" + digest
                assert leg["filled_quantity"] == "0.001" and leg["average_fill_price"] == "10000"
                assert leg["fee_usdt"] == "0.006" and leg["slippage_bps"] == "0.05000025"
                assert observed["strategy_grant_active"] and observed["authorized"] == [
                    {"symbol": "BTCUSDT", "strategy_id": "sma_cross", "version": "0.1.0"}
                ]
                transition = observed["transitions"][0]
                assert transition["receipt"] == settled
                target = transition["initial"]["targets"][0]
                assert "adjustment" not in target
                assert target["symbol"] == "BTCUSDT" and target["strategy"] == {
                    "strategy_id": "sma_cross",
                    "version": "0.1.0",
                }
                assert target["current_exposure"] == 0 and target["target_exposure"] > 0
                replay = client.post(_STRATEGY, json=payload, headers=submit_headers)
                assert replay.status_code == 202 and replay.json() == settled
                assert (
                    client.post(_STRATEGY, json=payload | {"entry_revision": 1}, headers=submit_headers).status_code
                    == 409
                )
                assert (
                    client.post(_STRATEGY, json=payload | {"request_id": "extra"}, headers=submit_headers).status_code
                    == 409
                )
                _state(_control(database, "freeze", "--request-id", "strategy-workflow-freeze"), "freeze")
                assert not client.get("/api/v1/testnet/status", headers=read_headers).json()["strategy_grant_active"]
                assert client.get(_ACTIVATIONS, headers=read_headers).json()["active"] == []
                assert (
                    client.post(
                        _ACTIVATE,
                        json={**activation, "request_id": "after-freeze"},
                        headers=control_headers,
                    ).status_code
                    == 409
                )
            _, diagnostics = captured.result()
            assert owner.returncode == 0 and not diagnostics
        assert not observe.exists() and not proposal.exists() and not control.exists()
        with engine.begin() as db:
            assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 1
            assert db.scalar(text("SELECT count(*) FROM native_strategy_activations")) == 3
            with pytest.raises(IntegrityError, match="strategy activation history is append-only"), db.begin_nested():
                db.execute(text("DELETE FROM native_strategy_activations"))
            stored_plan = db.scalar(text("SELECT plan_json FROM native_strategy_requests"))
            assert isinstance(stored_plan, str)
            assert json.loads(stored_plan)["choices"][0]["strategy_id"] == "sma_cross"
            with pytest.raises(IntegrityError, match="strategy plan is immutable"), db.begin_nested():
                db.execute(text("UPDATE native_strategy_requests SET plan_json='{}'"))
            # Recreate the commit gap between NativeHandoff and finish().
            db.execute(text("UPDATE native_strategy_requests SET outcome='evaluating'"))
        restart_database = database
        if isinstance(database, Path):
            engine.dispose()
            backup = upgrade_sqlite(database)
            recovered_copy = database.with_name("recovered-strategy.sqlite")
            restore_sqlite(backup.backup, recovered_copy, backup.backup_sha256)
            restart_database = recovered_copy
            with closing(sqlite3.connect(recovered_copy)) as recovered_db:
                assert recovered_db.execute(
                    "SELECT request_id, strategy_id FROM native_strategy_activations ORDER BY id"
                ).fetchall() == [
                    ("activate-approved-sma", "sma_cross"),
                    ("restore-automatic", None),
                    ("activate-again", "sma_cross"),
                ]
        with (
            _process(restart_database, *base_args, script=str(_owner_fixture)) as owner,
            httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
        ):
            _until(owner, lambda row: row.get("private_stream_healthy") is True)
            recovered = client.get(_STRATEGY, params=params, headers=_headers(observe, origin)).json()
            assert recovered["command_state"] == "filled" and recovered["command_id"] == settled["command_id"]
            assert recovered["reason"] == "native_receipt_recovered"
            history = client.get("/api/v1/testnet/strategy-history", headers=_headers(observe, origin)).json()
            assert not history["strategy_grant_active"] and history["authorized"] == []
            assert history["transitions"][0]["initial"] == transition["initial"]
            assert history["transitions"][0]["receipt"] == recovered
            assert (
                client.get(_EXECUTION_EVIDENCE, params=params, headers=_headers(observe, origin)).json()
                == evidence_data
            )
            assert client.get(_ACTIVATIONS, headers=_headers(observe, origin)).json()["active"] == []
            assert client.post(_STRATEGY, json=payload, headers=_headers(observe, origin)).status_code == 404
            _stop(owner)


def _exercise_activation(
    client: httpx.Client, observe: dict[str, str], propose: dict[str, str], control: dict[str, str], digest: str
) -> dict[str, object]:
    status = client.get(_STATUS, headers=observe).json()
    strategy = {"strategy_id": "sma_cross", "version": "0.1.0", "evaluation_sha256": digest}
    payload: dict[str, object] = {
        "environment": "testnet",
        "session_id": _SESSION,
        "generation": status["generation"],
        "entry_revision": status["entry_revision"],
        "request_id": "activate-approved-sma",
        "symbol": "BTCUSDT",
        "strategy": strategy,
    }
    for principal in ({}, observe, propose):
        assert client.post(_ACTIVATE, json=payload, headers=principal).status_code == 401
    wrong = payload | {"strategy": {**strategy, "evaluation_sha256": "f" * 64}}
    assert client.post(_ACTIVATE, json=wrong, headers=control).status_code == 409
    activated = client.post(_ACTIVATE, json=payload, headers=control)
    assert activated.status_code == 200
    assert activated.json()["strategy"] == strategy
    assert client.post(_ACTIVATE, json=payload, headers=control).json() == activated.json()
    assert client.get(_ACTIVATIONS, headers=observe).json()["active"] == [activated.json()]
    assert client.post(_ACTIVATE, json=payload | {"strategy": None}, headers=control).status_code == 409
    restored = client.post(
        _ACTIVATE,
        json=payload | {"request_id": "restore-automatic", "strategy": None},
        headers=control,
    )
    assert restored.status_code == 200 and restored.json()["strategy"] is None
    assert client.get(_ACTIVATIONS, headers=observe).json()["active"] == []
    final: dict[str, object] = payload | {"request_id": "activate-again"}
    assert client.post(_ACTIVATE, json=final, headers=control).status_code == 200
    return final


def _verify_activation_sdk(origin: str, observe: Path, control: Path) -> None:
    if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1":
        return
    result = subprocess.run(
        ["node", "apps/dsh-plugin/test/testnet-activation-process.ts", origin, str(observe), str(control), _SESSION],
        cwd=Path(__file__).resolve().parents[4],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0 and result.stdout == b"testnet_activation_sdk_ok\n", result.returncode


def test_native_restart_reconciles_original_fill_without_rearming_execution(tmp_path: Path) -> None:
    database = _database(tmp_path)
    approved_policy = _approved_policy(database)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with (
        tempfile.TemporaryDirectory(prefix="bqnr-", dir=Path("/tmp").resolve()) as directory,
        receiver() as (metrics_port, messages),
    ):
        observe = Path(directory) / "private" / "observe.sock"
        proposal = observe.with_name("proposal.sock")
        with (
            _process(
                database,
                "--native-symbol",
                "BTCUSDT",
                "--status-capability-socket",
                str(observe),
                "--status-port",
                str(port),
                "--strategy-proposal-socket",
                str(proposal),
                "--telemetry-port",
                str(metrics_port),
                script=__file__,
                extra_frames=(
                    ("--strategy-policy-fd", approved_policy),
                    ("--strategy-execution-fd", _grant(max_attempts=2)),
                ),
            ) as owner,
            httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
        ):
            _until(
                owner,
                lambda row: row.get("equity_history_ready") is True and row.get("native_node_state") == "connected",
            )
            before_headers = httpx.Headers(_headers(observe, origin))
            proposal_headers = httpx.Headers(_headers(proposal, origin))
            first = client.get(_STATUS, headers=before_headers).json()
            assert first["strategy_grant_active"] and first["native_restart_count"] == 0
            original = {"request_id": "first-generation", "symbols": ["BTCUSDT"], "entry_revision": 0}
            hold = database.with_name(_HOLD_PLAN)
            hold.touch()
            try:
                assert client.post(_STRATEGY, headers=proposal_headers, json=original).status_code == 202
                exported = await_metrics(
                    messages, lambda values: active_label(values, "strategy.runtime.phase") == "evaluating"
                )
                assert active_label(exported.metrics(), "strategy.runtime.readiness") == "ready"
                assert all(
                    needle not in exported.body for needle in (b"BTCUSDT", _SESSION.encode(), b"first-generation")
                )
            finally:
                hold.unlink()
            params = {"request_id": original["request_id"]}
            local_fill = database.with_name(_LOCAL_FILL_MARKER)
            _until(owner, lambda row: local_fill.exists() and row.get("reconciliation_complete") is False)
            pending = client.get(_STRATEGY, params=params, headers=before_headers).json()
            assert pending["command_state"] == "dispatching"
            database.with_name(_FAULT_MARKER).touch()
            recovered = _until(
                owner,
                lambda row: (
                    row.get("native_restart_count") == 1
                    and row.get("native_node_state") == "connected"
                    and row.get("reconciliation_complete") is False
                ),
            )
            assert any(row.get("state") == "native_recovering" for row in recovered)
            after_headers = httpx.Headers(_headers(observe, origin))
            assert client.get(_STATUS, headers=before_headers).status_code == 401
            status = client.get(_STATUS, headers=after_headers).json()
            assert status["generation"] > first["generation"] and status["protected"]
            assert status["native_restart_count"] == 1 and not status["scheduling_allowed"]
            assert not status["strategy_grant_active"] and not proposal.exists()
            with _drain_until_shutdown(owner) as captured:
                observed = await_metrics(
                    messages, lambda values: active_label(values, "strategy.runtime.readiness") == "observe_only"
                )
                assert active_label(observed.metrics(), "strategy.runtime.phase") == "idle"
                fenced = client.get(_STRATEGY, params=params, headers=after_headers).json()
                assert fenced["command_state"] == "reconciliation_required"
                assert fenced["command_id"] == pending["command_id"]
                database.with_name(_REPORT_MARKER).touch()
                filled = _wait_filled(client, params, after_headers)
                assert filled["command_id"] == pending["command_id"] and filled["cumulative_filled"] == "0.001"
                assert (
                    client.post(
                        _STRATEGY, headers=proposal_headers, json=original | {"request_id": "second-generation"}
                    ).status_code
                    == 404
                )
                _host_read(origin, observe, "recovered")
            assert owner.returncode == 0 and not captured.result()[1]
            final = await_metrics(
                messages, lambda values: active_label(values, "strategy.runtime.readiness") == "stopped"
            )
            assert active_label(final.metrics(), "strategy.runtime.phase") == "unavailable"
        assert not observe.exists() and not proposal.exists()
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT count(*) FROM execution_commands").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM native_strategy_requests").fetchone() == (1,)


def _headers(endpoint: Path, origin: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + fetch_capability(endpoint, _SESSION, origin, environment="testnet")}


def _wait_filled(client: httpx.Client, params: dict[str, str], headers: dict[str, str] | httpx.Headers):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        receipt = client.get(_STRATEGY, params=params, headers=headers).json()
        if receipt.get("command_state") == "filled" and receipt.get("outcome") == "handed_off":
            return receipt
        assert receipt.get("outcome") not in {"refused", "risk_rejected", "interrupted"}, receipt
        time.sleep(0.05)
    raise AssertionError("native strategy command did not settle")


def _through_host(origin: str, observe: Path, proposal: Path) -> str | None:
    if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1":
        return None
    result = subprocess.run(
        [
            "node",
            "apps/dsh-plugin/test/testnet-strategy-execution-process.ts",
            origin,
            str(observe),
            str(proposal),
            _SESSION,
        ],
        cwd=Path(__file__).resolve().parents[4],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout.decode().strip()


def _stop(owner: subprocess.Popen[bytes]) -> None:
    owner.send_signal(signal.SIGTERM)
    _, errors = owner.communicate(timeout=8)
    assert owner.returncode == 0 and not errors


if __name__ == "__main__":
    directory = Path(sys.argv[sys.argv.index("--database") + 1]).parent
    constructions = 0

    class _RecoveryStrategy(_OrderStrategy):
        def on_order_event(self, event: OrderEvent) -> None:
            super().on_order_event(event)
            if isinstance(event, OrderFilled):
                (directory / _LOCAL_FILL_MARKER).touch()

    class _RecoveryTransport(_StrategyTransport):
        def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
            if url.endswith(KLINE_PATH):
                deadline = time.monotonic() + 14
                while (directory / _HOLD_PLAN).exists():
                    if time.monotonic() >= deadline:
                        raise TimeoutError("fixture did not release strategy plan")
                    time.sleep(0.01)
            body = super().get(url, query, headers, timeout_seconds)
            lookup = "orderLinkId=" in query or "orderId=" in query
            if lookup and not (directory / _REPORT_MARKER).exists():
                return b'{"retCode":0,"result":{"category":"linear","list":[]}}'
            return body

    def _runtime(
        binding: BybitAccountBinding, credentials: BybitCredentialMaterial, symbols: tuple[str, ...]
    ) -> NativeTestnetRuntime:
        global constructions
        constructions += 1
        first = constructions == 1
        return _native(
            binding,
            credentials,
            symbols,
            strategy_factory=_RecoveryStrategy,
            instrument=_instrument(),
            transport_lost=lambda: first and (directory / _FAULT_MARKER).exists(),
        )

    def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
        return BybitReadOnlyProvider(resolver, _RecoveryTransport())

    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_runtime)
