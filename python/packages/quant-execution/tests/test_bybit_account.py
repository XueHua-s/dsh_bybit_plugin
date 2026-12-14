"""Offline tests for the explicit Nautilus Testnet account boundary."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import cast

import pytest
from nautilus_trader.core.nautilus_pyo3 import BybitEnvironment, BybitProductType
from quant_execution.bybit_account import (
    BybitAccountBinding,
    BybitCredentialMaterial,
    BybitCredentialResolver,
    NativeBybitConfigs,
    build_testnet_linear_configs,
    resolve_testnet_credentials,
)
from quant_execution.bybit_native_node import NativeTestnetRuntime, build_testnet_node


def test_builds_explicit_testnet_linear_configs_without_live_io() -> None:
    binding = BybitAccountBinding("fixture-profile", "81234567", "81230000")
    material = BybitCredentialMaterial("fixture-key", "fixture-secret")

    configs = build_testnet_linear_configs(binding, material)

    assert isinstance(configs, NativeBybitConfigs)
    assert "fixture-key" not in repr(configs)
    assert "fixture-secret" not in repr(configs)
    assert configs.data.instrument_status_poll_secs is None
    for config in (configs.data, configs.execution):
        assert config.environment is BybitEnvironment.TESTNET
        assert config.product_types == (BybitProductType.LINEAR,)
    assert configs.data.api_key == configs.data.api_secret == ""
    assert configs.execution.api_key == "fixture-key"
    assert configs.execution.api_secret == "fixture-secret"


@pytest.mark.parametrize(
    "binding",
    (
        BybitAccountBinding("test-profile", "81234567"),
        BybitAccountBinding("test-profile", "81234567", "81230000"),
    ),
)
def test_binding_does_not_widen_environment_or_category(binding: BybitAccountBinding) -> None:
    configs = build_testnet_linear_configs(binding, BybitCredentialMaterial("key", "secret"))
    assert configs.execution.environment is BybitEnvironment.TESTNET
    assert configs.execution.product_types == (BybitProductType.LINEAR,)


def test_rejects_missing_or_malformed_credentials_and_binding() -> None:
    with pytest.raises(ValueError, match="api key"):
        BybitCredentialMaterial("", "secret")
    with pytest.raises(ValueError, match="api secret"):
        BybitCredentialMaterial("key", "")
    with pytest.raises(ValueError, match="profile"):
        BybitAccountBinding("https://api.bybit.com", "81234567")
    with pytest.raises(ValueError, match="uid"):
        BybitAccountBinding("profile", "not-a-uid")
    with pytest.raises(ValueError, match="profile"):
        BybitAccountBinding(cast(str, 123), "81234567")
    with pytest.raises(ValueError, match="uid"):
        BybitAccountBinding("profile", cast(str, 123))


@dataclass
class _Resolver:
    material: BybitCredentialMaterial | None

    def resolve(self, profile_ref: str) -> BybitCredentialMaterial | None:
        assert profile_ref == "fixture-profile"
        return self.material


def test_resolution_is_opaque_and_fail_closed() -> None:
    binding = BybitAccountBinding("fixture-profile", "81234567")
    material = BybitCredentialMaterial("key", "secret")
    assert resolve_testnet_credentials(binding, _Resolver(material)) is material
    with pytest.raises(LookupError, match="unavailable"):
        resolve_testnet_credentials(binding, _Resolver(None))
    with pytest.raises(TypeError, match="binding"):
        resolve_testnet_credentials(cast(BybitAccountBinding, object()), _Resolver(material))
    with pytest.raises(TypeError, match="resolver"):
        resolve_testnet_credentials(binding, cast(BybitCredentialResolver, object()))


def test_native_node_limits_signed_sdk_operations(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BYBIT_TESTNET_API_KEY", "fixture-ambient-testnet-key")
    monkeypatch.setenv("BYBIT_TESTNET_API_SECRET", "fixture-ambient-testnet-secret")

    async def exercise() -> None:
        node, strategy = build_testnet_node(
            BybitAccountBinding("fixture", "12345"),
            BybitCredentialMaterial("fixture-testnet-key", "fixture-testnet-secret"),
            ("BTCUSDT",),
            loop=asyncio.get_running_loop(),
        )
        runtime = NativeTestnetRuntime(node, strategy)
        try:
            data, execution = runtime._bybit_clients()
            assert data is not None and execution is not None
            assert data._http_client.api_key == ""
            assert execution.bybit_instrument_provider._client.api_key == ""
            signed = object.__getattribute__(execution._http_client, "_AllowedOperations__client")
            assert signed.base_url == "https://api-testnet.bybit.com"
            assert execution._http_client.api_key_masked is None
            assert callable(execution._http_client.request_account_state)
            assert callable(execution._ws_private_client.subscribe_wallet)
            assert callable(execution._ws_trade_client.submit_order)
            assert callable(execution._ws_trade_client.cancel_order)
            assert all(sock.is_closed() for sock in runtime._bybit_sockets())
            for transport, operation in (
                (execution._http_client, "api_key"),
                (execution._http_client, "transfer"),
                (execution._http_client, "withdraw"),
                (execution._http_client, "borrow_spot"),
                (execution._http_client, "repay_spot_borrow"),
                (execution._http_client, "set_leverage"),
                (execution._http_client, "set_margin_mode"),
                (execution._http_client, "switch_mode"),
                (execution._ws_private_client, "submit_order"),
                (execution._ws_private_client, "subscribe"),
                (execution._ws_trade_client, "subscribe_wallet"),
            ):
                with pytest.raises(AttributeError, match="testnet_venue_operation_denied"):
                    getattr(transport, operation)
        finally:
            await runtime.close()

    asyncio.run(exercise())
