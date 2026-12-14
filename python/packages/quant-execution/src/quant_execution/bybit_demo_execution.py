"""Fill the pinned Nautilus Demo conditional REST trigger-basis gap."""

import asyncio
import json
import re
from http.client import HTTPException
from time import time_ns
from urllib.request import ProxyHandler, Request, build_opener

from nautilus_trader.adapters.bybit.config import BybitExecClientConfig
from nautilus_trader.adapters.bybit.execution import BybitExecutionClient
from nautilus_trader.adapters.bybit.factories import get_cached_bybit_http_client, get_cached_bybit_instrument_provider
from nautilus_trader.cache.cache import Cache
from nautilus_trader.common.component import LiveClock, MessageBus
from nautilus_trader.core.nautilus_pyo3 import BybitEnvironment, BybitProductType
from nautilus_trader.execution.messages import SubmitOrder
from nautilus_trader.live.config import LiveExecClientConfig
from nautilus_trader.live.factories import LiveExecClientFactory
from nautilus_trader.model.enums import OrderSide, TimeInForce, TriggerType
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.orders import LimitIfTouchedOrder, StopLimitOrder
from quant_data.commands import CONDITIONAL_EXIT_TRIGGER_BASIS

from .bybit_preflight import BybitRestEndpoint, ProviderUnavailable
from .bybit_read_transport import BybitCredential, _NoRedirect, bybit_signature_headers
from .bybit_report_reader import parse_v5_result

_CREATE_ORDER = BybitRestEndpoint.DEMO.value + "/v5/order/create"
_MAX_ACK_BYTES = 16_384


class _DemoConditionalTransport:
    """Send one signed request. Its acknowledgement is only a transport receipt."""

    def __init__(self, credential: BybitCredential) -> None:
        self._credential = credential
        self._opener = build_opener(ProxyHandler({}), _NoRedirect)

    def submit(self, order: StopLimitOrder | LimitIfTouchedOrder, instrument: CryptoPerpetual) -> None:
        buy = order.side is OrderSide.BUY
        content = json.dumps(
            {
                "category": "linear",
                "symbol": instrument.raw_symbol.value,
                "side": "Buy" if buy else "Sell",
                "orderType": "Limit",
                "qty": str(order.quantity),
                "price": str(order.price),
                "triggerPrice": str(order.trigger_price),
                "triggerDirection": 1 if isinstance(order, StopLimitOrder) == buy else 2,
                "triggerBy": CONDITIONAL_EXIT_TRIGGER_BASIS,
                "timeInForce": "GTC",
                "reduceOnly": True,
                "positionIdx": 0,
                "orderLinkId": order.client_order_id.value,
            },
            separators=(",", ":"),
        ).encode("ascii")
        headers = bybit_signature_headers(self._credential, time_ns() // 1_000_000, content)
        headers["Content-Type"] = "application/json"
        request = Request(_CREATE_ORDER, data=content, headers=headers, method="POST")
        try:
            with self._opener.open(request, timeout=3) as response:
                data = response.read(_MAX_ACK_BYTES + 1)
            if len(data) > _MAX_ACK_BYTES:
                raise ProviderUnavailable("demo_conditional_ack_too_large")
            result = parse_v5_result(data)
            if result.get("orderLinkId") != order.client_order_id.value or not result.get("orderId"):
                raise ProviderUnavailable("demo_conditional_ack_mismatch")
        except (OSError, HTTPException, ValueError, ProviderUnavailable):
            raise ProviderUnavailable("demo_conditional_submit_unconfirmed") from None


class _DemoExecutionClient(BybitExecutionClient):
    """Keep execution events, private stream and recovery inside the native client."""

    _conditional_transport: _DemoConditionalTransport

    async def _submit_order(self, command: SubmitOrder) -> None:
        order = command.order
        if not isinstance(order, (StopLimitOrder, LimitIfTouchedOrder)):
            await super()._submit_order(command)
            return
        if order.is_closed:
            return
        instrument = self._cache.instrument(order.instrument_id)
        if (
            not isinstance(instrument, CryptoPerpetual)
            or instrument.is_inverse
            or instrument.settlement_currency.code != "USDT"
            or order.instrument_id.venue.value != "BYBIT"
            or re.fullmatch(r"[A-Z0-9]{1,24}USDT", instrument.raw_symbol.value) is None
            or re.fullmatch(r"q[0-9a-f]{32}", order.client_order_id.value) is None
            or not order.is_reduce_only
            or order.time_in_force is not TimeInForce.GTC
            or order.trigger_type is not TriggerType.LAST_PRICE
            or order.is_post_only
            or command.params
        ):
            self.generate_order_denied(
                order.strategy_id,
                order.instrument_id,
                order.client_order_id,
                "demo_conditional_scope_invalid",
                self._clock.timestamp_ns(),
            )
            return
        self.generate_order_submitted(
            order.strategy_id, order.instrument_id, order.client_order_id, self._clock.timestamp_ns()
        )
        try:
            await asyncio.to_thread(self._conditional_transport.submit, order, instrument)
        except ProviderUnavailable:
            self._log.warning("Demo conditional submit unconfirmed. Awaiting signed reconciliation.")


class DemoExecutionClientFactory(LiveExecClientFactory):
    """Install the Demo compatibility client on the standard Nautilus execution route."""

    @staticmethod
    def create(
        loop: asyncio.AbstractEventLoop,
        name: str,
        config: LiveExecClientConfig,
        msgbus: MessageBus,
        cache: Cache,
        clock: LiveClock,
    ) -> BybitExecutionClient:
        products = (BybitProductType.LINEAR,)
        if (
            not isinstance(config, BybitExecClientConfig)
            or config.environment is not BybitEnvironment.DEMO
            or config.product_types != products
            or config.api_key is None
            or config.api_secret is None
            or config.base_url_http is not None
            or config.proxy_url is not None
            or config.max_retries != 0
        ):
            raise ValueError("explicit Demo execution configuration required")
        credential = BybitCredential(config.api_key, config.api_secret.encode("ascii"))
        client = get_cached_bybit_http_client(
            environment=config.environment,
            api_key=credential.api_key,
            api_secret=config.api_secret,
            max_retries=config.max_retries,
            recv_window_ms=config.recv_window_ms,
        )
        provider = get_cached_bybit_instrument_provider(client, products, config.instrument_provider)
        execution = _DemoExecutionClient(loop, client, msgbus, cache, clock, provider, config, name)
        execution._conditional_transport = _DemoConditionalTransport(credential)
        return execution
