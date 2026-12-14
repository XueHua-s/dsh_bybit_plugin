"""Exercise the trusted launcher, scoped IPC and approved native IOC in isolation."""

import hashlib
import json
import os
import pty
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import httpx
import pytest
from quant_engine.bybit_mainnet_policy import MainnetControlPolicy, validate_owner_policy
from quant_engine.bybit_mainnet_status import MainnetObservationBinding
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_admission import _policy
from test_bybit_mainnet_owner import _ACCOUNT, _LOSE_LEASE_AFTER_PREPARE, _SESSION, _complete, _owner, _stop
from test_bybit_mainnet_preflight import _PROFILE
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _until
from test_paper_capability_process import fetch_capability, free_port, process_environment

_BASE = "/api/v1/mainnet"
_ROOT = Path(__file__).resolve().parents[4]


def _launcher_policy() -> dict[str, object]:
    policy = {
        key: str(value) if isinstance(value, Decimal) else value
        for key, value in asdict(_policy()).items()
        if key not in {"environment", "account_id"}
    }
    return {
        "environment": "mainnet",
        "session_id": _SESSION,
        "account_ref": _ACCOUNT,
        "profile_ref": _PROFILE.profile_ref,
        "symbols": ["BTCUSDT"],
        "expires_at_ms": time.time_ns() // 1_000_000 + 120_000,
        "max_duration_seconds": 60,
        "minimum_available_margin_usdt": "2",
        "max_order_notional_usdt": "15",
        "max_total_notional_usdt": "20",
        "risk_policy": policy,
    }


def _probe(origin: str, sockets: tuple[Path, Path, Path], operation: str) -> None:
    result = subprocess.run(
        [
            "node",
            "apps/dsh-plugin/test/mainnet-control-process.ts",
            origin,
            str(sockets[0]),
            str(sockets[1]),
            _SESSION,
            operation,
        ],
        cwd=_ROOT,
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=12,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stdout == f"built_host_mainnet_{operation}_ok\n".encode()


def _eventually(check: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("Mainnet control did not converge")


def _order_cli(
    origin: str, socket: Path, request_id: str, *terms: str, confirmation: str | None = None
) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        "-I",
        "-m",
        "quant_engine.bybit_mainnet_order_cli",
        "submit" if terms else "receipt",
        "--origin",
        origin,
        "--order-socket",
        str(socket),
        "--session",
        _SESSION,
        "--request-id",
        request_id,
        *terms,
    ]
    if confirmation is None:
        return subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            env=process_environment(),
            timeout=12,
            capture_output=True,
            text=True,
            check=False,
        )
    master, terminal = pty.openpty()
    try:
        os.write(master, (confirmation + "\n").encode())
        return subprocess.run(
            command, stdin=terminal, env=process_environment(), timeout=12, capture_output=True, text=True, check=False
        )
    finally:
        os.close(terminal)
        os.close(master)


def test_manual_approval_denies_scope_and_capability_drift(tmp_path: Path) -> None:
    observed = ("BTCUSDT", "ETHUSDT")
    selected = ("BTCUSDT",)
    binding = MainnetObservationBinding(tmp_path / "status", 8768, tmp_path / "control")
    policy = MainnetControlPolicy.parse(
        json.dumps(_launcher_policy()).encode(),
        session_id=_SESSION,
        account_ref=_ACCOUNT,
        profile_ref=_PROFILE.profile_ref,
        symbols=selected,
    )
    validate_owner_policy(_ACCOUNT, observed, binding, policy, selected)
    for selection in (None, (), selected * 2, observed, ("ETHUSDT",)):
        with pytest.raises(ValueError):
            validate_owner_policy(_ACCOUNT, observed, binding, policy, selection)
    with pytest.raises(ValueError):
        validate_owner_policy(_ACCOUNT, ("ETHUSDT",), binding, policy, selected)
    with pytest.raises(ValueError):
        validate_owner_policy(_ACCOUNT, observed, binding, None, selected)
    for invalid in (
        None,
        replace(binding, control_socket=None),
        replace(binding, order_socket=tmp_path / "order"),
        replace(binding, proposal_socket=tmp_path / "proposal"),
    ):
        with pytest.raises(ValueError):
            validate_owner_policy(_ACCOUNT, observed, invalid, policy, selected)
    roster = (("BTCUSDT", "fixture", "1.0.0", "0" * 64),)
    for limits in (replace(policy.limits, symbols=observed), replace(policy.limits, strategy_roster=roster)):
        with pytest.raises(ValueError):
            validate_owner_policy(_ACCOUNT, observed, binding, replace(policy, limits=limits), selected)


def test_manual_preview_retains_observation_scope_and_rolls_back(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    database, engine = venue_storage
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bqmanual-", dir=Path("/tmp").resolve()) as directory:
        private = Path(directory) / "private"
        status, control = private / "status.sock", private / "control.sock"
        (tmp_path / "position-exit-fixture").touch()
        # The authenticated fixture holds BTC. An ETH-only review must see that exposure.
        for symbol in (None, "ETHUSDT", "BTCUSDT", None):
            args = ("--symbol", "ETHUSDT")
            policy = None
            if symbol:
                args += ("--manual-approval-symbol", symbol, "--control-capability-socket", str(control))
                policy = {**_launcher_policy(), "symbols": [symbol]}
            with (
                _owner(database, flags=tmp_path, status=(status, port), policy=policy, scope_args=args) as process,
                httpx.Client(base_url=origin, timeout=3, trust_env=False) as client,
            ):
                _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
                observe = fetch_capability(status, _SESSION, origin, environment="mainnet")
                headers = {"Authorization": "Bearer " + observe}
                if symbol:
                    book = client.get(f"{_BASE}/book", headers=headers).json()
                    assert [position["symbol"] for position in book["positions"]] == ["BTCUSDT"]
                    principal = fetch_capability(control, _SESSION, origin, environment="mainnet")
                    body = {
                        "environment": "mainnet",
                        "session_id": _SESSION,
                        "request_id": "manual-" + symbol.lower(),
                        "duration_seconds": 40,
                    }
                    path = f"{_BASE}/activation/prepare"
                    assert client.post(path, headers=headers, json=body).status_code == 401
                    response = client.post(path, headers={"Authorization": "Bearer " + principal}, json=body)
                    if symbol == "ETHUSDT":
                        assert response.status_code == 409
                    else:
                        assert response.status_code == 200 and response.json()["symbols"] == [symbol]
                else:
                    assert not control.exists()
                current = client.get(f"{_BASE}/status", headers=headers).json()
                assert _complete(current) and current["authorized_until_ms"] is None
                assert current["native_state"] == ("protected" if symbol else "disabled")
                _stop(process)
            assert not status.exists() and not control.exists()
    with engine.connect() as db:
        events = db.execute(text("SELECT kind FROM mainnet_authorization_events")).scalars().all()
        assert events.count("invalidate") >= 1
        assert [kind for kind in events if kind != "invalidate"] == ["prepare"]
        assert db.execute(text("SELECT COUNT(*) FROM execution_commands")).scalar_one() == 0
        assert db.execute(text("SELECT COUNT(*) FROM account_sessions")).scalar_one() == 1


def test_mainnet_control_activation_order_revoke_and_restart(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    database, engine = venue_storage
    use_host = os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1"
    with tempfile.TemporaryDirectory(prefix="bqmc-", dir=Path("/tmp").resolve()) as directory:
        root = Path(directory) / "private"
        sockets = (root / "status.sock", root / "control.sock", root / "order.sock")
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        scope = {"environment": "mainnet", "session_id": _SESSION}
        prepare = {**scope, "request_id": "operator-prepare", "duration_seconds": 40}
        order = {
            **scope,
            "request_id": "operator-sandbox-order",
            "symbol": "BTCUSDT",
            "side": "buy",
            "quantity": "0.001",
            "limit_price": "10000",
        }
        with (
            _owner(
                database,
                flags=tmp_path,
                status=(sockets[0], port),
                control=(sockets[1], sockets[2], _launcher_policy()),
            ) as process,
            httpx.Client(base_url=origin, timeout=3, trust_env=False) as client,
        ):
            _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            headers = [
                {"Authorization": "Bearer " + fetch_capability(path, _SESSION, origin, environment="mainnet")}
                for path in sockets
            ]
            observe, control, dispatch = headers

            def post(endpoint: str, body: object, principal: dict[str, str]) -> httpx.Response:
                return client.post(f"{_BASE}/{endpoint}", json=body, headers=principal)

            def status() -> dict[str, object]:
                response = client.get(f"{_BASE}/status", headers=observe)
                assert response.status_code == 200
                return cast(dict[str, object], response.json())

            assert status()["native_state"] == "protected"
            assert post("activation/prepare", prepare, observe).status_code == 401
            assert post("activation/prepare", prepare, dispatch).status_code == 401
            assert post("orders", order, control).status_code == 401
            assert post("orders", order, dispatch).status_code == 409
            lookup = f"{_BASE}/orders/by-request"
            query = {"request_id": order["request_id"]}
            assert client.get(lookup, params=query, headers=control).status_code == 401
            assert client.get(lookup, params=query, headers=dispatch).status_code == 404
            assert post("activation/prepare", prepare, {**control, "Origin": origin}).status_code == 403
            assert post("activation/prepare", prepare, {"Host": "wrong.local/invalid"}).status_code == 403
            assert post("activation/prepare", {**prepare, "session_id": "other-session"}, control).status_code == 403
            invalid_response = post("activation/prepare", {**prepare, "untrusted_input": "never-echo-input"}, control)
            assert invalid_response.status_code == 422 and invalid_response.json() == {"detail": "invalid_request"}
            assert post("activation/prepare", {**prepare, "duration_seconds": 61}, control).status_code == 422
            assert client.post(f"{_BASE}/activation/prepare", content=" " * 4097, headers=control).status_code == 422

            if use_host:
                _probe(origin, sockets, "enable")
                # Same prepared intent and one-time proof as the successful fixture call.
                request_id = "dsh-enable-" + hashlib.sha256(b"mainnet fixture approved").hexdigest()
                prepare.update({"request_id": request_id, "duration_seconds": 40})
            preview = post("activation/prepare", prepare, control)
            assert preview.status_code == 200
            facts = preview.json()
            assert facts["account_ref"] == _ACCOUNT and facts["symbols"] == ["BTCUSDT"]
            digest = facts["preview_digest"]
            confirm = {
                **scope,
                "request_id": prepare["request_id"],
                "preview_digest": digest,
                "approval_ref": hashlib.sha256((str(prepare["request_id"]) + digest).encode()).hexdigest(),
            }
            assert post("activation/confirm", {**confirm, "preview_digest": "0" * 64}, control).status_code == 409
            authorize_live = "/api/v1/trading/authorize-live"
            assert client.post(authorize_live, json=confirm).status_code == 401
            assert client.post(authorize_live, json=confirm, headers=observe).status_code == 401
            assert client.post(authorize_live, json=confirm, headers=dispatch).status_code == 401
            assert client.post(authorize_live, json=confirm, headers={**control, "Origin": origin}).status_code == 403
            unprepared = {**confirm, "request_id": "unprepared-approval"}
            assert client.post(authorize_live, json=unprepared, headers=control).status_code == 409
            grant = client.post(authorize_live, json=confirm, headers=control)
            assert grant.status_code == 200
            assert post("activation/confirm", confirm, control).json() == grant.json()
            _eventually(lambda: status()["order_submission_allowed"] is True)
            book = client.get(f"{_BASE}/book", headers=observe).json()
            assert book["protected"] is False and book["reconciliation_complete"] is True
            request_id = order["request_id"]
            terms = ("--symbol", "BTCUSDT", "--side", "buy", "--quantity", "0.001", "--limit-price", "10000")
            unattended = _order_cli(origin, sockets[2], request_id, *terms)
            assert unattended.returncode == 2 and "interactive terminal" in unattended.stderr
            declined = _order_cli(origin, sockets[2], request_id, *terms, confirmation="cancel")
            assert declined.returncode == 1 and "cancelled locally" in declined.stderr
            assert client.get(lookup, params=query, headers=dispatch).status_code == 404
            accepted = _order_cli(origin, sockets[2], request_id, *terms, confirmation=f"SUBMIT {request_id}")
            assert accepted.returncode == 0, accepted.stderr
            assert "BUY 0.001 BTCUSDT at 10000 USDT" in accepted.stdout
            outcome = json.loads(accepted.stdout.splitlines()[-1])
            assert outcome["outcome"] == "handed_off"
            order_id = outcome["client_order_id"]
            _eventually(
                lambda: client.get(lookup, params=query, headers=dispatch).json().get("command_state") == "filled"
            )
            settled = client.get(lookup, params=query, headers=dispatch).json()
            assert settled["filled_quantity"] == "0.001" and settled["client_order_id"] == order_id

            if use_host:
                _probe(origin, sockets, "stop")
            else:
                stop = post("activation/stop", {**scope, "request_id": "operator-stop"}, control)
                assert stop.status_code == 200
            assert status()["order_submission_allowed"] is False
            _eventually(lambda: status()["native_state"] == "protected")
            risk = client.get(f"{_BASE}/risk", headers=observe).json()
            assert risk["environment"] == "mainnet" and risk["limits"]["max_account_exposure_usdt"] == "20"
            assert risk["limits"]["max_leverage"] == str(_policy().max_leverage)
            assert any(event["kind"] == "authorization" and event["code"] == "grant" for event in risk["events"])
            assert risk["protected"] is True
            assert post("orders", {**order, "request_id": "blocked-after-stop"}, dispatch).status_code == 409
            assert post("activation/confirm", confirm, control).status_code == 409
            assert client.post(authorize_live, json=confirm, headers=control).status_code == 409
            assert status()["order_submission_allowed"] is False
            replay = post("orders", order, dispatch).json()
            assert replay["outcome"] == "existing" and replay["client_order_id"] == order_id
            _stop(process)

        assert all(not path.exists() for path in sockets)
        with (
            _owner(
                database,
                flags=tmp_path,
                status=(sockets[0], port),
                control=(sockets[1], sockets[2], _launcher_policy()),
            ) as process,
            httpx.Client(base_url=origin, timeout=3, trust_env=False) as restarted,
        ):
            _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            assert restarted.get(f"{_BASE}/status", headers=observe).status_code == 401
            new_control = fetch_capability(sockets[1], _SESSION, origin, environment="mainnet")
            previous_proof = restarted.post(
                f"{_BASE}/activation/confirm", json=confirm, headers={"Authorization": "Bearer " + new_control}
            )
            assert previous_proof.status_code == 409
            _until(process, _complete)
            recovered = _order_cli(origin, sockets[2], order["request_id"])
            assert recovered.returncode == 0, recovered.stderr
            recovered_order = json.loads(recovered.stdout)
            assert recovered_order["client_order_id"] == order_id
            assert recovered_order["command_state"] == "filled" and recovered_order["filled_quantity"] == "0.001"
            _stop(process)

    with engine.connect() as db:
        assert db.execute(text("SELECT COUNT(*) FROM execution_commands")).fetchone() == (1,)
        assert db.execute(text("SELECT COUNT(*) FROM mainnet_authorization_events WHERE kind='grant'")).fetchone() == (
            1,
        )


@pytest.mark.parametrize("venue_storage", ["postgres"], indirect=True)
def test_mainnet_lease_loss_after_prepare_retires_unsent_claim(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    database, engine = venue_storage
    assert isinstance(database, str)
    (tmp_path / _LOSE_LEASE_AFTER_PREPARE).touch()
    alias = f"{database}-alias"
    competitor_flags = tmp_path / "competing-owner"
    competitor_flags.mkdir()
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    scope = {"environment": "mainnet", "session_id": _SESSION}
    order = {
        **scope,
        "request_id": "before-owner-loss",
        "symbol": "BTCUSDT",
        "side": "buy",
        "quantity": "0.001",
        "limit_price": "10000",
    }
    with tempfile.TemporaryDirectory(prefix="bqmc-", dir=Path("/tmp").resolve()) as directory:
        root = Path(directory) / "private"
        status, control, dispatch = (root / name for name in ("status.sock", "control.sock", "order.sock"))

        def headers(path: Path) -> dict[str, str]:
            return {"Authorization": "Bearer " + fetch_capability(path, _SESSION, origin, environment="mainnet")}

        with (
            _owner(
                database, status=(status, port), control=(control, dispatch, _launcher_policy()), flags=tmp_path
            ) as running,
            httpx.Client(base_url=origin, timeout=5, trust_env=False) as client,
        ):
            _until(running, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            with _owner(alias, "competing-alias", flags=competitor_flags) as competing:
                out, err = competing.communicate(timeout=_COLD_START_TIMEOUT_SECONDS)
                assert competing.returncode == 1 and not out and err == b"Mainnet reconciliation worker failed\n"
            request = {**scope, "request_id": "lease-loss-prepare"}
            draft = client.post(
                f"{_BASE}/activation/prepare", json={**request, "duration_seconds": 40}, headers=headers(control)
            )
            assert draft.status_code == 200
            digest = draft.json()["preview_digest"]
            proof = {**request, "preview_digest": digest, "approval_ref": hashlib.sha256(digest.encode()).hexdigest()}
            assert client.post(f"{_BASE}/activation/confirm", json=proof, headers=headers(control)).status_code == 200
            status_headers = headers(status)
            _eventually(
                lambda: client.get(f"{_BASE}/status", headers=status_headers).json()["order_submission_allowed"]
            )
            try:
                receipt = client.post(f"{_BASE}/orders", json=order, headers=headers(dispatch))
                assert receipt.status_code == 200 and receipt.json()["outcome"] == "refused"
            except httpx.TransportError:
                # Protected teardown may close HTTP before the committed reply is delivered.
                pass
            out, err = running.communicate(timeout=_COLD_START_TIMEOUT_SECONDS)
            assert running.returncode == 1 and err == b"Mainnet reconciliation worker failed\n"
            assert any(
                row.get("state") == "ownership_lost" and row["protected"] for row in map(json.loads, out.splitlines())
            )
        assert all(not path.exists() for path in (status, control, dispatch))
        with engine.connect() as db:
            identity, state = db.execute(text("SELECT native_client_order_id, state FROM execution_commands")).one()
            assert state == "cancelled"
            assert (
                db.scalars(text("SELECT event_id FROM command_events ORDER BY id")).all()[-1]
                == "internal:mainnet-not-sent"
            )
            assert db.scalar(text("SELECT count(*) FROM command_events WHERE event_id='internal:native-handoff'")) == 0
        with (
            _owner(
                alias, status=(status, port), control=(control, dispatch, _launcher_policy()), flags=tmp_path
            ) as successor,
            httpx.Client(base_url=origin, timeout=5, trust_env=False) as client,
        ):
            _until(successor, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            lookup = client.get(
                f"{_BASE}/orders/by-request", params={"request_id": order["request_id"]}, headers=headers(dispatch)
            )
            assert lookup.status_code == 200
            assert (lookup.json()["client_order_id"], lookup.json()["command_state"]) == (identity, "cancelled")
            assert client.post(f"{_BASE}/activation/confirm", json=proof, headers=headers(control)).status_code == 409
            _stop(successor)
