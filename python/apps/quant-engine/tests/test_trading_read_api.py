"""Check the versioned observation API against durable and live owner boundaries."""

import asyncio
import json
import os
import subprocess
from collections.abc import AsyncIterator
from pathlib import Path
from time import time_ns

import httpx
from fastapi.testclient import TestClient
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_events import NativeEventEvidence
from quant_data.reconciliation_store import ReconciliationEvidence, ReconciliationStore
from quant_engine.bybit_session import BybitAccountSession
from quant_engine.bybit_status_api import TestnetStatus as OwnerStatus
from quant_engine.bybit_status_api import create_testnet_status_app
from quant_engine.local_http_server import LoopbackCapabilityServer
from quant_engine.paper_admission import PaperAdmission
from quant_engine.paper_api import create_paper_app
from quant_engine.paper_config import Capability
from quant_engine.trading_observation import testnet_book as read_testnet_book
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from test_admission import config_at, proposal, settled
from test_paper_capability_process import free_port

_TOKEN = b"test-trading-read-observer-capability"
_SESSION = "event-session"
_STATUS = "/api/v1/bybit/status"
_EVENTS = "/api/v1/events"
_HEADERS = {"Authorization": "Bearer " + _TOKEN.decode()}


def test_paper_reads_replay_the_filled_command_across_restart(tmp_path: Path) -> None:
    config = config_at(tmp_path)
    principal = Capability(_TOKEN, config.session_id, frozenset({"observe"}))
    service = PaperAdmission(config)
    with TestClient(create_paper_app(config, principal, service=service)) as client:
        assert client.get(_STATUS).status_code == 401
        assert client.get(_EVENTS, params={"after": "invalid"}).status_code == 401
        assert client.get(_EVENTS, headers={**_HEADERS, "Origin": "http://unknown"}).status_code == 403
        assert client.get(_EVENTS, headers=_HEADERS).json()["next_cursor"] == "0"
        health = client.get(_STATUS, headers=_HEADERS).json()
        assert health["environment"] == "internal_paper" and health["private_stream_healthy"] is None
        response = client.get("/api/v1/account", headers=_HEADERS)
        assert response.headers["cache-control"] == "no-store"
        account = response.json()
        assert account["scope"]["source"] == "paper_durable"
        assert account["balances"]["equity_usdt"] is None
        assert client.get("/api/v1/orders", headers=_HEADERS).json()["orders"] == []

        assert client.portal is not None and client.portal.call(service.start).ready
        order = client.portal.call(service.submit, proposal("journal-fill"))
        assert client.portal.call(settled, service, order.id).state.value == "filled"
        page = client.get(_EVENTS, params={"after": "0"}, headers=_HEADERS).json()
        assert page["events"][-1]["state"] == "filled"
        assert page["events"][-1]["command_id"] == order.id and page["events"][-1]["cumulative_filled"] == "0.001"
        assert all(event["kind"] == "command" for event in page["events"])
        assert client.get("/api/v1/positions", headers=_HEADERS).json()["positions"][0]["quantity"] == "0.001"
        cursor = page["next_cursor"]
        assert cursor == page["events"][-1]["cursor"]
        assert client.get(_EVENTS, headers=_HEADERS).json()["next_cursor"] == cursor

    with TestClient(create_paper_app(config, principal)) as restarted:
        replay = restarted.get(_EVENTS, params={"after": "0"}, headers=_HEADERS).json()
        assert replay["events"] == page["events"] and replay["status"]["protected"]
        after_restart = restarted.get(_EVENTS, params={"after": cursor}, headers=_HEADERS)
        assert after_restart.status_code == 200
        assert after_restart.json()["events"] == [] and after_restart.json()["next_cursor"] == cursor


def _record(store: ReconciliationStore, session: str, revision: int, prefix: str, count: int = 1) -> None:
    at = time_ns()
    store.record(
        ReconciliationEvidence(
            session_id=session,
            generation=0,
            revision=revision,
            observed_at_ns=at,
            complete=True,
            protected_reason=None,
            wallet={"account_type": "UNIFIED", "total_equity": "100"},
            positions=[],
            orders=[],
            executions=[],
            native_events=tuple(
                NativeEventEvidence(
                    event_id=f"{prefix}-{index}",
                    event_type="order",
                    state="NEW",
                    occurred_at_ns=at,
                    payload={"state": "NEW", "untrusted": "fixture-private-payload"},
                    venue_order_id=f"venue-{prefix}-{index}",
                )
                for index in range(count)
            ),
        )
    )


def test_native_sse_delivers_committed_order_and_resumes_in_order(venue_storage: tuple[Path | str, Engine]) -> None:
    _, database = venue_storage
    sessions = sessionmaker(database)
    store = ReconciliationStore(sessions)
    account = BybitAccountSession(
        sessions,
        session_id=_SESSION,
        account_ref="event-account",
        binding=ProfileBinding("testnet-fixture", "42", None, "testnet", "linear", BybitRestEndpoint.TESTNET.value),
        config_fingerprint="a" * 64,
        environment=ReconciliationEnvironment.TESTNET,
    )
    account.open()
    store.open_session("foreign-session", "foreign-account", "b" * 64, expected_uid="foreign-uid")
    _record(store, _SESSION, 1, "history", 65)
    _record(store, "foreign-session", 1, "foreign")
    principal = Capability(_TOKEN, _SESSION, frozenset({"observe"}))
    port = free_port()
    authority = f"127.0.0.1:{port}"

    def status() -> OwnerStatus:
        owner = store.account_session(_SESSION)
        return OwnerStatus(
            session_id=_SESSION,
            generation=owner.generation,
            reconciliation_revision=owner.reconciliation_revision,
            reconciliation_fresh=True,
            private_stream_healthy=True,
            protected=True,
            entry_mode="freeze",
            entry_revision=0,
            managed_pending=0,
            native_state="disabled",
            market_queue=None,
            execution_queue=None,
            private_reconnects=0,
            scheduling_allowed=False,
        )

    async def exercise() -> None:
        app = create_testnet_status_app(
            principal,
            authority,
            status,
            lambda _request: None,
            read_book=lambda: read_testnet_book(account.latest_reconciliation(), protected=True, fills=()),
            read_events=account.trading_events,
        )
        server = LoopbackCapabilityServer(app, port, (), label="trading-read-fixture")
        await server.open()
        try:
            async with httpx.AsyncClient(
                base_url=f"http://{authority}",
                timeout=3,
                trust_env=False,
                headers=_HEADERS,
            ) as client:
                first = (await client.get(_EVENTS, params={"after": "0"})).json()
                assert len(first["events"]) == 64 and first["has_more"]
                second = (await client.get(_EVENTS, params={"after": first["next_cursor"]})).json()
                assert len(second["events"]) == 1 and not second["has_more"]
                assert "foreign" not in json.dumps(second) and "fixture-private-payload" not in json.dumps(first)
                tail = second["next_cursor"]
                stamp, sequence = tail.split(".")
                for invalid, expected in [
                    ("invalid", 422),
                    ("f" * 32 + "." + sequence, 409),
                    (f"{stamp}.{int(sequence) + 1}", 409),
                ]:
                    denied = await client.get(_EVENTS, params={"after": invalid})
                    assert denied.status_code == expected and "fixture-private-payload" not in denied.text
                assert (await client.get(_EVENTS + "?after=0&after=0")).status_code == 422
                assert (await client.get(_EVENTS, headers={"Host": "wrong"})).status_code == 403

                async with client.stream("GET", _EVENTS, headers={"Accept": "text/event-stream"}) as live:
                    assert live.status_code == 200 and live.headers["cache-control"] == "no-store"
                    lines = live.aiter_lines()
                    assert (await _message(lines))[:2] == (tail, "status")
                    await asyncio.to_thread(_record, store, _SESSION, 2, "after-connect")
                    assert (await _message(lines))[1] == "status"
                    received, kind, event = await _message(lines)
                    assert kind == "trade" and received != tail and event["venue_order_id"] == "venue-after-connect-0"
                async with client.stream(
                    "GET",
                    _EVENTS,
                    params={"after": "0"},
                    headers={"Accept": "text/event-stream", "Last-Event-ID": tail},
                ) as replay:
                    lines = replay.aiter_lines()
                    assert (await _message(lines))[:2] == (tail, "status")
                    assert (await _message(lines)) == (received, "trade", event)
                if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1":
                    await asyncio.to_thread(_check_sdk, authority, tail)
        finally:
            await server.close()

    asyncio.run(exercise())


async def _message(lines: AsyncIterator[str]) -> tuple[str, str, dict[str, object]]:
    identifier = await anext(lines)
    event = await anext(lines)
    data = await anext(lines)
    assert identifier.startswith("id: ") and event.startswith("event: ") and data.startswith("data: ")
    assert await anext(lines) == ""
    return identifier.removeprefix("id: "), event.removeprefix("event: "), json.loads(data.removeprefix("data: "))


def _check_sdk(authority: str, tail: str) -> None:
    result = subprocess.run(
        ["node", "packages/ts/quant-api-client/test/trading-read-process.ts", f"http://{authority}", _SESSION, tail],
        cwd=Path(__file__).resolve().parents[4],
        input=_TOKEN,
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=12,
        check=False,
    )
    assert result.returncode == 0 and result.stdout == b"trading_read_process_ok\n", result.returncode
