"""Limit the pinned Nautilus SDK operations used by the Testnet owner."""

import asyncio
from typing import cast

from nautilus_trader.adapters.bybit.config import BybitExecClientConfig
from nautilus_trader.adapters.bybit.execution import BybitExecutionClient
from nautilus_trader.adapters.bybit.factories import get_cached_bybit_http_client, get_cached_bybit_instrument_provider
from nautilus_trader.cache.cache import Cache
from nautilus_trader.common.component import LiveClock, MessageBus
from nautilus_trader.core.nautilus_pyo3 import (
    BybitEnvironment,
    BybitHttpClient,
    BybitProductType,
    BybitWebSocketClient,
)
from nautilus_trader.live.config import LiveExecClientConfig
from nautilus_trader.live.factories import LiveExecClientFactory

from .bybit_preflight import BybitRestEndpoint

_PRODUCTS = (BybitProductType.LINEAR,)
_SIGNED_REST = frozenset(
    {
        "cache_instrument",
        "cancel_all_requests",
        "get_account_details",
        "query_order",
        "request_account_state",
        "request_fill_reports",
        "request_order_status_reports",
        "request_position_status_reports",
        "set_use_spot_position_reports",
        "cancel_all_orders",
        "cancel_order",
        "modify_order",
        "submit_order",
    }
)
_SOCKET_LIFECYCLE = frozenset(
    {"cache_instrument", "close", "connect", "is_active", "is_closed", "set_account_id", "wait_until_active"}
)
_ACCOUNT_STREAM = _SOCKET_LIFECYCLE | {
    "subscribe_executions",
    "subscribe_orders",
    "subscribe_positions",
    "subscribe_wallet",
}
_ORDER_STREAM = _SOCKET_LIFECYCLE | {
    "batch_cancel_orders",
    "batch_modify_orders",
    "batch_place_orders",
    "build_amend_order_params",
    "build_cancel_order_params",
    "build_place_order_params",
    "cancel_order",
    "modify_order",
    "set_mm_level",
    "submit_order",
}


class _AllowedOperations:
    """Expose a reviewed subset of a credential-bearing client to the adapter."""

    __slots__ = ("__client", "__operations")

    def __init__(self, client: object, operations: frozenset[str]) -> None:
        self.__client = client
        self.__operations = operations

    @property
    def api_key_masked(self) -> None:
        return None

    def __getattr__(self, operation: str) -> object:
        if operation not in self.__operations:
            raise AttributeError("testnet_venue_operation_denied")
        return getattr(self.__client, operation)


class TestnetExecutionClientFactory(LiveExecClientFactory):
    """Keep Testnet credentials within the trusted order and reconciliation process."""

    @staticmethod
    def create(
        loop: asyncio.AbstractEventLoop,
        name: str,
        config: LiveExecClientConfig,
        msgbus: MessageBus,
        cache: Cache,
        clock: LiveClock,
    ) -> BybitExecutionClient:
        if (
            not isinstance(config, BybitExecClientConfig)
            or config.environment is not BybitEnvironment.TESTNET
            or config.product_types != _PRODUCTS
            or not config.api_key
            or not config.api_secret
            or config.max_retries != 0
            or config.auto_repay_spot_borrows
            or config.use_spot_position_reports
            or any(
                value is not None
                for value in (
                    config.base_url_http,
                    config.base_url_ws_private,
                    config.base_url_ws_trade,
                    config.proxy_url,
                    config.futures_leverages,
                    config.margin_mode,
                    config.position_mode,
                )
            )
        ):
            raise ValueError("explicit Testnet linear execution configuration required")

        # Explicit empty values prevent the SDK's ambient credential fallback.
        public = get_cached_bybit_http_client(environment=BybitEnvironment.TESTNET, api_key="", api_secret="")
        provider = get_cached_bybit_instrument_provider(public, _PRODUCTS, config.instrument_provider)
        signed = BybitHttpClient(
            api_key=config.api_key,
            api_secret=config.api_secret,
            base_url=BybitRestEndpoint.TESTNET.value,
            testnet=True,
            max_retries=0,
            recv_window_ms=config.recv_window_ms,
        )
        # The pinned Python adapter consumes the SDK clients by method, so these
        # casts describe its ABI while the proxies enforce the available operations.
        client = cast(BybitHttpClient, _AllowedOperations(signed, _SIGNED_REST))
        execution = BybitExecutionClient(loop, client, msgbus, cache, clock, provider, config, name)
        execution._ws_private_client = cast(
            BybitWebSocketClient, _AllowedOperations(execution._ws_private_client, _ACCOUNT_STREAM)
        )
        execution._ws_trade_client = cast(
            BybitWebSocketClient, _AllowedOperations(execution._ws_trade_client, _ORDER_STREAM)
        )
        return execution
