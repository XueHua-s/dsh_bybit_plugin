"""Exercise the pinned read transport with deterministic exchange responses."""

from collections.abc import Mapping
from email.message import Message
from email.utils import formatdate
from io import BytesIO
from urllib.error import HTTPError
from urllib.request import Request

import pytest
from quant_execution import bybit_read_limits
from quant_execution.bybit_preflight import BybitRestEndpoint, ProviderUnavailable
from quant_execution.bybit_read_limits import BybitReadRateLimited
from quant_execution.bybit_read_transport import UrllibReadTransport

_TESTNET = BybitRestEndpoint.TESTNET
_WALLET = "/v5/account/wallet-balance"
_POSITION = "/v5/position/list"
_SUCCESS = b'{"retCode":0,"result":{"canary":10006}}'


class _Clock:
    wall = 1_791_000_000.0
    elapsed = 100.0

    def advance(self, seconds: float) -> None:
        self.wall += seconds
        self.elapsed += seconds


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> _Clock:
    clock = _Clock()
    monkeypatch.setattr(bybit_read_limits, "_ORIGIN_UNTIL", {})
    monkeypatch.setattr(bybit_read_limits, "monotonic", lambda: clock.elapsed)
    monkeypatch.setattr(bybit_read_limits, "time", lambda: clock.wall)
    return clock


class _Response(BytesIO):
    def __init__(self, body: bytes = _SUCCESS, **headers: str) -> None:
        super().__init__(body)
        self.headers = _headers(headers)


def _headers(values: Mapping[str, str]) -> Message:
    result = Message()
    for key, value in values.items():
        result[key.replace("_", "-")] = value
    return result


def _http(code: int, body: bytes = b"", **headers: str) -> HTTPError:
    return HTTPError(_TESTNET.value + _WALLET, code, "fixture diagnostic", _headers(headers), BytesIO(body))


class _Wire:
    def __init__(self, endpoint: BybitRestEndpoint, responses: tuple[_Response | HTTPError, ...]) -> None:
        self._endpoint = endpoint
        self._responses = iter(responses)
        self.calls: list[str] = []

    def open(self, request: Request, timeout: float) -> _Response:
        assert request.get_method() == "GET" and request.full_url.startswith(self._endpoint.value) and timeout == 1.0
        self.calls.append(request.full_url)
        result = next(self._responses)
        if isinstance(result, HTTPError):
            raise result
        return result


def _transport(
    monkeypatch: pytest.MonkeyPatch,
    *responses: _Response | HTTPError,
    endpoint: BybitRestEndpoint = _TESTNET,
) -> tuple[UrllibReadTransport, _Wire]:
    transport = UrllibReadTransport(endpoint=endpoint)
    wire = _Wire(endpoint, responses)
    monkeypatch.setattr(transport, "_opener", wire)
    return transport, wire


def test_http_429_disables_other_readers_only_at_the_reported_origin(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, first = _transport(monkeypatch, _http(429, Retry_After="3"))
    two, second = _transport(monkeypatch, _Response())
    demo, other = _transport(monkeypatch, _Response(), endpoint=BybitRestEndpoint.DEMO)
    with pytest.raises(BybitReadRateLimited, match="^exchange_read_rate_limited$"):
        one.get(_TESTNET.value + _WALLET, "", {}, 1.0)
    assert demo.get(BybitRestEndpoint.DEMO.value + _WALLET, "", {}, 1.0) == _SUCCESS
    clock.wall += 3_600
    clock.advance(2)
    with pytest.raises(BybitReadRateLimited, match="^exchange_read_cooldown$"):
        two.get(_TESTNET.value + _POSITION, "", {}, 1.0)
    assert len(first.calls) == len(other.calls) == 1 and not second.calls
    clock.advance(1)
    assert two.get(_TESTNET.value + _POSITION, "", {}, 1.0) == _SUCCESS


def test_http_frequency_ban_honors_ten_minutes_and_generic_forbidden_does_not(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    transport, wire = _transport(
        monkeypatch,
        _http(403, b"Access not allowed for the provided region"),
        _http(403, b'{"ret_msg":"Access Too Frequent"}', Retry_After="6"),
        _Response(),
    )
    url = _TESTNET.value + _WALLET
    with pytest.raises(ProviderUnavailable, match="^transport_failed$"):
        transport.get(url, "", {}, 1.0)
    with pytest.raises(BybitReadRateLimited, match="^exchange_read_rate_limited$"):
        transport.get(url, "", {}, 1.0)
    clock.advance(599)
    with pytest.raises(BybitReadRateLimited, match="^exchange_read_cooldown$"):
        transport.get(url, "", {}, 1.0)
    assert len(wire.calls) == 2
    clock.advance(1)
    assert transport.get(url, "", {}, 1.0) == _SUCCESS


def test_v5_limit_uses_reset_timestamp_on_the_affected_route(clock: _Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    reset = str(int((clock.wall + 4) * 1_000))
    transport, wire = _transport(
        monkeypatch,
        _Response(b'{"retCode":10006,"retMsg":"venue diagnostic"}', X_Bapi_Limit_Reset_Timestamp=reset),
        _Response(),
        _Response(),
    )
    wallet = _TESTNET.value + _WALLET
    with pytest.raises(BybitReadRateLimited, match="^exchange_read_rate_limited$"):
        transport.get(wallet, "first=read", {}, 1.0)
    assert transport.get(_TESTNET.value + _POSITION, "", {}, 1.0) == _SUCCESS
    clock.advance(3)
    with pytest.raises(BybitReadRateLimited, match="^exchange_read_cooldown$"):
        transport.get(wallet, "different=read", {}, 1.0)
    assert len(wire.calls) == 2
    clock.advance(1)
    assert transport.get(wallet, "", {}, 1.0) == _SUCCESS


def test_system_v5_limit_accepts_http_date_retry_after(clock: _Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    stamp = formatdate(clock.wall + 5, usegmt=True)
    transport, wire = _transport(monkeypatch, _Response(b'{"retCode":429}', Retry_After=stamp), _Response())
    with pytest.raises(BybitReadRateLimited, match="^exchange_read_rate_limited$"):
        transport.get(_TESTNET.value + _WALLET, "", {}, 1.0)
    clock.advance(4)
    with pytest.raises(BybitReadRateLimited, match="^exchange_read_cooldown$"):
        transport.get(_TESTNET.value + _POSITION, "", {}, 1.0)
    assert len(wire.calls) == 1
    clock.advance(1)
    assert transport.get(_TESTNET.value + _POSITION, "", {}, 1.0) == _SUCCESS
