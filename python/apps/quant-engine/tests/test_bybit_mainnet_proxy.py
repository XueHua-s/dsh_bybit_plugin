"""Test the operator's Mainnet route without authenticating to an exchange."""

import asyncio
from http.client import HTTPSConnection
from typing import Never
from unittest.mock import AsyncMock, sentinel

import pytest
from quant_engine import bybit_websocket
from quant_engine.bybit_private_stream import _connect
from quant_execution.bybit_account import BybitCredentialMaterial, build_mainnet_linear_configs
from quant_execution.bybit_preflight import BybitRestEndpoint, ProviderUnavailable
from quant_execution.bybit_proxy import mainnet_proxy_url
from quant_execution.bybit_read_transport import UrllibReadTransport
from test_bybit_mainnet_preflight import _KEY, _PROFILE, _SECRET

_PROXY = "http://127.0.0.1:4321"
_MAINNET = BybitRestEndpoint.MAINNET
_PRIVATE = "wss://stream.bybit.com/v5/private"


@pytest.mark.parametrize(
    "proxy",
    [
        "http://proxy.example:4321",
        "http://user:pass@127.0.0.1:4321",
        "http://127.0.0.1:4321/custom",
        "http://127.0.0.1:4321?",
        "https://127.0.0.1:4321",
        "http://127.0.0.1",
        "http://127.0.0.1:65536",
        " http://127.0.0.1:4321",
    ],
)
def test_mainnet_proxy_rejects_non_loopback_authority_or_invalid_url(proxy: str) -> None:
    with pytest.raises(ValueError, match="loopback HTTP URL"):
        mainnet_proxy_url(proxy)


def test_mainnet_rest_uses_connect_to_pinned_host_even_with_ambient_bypass(monkeypatch: pytest.MonkeyPatch) -> None:
    routes: list[tuple[str, int | None, str]] = []

    def record_tunnel(connection: HTTPSConnection, host: str, **_options: object) -> None:
        routes.append((connection.host, connection.port, host))

    def intercept(_: HTTPSConnection) -> Never:
        raise ConnectionError("fixture intercepted before connecting")

    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setattr(HTTPSConnection, "set_tunnel", record_tunnel)
    monkeypatch.setattr(HTTPSConnection, "connect", intercept)
    transport = UrllibReadTransport(endpoint=_MAINNET, proxy_url=_PROXY)
    with pytest.raises(ProviderUnavailable, match="transport_failed"):
        transport.get(f"{_MAINNET.value}/v5/user/query-api", "", {}, 1)
    assert routes == [("127.0.0.1", 4321, "api.bybit.com")]
    with pytest.raises(ProviderUnavailable, match="endpoint_denied"):
        transport.get("https://example.com/v5/user/query-api", "", {}, 1)
    with pytest.raises(ProviderUnavailable, match="path_denied"):
        transport.get(f"{_MAINNET.value}/v5/order/create", "", {}, 1)
    assert len(routes) == 1


def test_mainnet_private_stream_forwards_proxy_without_changing_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    connector = AsyncMock(return_value=sentinel.connection)
    monkeypatch.setattr(bybit_websocket, "_NoRedirectConnect", connector)

    async def connect() -> None:
        assert await _connect(_PRIVATE, proxy_url=f"{_PROXY}/") is sentinel.connection
        with pytest.raises(ConnectionError, match="endpoint_denied"):
            await _connect("wss://example.com/v5/private", proxy_url=_PROXY)

    asyncio.run(connect())
    assert connector.await_args is not None
    assert connector.await_args.args == (_PRIVATE,)
    assert connector.await_args.kwargs["proxy"] == _PROXY
    assert connector.await_count == 1


def test_nautilus_mainnet_configs_use_explicit_proxy_and_linear_environment() -> None:
    credentials = BybitCredentialMaterial(_KEY, _SECRET.decode("ascii"))
    defaults = build_mainnet_linear_configs(_PROFILE, credentials)
    proxied = build_mainnet_linear_configs(_PROFILE, credentials, proxy_url=f"{_PROXY}/")
    assert defaults.data.proxy_url is None and defaults.execution.proxy_url is None
    assert proxied.data.proxy_url == proxied.execution.proxy_url == _PROXY
    assert proxied.data.environment == defaults.data.environment
    assert proxied.execution.environment == defaults.execution.environment
    assert proxied.execution.product_types == defaults.execution.product_types
