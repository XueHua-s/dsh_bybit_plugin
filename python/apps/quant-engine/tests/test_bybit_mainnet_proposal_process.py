"""Exercise the autonomous proposal API with a separate owner and a Nautilus sandbox."""

import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import tempfile
import time
from contextlib import closing
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_admission import _policy
from test_bybit_mainnet_control_process import _BASE, _eventually, _launcher_policy
from test_bybit_mainnet_owner import (
    _ACCOUNT,
    _SESSION,
    COMMITTED_RECONCILIATION,
    PAUSE_RECONCILIATION,
    _complete,
    _database,
    _owner,
    _stop,
)
from test_bybit_mainnet_preflight import _PROFILE
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _until
from test_paper_capability_process import fetch_capability, free_port


@pytest.mark.parametrize("revision", ["0031_native_protection_history", "0034_mainnet_proposal_abandoned"])
def test_mainnet_owner_requires_strategy_audit_migration_before_startup(tmp_path: Path, revision: str) -> None:
    database = tmp_path / "mainnet-before-strategy-audit.sqlite"
    from alembic import command
    from alembic.config import Config

    config = Config(str(Path(__file__).resolve().parents[4] / "python" / "packages" / "quant-data" / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")
    command.upgrade(config, revision)

    with _owner(database) as process:
        output, errors = process.communicate(timeout=_COLD_START_TIMEOUT_SECONDS)
        assert process.returncode == 1 and not output
        assert errors == b"Mainnet reconciliation worker failed\n"

    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (revision,)


def test_mainnet_strategy_proposal_capability_is_authenticated_and_protected(tmp_path: Path) -> None:
    database = tmp_path / "mainnet-strategy-proposal.sqlite"
    _database(database)
    with tempfile.TemporaryDirectory(prefix="bqmn-proposal-", dir=Path("/tmp").resolve()) as directory:
        root = Path(directory) / "private"
        observation = root / "observe.sock"
        proposal = root / "proposal.sock"
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        risk_policy = {
            key: str(value) if isinstance(value, Decimal) else value
            for key, value in asdict(_policy()).items()
            if key not in {"environment", "account_id"}
        }
        policy = {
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
            "risk_policy": risk_policy,
            "strategy_roster": [
                {
                    "symbol": "BTCUSDT",
                    "strategy_id": "sma_cross",
                    "version": "1.0.0",
                    "evidence_digest": "a" * 64,
                }
            ],
        }
        with (
            _owner(database, status=(observation, port), proposal=proposal, policy=policy) as process,
            httpx.Client(base_url=origin, timeout=3, trust_env=False) as client,
        ):
            _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            assert client.get("/api/v1/mainnet/strategy-requests/plan").status_code == 401
            token = fetch_capability(proposal, _SESSION, origin, environment="mainnet")
            headers = {"Authorization": "Bearer " + token}
            plan_response = client.get("/api/v1/mainnet/strategy-requests/plan", headers=headers)
            assert plan_response.status_code == 200
            plan = plan_response.json()
            assert plan["grant_active"] is False
            assert plan["choices"] == [
                {
                    "symbol": "BTCUSDT",
                    "strategy_id": "sma_cross",
                    "strategy_version": "1.0.0",
                    "evidence_digest": "a" * 64,
                }
            ]
            request = {
                "environment": "mainnet",
                "session_id": _SESSION,
                "request_id": "proposal-before-grant",
                "grant_digest": "a" * 64,
                "cycle_id": "cycle-before-grant",
                "symbol": "BTCUSDT",
                "strategy_id": "sma_cross",
                "strategy_version": "1.0.0",
                "evidence_digest": "a" * 64,
                "target_exposure": "0.1",
                "generation": plan["generation"],
                "reconciliation_revision": plan["reconciliation_revision"],
            }
            refused = client.post("/api/v1/mainnet/strategy-requests", headers=headers, json=request)
            assert refused.status_code == 409
            assert (
                client.get(
                    "/api/v1/mainnet/strategy-requests", headers=headers, params={"request_id": request["request_id"]}
                ).status_code
                == 404
            )
            _stop(process)
        assert not observation.exists() and not proposal.exists()


@pytest.mark.parametrize(
    ("scenario", "target", "state", "filled"),
    [
        ("entry", "0.5", "filled", "0.001"),
        ("reduce", "0.4", "filled", "0.001"),
        ("flatten", "0", "filled", "0.002"),
        ("partial", "0", "cancelled", "0.001"),
    ],
)
def test_proposal_reconciles_single_native_handoff_across_restart(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine], scenario: str, target: str, state: str, filled: str
) -> None:
    database, engine = venue_storage
    policy = _launcher_policy() | {"max_order_notional_usdt": "25", "max_total_notional_usdt": "30"}
    # The built Host probe can take over a minute to start on contended CI runners.
    # Keep its synthetic grant alive for the entire process test.
    policy["expires_at_ms"] = time.time_ns() // 1_000_000 + 900_000
    policy["max_duration_seconds"] = 600
    if scenario != "entry":
        (tmp_path / "position-exit-fixture").touch()
    if scenario == "partial":
        (tmp_path / "position-exit-partial-ioc").touch()
    policy["strategy_roster"] = [
        {"symbol": "BTCUSDT", "strategy_id": "sma_cross", "version": "1.0.0", "evidence_digest": "a" * 64}
    ]
    with tempfile.TemporaryDirectory(prefix="bqmp-", dir=Path("/tmp").resolve()) as directory:
        root = Path(directory) / "private"
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        observe, control, order, propose = (root / name for name in ("observe", "control", "orders", "proposal"))

        def headers(path: Path) -> dict[str, str]:
            return {"Authorization": "Bearer " + fetch_capability(path, _SESSION, origin, environment="mainnet")}

        def launch():
            return _owner(
                database, flags=tmp_path, status=(observe, port), control=(control, order, policy), proposal=propose
            )

        def probe(mode: str, request_id: str = "") -> str:
            result = subprocess.run(
                [
                    "node",
                    "apps/dsh-plugin/test/mainnet-proposal-process.ts",
                    origin,
                    str(observe),
                    str(propose),
                    _SESSION,
                    mode,
                    request_id,
                ],
                cwd=Path(__file__).resolve().parents[4],
                env={"PATH": os.environ["PATH"]},
                check=False,
                timeout=60,
                capture_output=True,
                text=True,
            )
            assert result.returncode == (-signal.SIGKILL if mode == "interrupt" else 0), result.stderr
            return result.stdout

        use_host = scenario == "entry" and os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1"
        scope = {"environment": "mainnet", "session_id": _SESSION}
        endpoint = f"{_BASE}/strategy-requests"
        abandon = f"{endpoint}/abandon-missing"
        query = {"request_id": "cycle-sandbox"}
        abandoned_request: dict[str, str] | None = None
        with launch() as process, httpx.Client(base_url=origin, timeout=3, trust_env=False) as client:
            _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            admin, reader, proposer = headers(control), headers(observe), headers(propose)
            grant_request = {**scope, "request_id": "user-grant"}
            draft = client.post(
                f"{_BASE}/activation/prepare", json={**grant_request, "duration_seconds": 600}, headers=admin
            )
            draft.raise_for_status()
            digest = draft.json()["preview_digest"]
            grant = client.post(
                f"{_BASE}/activation/confirm",
                headers=admin,
                json={
                    **grant_request,
                    "preview_digest": digest,
                    "approval_ref": hashlib.sha256(digest.encode()).hexdigest(),
                },
            )
            grant.raise_for_status()
            _eventually(lambda: client.get(f"{_BASE}/status", headers=reader).json()["order_submission_allowed"])
            plan = client.get(endpoint + "/plan", headers=proposer).json()
            request = {
                **scope,
                **query,
                "cycle_id": "cycle-sandbox",
                "target_exposure": target,
                "grant_digest": plan["grant_digest"],
                **plan["choices"][0],
                "generation": plan["generation"],
                "reconciliation_revision": plan["reconciliation_revision"],
            }
            assert draft.json()["strategy_roster"] == plan["choices"]
            assert plan["grant_digest"] == digest
            assert (
                client.post(endpoint, headers=proposer, json={**request, "grant_digest": "0" * 64}).status_code == 409
            )
            if scenario == "entry":
                pause = tmp_path / PAUSE_RECONCILIATION
                pause.touch()
                try:
                    _eventually((tmp_path / COMMITTED_RECONCILIATION).exists)
                    status = client.get(f"{_BASE}/status", headers=reader).json()
                    assert status["reconciliation_revision"] > plan["reconciliation_revision"]
                    assert status["reconciliation_complete"] and status["order_submission_allowed"]
                finally:
                    pause.unlink()
            if use_host:
                interrupted = json.loads(probe("interrupt"))
                missing = {"request_id": interrupted["request_id"]}
                abandoned_request = {**scope, **missing}
                assert client.get(endpoint, headers=proposer, params=missing).status_code == 404
                assert client.post(abandon, json=abandoned_request).status_code == 401
                wrong_capability = client.post(abandon, headers=reader, json=abandoned_request)
                assert wrong_capability.status_code == 401
                wrong_session = client.post(
                    abandon, headers=proposer, json={**abandoned_request, "session_id": "another-session"}
                )
                assert wrong_session.status_code == 403
                assert probe("recover-missing", interrupted["request_id"]) == "recovered"
                late = client.post(endpoint, headers=proposer, json=interrupted)
                assert late.status_code == 409
                assert client.get(endpoint, headers=proposer, params=missing).status_code == 404
                request = json.loads(probe("submit"))
                query = {"request_id": request["request_id"]}
            else:
                submission = client.post(endpoint, headers=proposer, json=request)
                assert submission.status_code == 202, submission.text
            existing = client.post(abandon, headers=proposer, json={**scope, **query})
            assert existing.status_code == 409

            def settled() -> bool:
                receipt = client.get(endpoint, headers=proposer, params=query).json()
                assert receipt["outcome"] != "refused", receipt["reason"]
                return receipt["leg"]["command_state"] == state

            _eventually(settled)
            receipt = client.get(endpoint, headers=proposer, params=query).json()
            assert Decimal(receipt["leg"]["filled_quantity"]) == Decimal(filled)
            activity_response = client.get(
                f"{_BASE}/status", headers=reader, params={"include_strategy_activity": "true"}
            )
            activity_response.raise_for_status()
            activity = activity_response.json()["strategy_activity"]
            assert activity["queue_depth"] == 0
            assert activity["risk_vetoes"] == 0
            latest = activity["latest"]
            assert latest["strategy_id"] == "sma_cross" and latest["strategy_version"] == "1.0.0"
            assert latest["command_state"] == state and latest["age_ms"] >= 0
            _stop(process)
        with launch() as process, httpx.Client(base_url=origin, timeout=3, trust_env=False) as client:
            _until(process, _complete, timeout=_COLD_START_TIMEOUT_SECONDS)
            proposer = headers(propose)
            if use_host:
                assert probe("recover", query["request_id"]) == "recovered"
                assert abandoned_request is not None
                replayed = client.post(abandon, headers=proposer, json=abandoned_request)
                assert replayed.json() == {**abandoned_request, "outcome": "abandoned"}
            assert client.get(endpoint, headers=proposer, params=query).json() == receipt
            assert client.post(endpoint, headers=proposer, json=request).json() == receipt
            assert (
                client.post(endpoint, headers=proposer, json={**request, "target_exposure": "-0.1"}).status_code == 409
            )
            _stop(process)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM execution_commands")) == 1
            if abandoned_request is not None:
                assert connection.execute(
                    text("SELECT request_id FROM mainnet_strategy_abandonments")
                ).scalars().all() == [abandoned_request["request_id"]]
            assert (
                connection.scalar(text("SELECT count(*) FROM command_events WHERE event_id='internal:native-handoff'"))
                == 1
            )
