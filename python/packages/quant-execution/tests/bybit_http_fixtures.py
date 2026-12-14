"""Synthetic signed Testnet transport and credential fixtures."""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from quant_execution.bybit_http_provider import TESTNET_ENDPOINT, BybitCredential, BybitReadOnlyProvider
from quant_execution.bybit_preflight import ProfileBinding

NOW = 1_800_000_000_000
API_KEY = "fixture-api-key"
API_SECRET = b"fixture-api-secret-is-never-real"
PROFILE = ProfileBinding("fixture-profile", "81234567", "81230000", "testnet", "linear", TESTNET_ENDPOINT)


@dataclass
class FixtureResolver:
    credential: BybitCredential | None = field(default_factory=lambda: BybitCredential(API_KEY, API_SECRET))
    references: list[str] = field(default_factory=list)

    def resolve(self, profile_ref: str) -> BybitCredential | None:
        self.references.append(profile_ref)
        return self.credential


@dataclass(frozen=True)
class RequestRecord:
    url: str
    query: str
    headers: Mapping[str, str]
    timeout: float


@dataclass
class FixtureTransport:
    responder: Callable[[str, str], Mapping[str, object]]
    calls: list[RequestRecord] = field(default_factory=list)

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        self.calls.append(RequestRecord(url, query, dict(headers), timeout_seconds))
        path = url.removeprefix(TESTNET_ENDPOINT)
        return json.dumps({"retCode": 0, "result": self.responder(path, query)}).encode()


def make_provider(
    responder: Callable[[str, str], Mapping[str, object]] | None = None,
) -> tuple[BybitReadOnlyProvider, FixtureResolver, FixtureTransport]:
    def default_response(_path: str, _query: str) -> Mapping[str, object]:
        return {"list": [{"accountType": "UNIFIED", "totalEquity": "0", "totalAvailableBalance": "0"}]}

    resolver = FixtureResolver()
    transport = FixtureTransport(responder or default_response)
    provider = BybitReadOnlyProvider(resolver, transport, clock_ms=lambda: NOW)
    return provider, resolver, transport
