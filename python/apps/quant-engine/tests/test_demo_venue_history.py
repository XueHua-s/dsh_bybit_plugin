"""Demo's signed history uses its own identity, endpoint and owner page handles."""

import asyncio
import hashlib
import hmac
import json
from collections.abc import Mapping
from time import time_ns
from typing import Never
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from quant_engine.bybit_demo_status import DemoOwnerStatus, create_demo_status_app
from quant_engine.paper_config import Capability
from quant_engine.venue_history import InvalidHistoryQuery, OwnerVenueHistory, VenueHistoryQuery
from quant_execution.bybit_http_provider import BybitDemoReconciliationReader
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding, ProviderUnavailable
from quant_execution.bybit_read_transport import BybitCredential
from test_venue_history import history_fixture_page

KEY, SECRET = "demo-history-fixture-key", b"demo-history-fixture-secret"
BINDING = ProfileBinding("demo-history", "10001", None, "demo", "linear", BybitRestEndpoint.DEMO.value)
SESSION = "demo-history-session"


class Resolver:
    def resolve(self, profile_ref: str) -> BybitCredential:
        assert profile_ref == BINDING.profile_ref
        return BybitCredential(KEY, SECRET)


class Transport:
    def __init__(self) -> None:
        self.uid = BINDING.expected_uid
        self.calls: list[str] = []

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        target = urlsplit(url)
        assert target.netloc == "api-demo.bybit.com" and 0 < timeout_seconds <= 4
        assert headers["X-BAPI-API-KEY"] == KEY
        signed = (headers["X-BAPI-TIMESTAMP"] + KEY + headers["X-BAPI-RECV-WINDOW"] + query).encode()
        assert hmac.compare_digest(hmac.new(SECRET, signed, hashlib.sha256).hexdigest(), headers["X-BAPI-SIGN"])
        self.calls.append(target.path)
        result = (
            {"userID": self.uid, "uta": 1}
            if target.path == "/v5/user/query-api"
            else history_fixture_page(
                target.path,
                parse_qs(query),
            )
        )
        return json.dumps({"retCode": 0, "result": result}).encode()


def test_demo_signed_pages_reject_foreign_owner_and_wrong_identity() -> None:
    async def exercise() -> None:
        transport = Transport()
        reader = BybitDemoReconciliationReader(Resolver(), transport)
        history = OwnerVenueHistory(reader, BINDING, SESSION, "demo")
        other = OwnerVenueHistory(reader, BINDING, "foreign-demo-session", "demo")
        now = time_ns() // 1_000_000
        query = VenueHistoryQuery(kind="orders", start_ms=now - 1000, end_ms=now)
        first = await history.read(query)
        assert first.environment == "demo" and first.session_id == SESSION
        assert first.next_page and "venue" not in first.next_page
        second = query.model_copy(update={"page": first.next_page})
        assert [row.order_id for row in (await history.read(second)).rows] == ["history-order-second"]
        with pytest.raises(InvalidHistoryQuery):
            await other.read(second)
        fills = await history.read(query.model_copy(update={"kind": "fills"}))
        assert fills.environment == "demo" and fills.rows[0].price == "60432.001"
        assert transport.calls[-2:] == ["/v5/user/query-api", "/v5/execution/list"]
        transport.uid = "different-uid"
        with pytest.raises(ProviderUnavailable):
            await history.read(query)
        wrong = ProfileBinding("demo-history", "10001", None, "testnet", "linear", BybitRestEndpoint.TESTNET.value)
        with pytest.raises(ProviderUnavailable):
            await asyncio.to_thread(reader.venue_history, wrong, "orders", now - 1000, now, None)

    asyncio.run(exercise())


def test_demo_history_is_observation_only_with_generic_errors() -> None:
    transport = Transport()
    history = OwnerVenueHistory(BybitDemoReconciliationReader(Resolver(), transport), BINDING, SESSION, "demo")
    capability = Capability(b"demo-history-observation-000000001", SESSION, frozenset({"observe"}))
    headers = {"Authorization": "Bearer " + capability.token.decode()}

    def unavailable() -> Never:
        raise ValueError("not used")

    status = DemoOwnerStatus(
        session_id=SESSION,
        generation=0,
        reconciliation_revision=0,
        ready=False,
        private_stream_healthy=False,
        queued_events=0,
        reconnects=0,
        reconciliation_complete=None,
        reconciliation_failed=False,
        reconciliation_latency_ms=None,
    )
    app = create_demo_status_app(
        capability,
        "127.0.0.1:8769",
        lambda: status,
        unavailable,
        lambda _: None,
        lambda _: None,
        read_venue_history=history.read,
    )
    now = time_ns() // 1_000_000
    params = {"kind": "orders", "start_ms": now - 1000, "end_ms": now}
    endpoint = "/api/v1/demo/venue-history"
    with TestClient(app, base_url="http://127.0.0.1:8769") as client:
        assert client.get(endpoint, params=params).status_code == 401
        assert client.get(endpoint, params=params, headers={**headers, "Origin": "http://elsewhere"}).status_code == 403
        response = client.get(endpoint, params=params, headers=headers)
        assert response.status_code == 200 and response.json()["environment"] == "demo"
        assert client.get(endpoint, params=params | {"page": "x" * 32}, headers=headers).status_code == 422
        transport.uid = "different-uid"
        response = client.get(endpoint, params=params, headers=headers)
        assert response.status_code == 503 and response.json() == {"detail": "unavailable"}
        assert (
            client.post(
                "/api/v1/demo/entry-control",
                headers=headers,
                json={"environment": "demo", "session_id": SESSION, "request_id": "stop", "action": "stop"},
            ).status_code
            == 404
        )
