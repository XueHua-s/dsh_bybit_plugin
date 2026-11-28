"""Verify the native Demo adapter's single signed conditional REST write."""

import asyncio
import hashlib
import hmac
import json
from dataclasses import replace
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.execution.messages import SubmitOrder
from nautilus_trader.model.identifiers import AccountId, ClientId, StrategyId, TraderId
from nautilus_trader.model.orders import LimitIfTouchedOrder, StopLimitOrder
from quant_data.commands import Environment, OrderType, Side
from quant_execution import bybit_demo_execution as adapter
from quant_execution.bybit_account import BybitCredentialMaterial
from quant_execution.bybit_native_node import build_demo_node
from quant_execution.bybit_order_mapper import map_bybit_order
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding, ProviderUnavailable
from quant_execution.bybit_read_transport import BybitCredential
from test_bybit_order_mapper import _command, _dispose_node, _instrument, _record


@pytest.mark.parametrize(
    ("kind", "side", "status", "direction"),
    [
        (OrderType.STOP_LIMIT, Side.SELL, 200, 2),
        (OrderType.LIMIT_IF_TOUCHED, Side.SELL, 200, 1),
        (OrderType.STOP_LIMIT, Side.BUY, 503, 1),
        (OrderType.LIMIT_IF_TOUCHED, Side.BUY, 307, 2),
    ],
)
def test_demo_conditional_rest_binds_price_source_and_never_retries_or_redirects(
    monkeypatch: pytest.MonkeyPatch, kind: OrderType, side: Side, status: int, direction: int
) -> None:
    command = replace(
        _command(),
        environment=Environment.DEMO,
        side=side,
        order_type=kind,
        reduce_only=True,
        expected_position_quantity=Decimal("0.020"),
        trigger_price=Decimal(60001),
    )
    record = _record(command)
    instrument = _instrument(qualified=True)
    order = map_bybit_order(
        record, instrument, TraderId("DEMO-001"), StrategyId("Strategy-001"), environment=Environment.DEMO, ts_init_ns=1
    )
    assert isinstance(order, (StopLimitOrder, LimitIfTouchedOrder))
    credential = BybitCredential("fixture-demo-key", b"fixture-demo-signature-material")
    received: list[tuple[str, dict[str, str], bytes]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            received.append(
                (self.path, dict(self.headers.items()), self.rfile.read(int(self.headers["Content-Length"])))
            )
            self.send_response(status)
            if status == 307:
                self.send_header("Location", "/unexpected-redirect")
            self.end_headers()
            if status == 200:
                self.wfile.write(
                    json.dumps(
                        {
                            "retCode": 0,
                            "result": {"orderId": "fixture-venue-order", "orderLinkId": record.native_client_order_id},
                        }
                    ).encode()
                )

        def log_message(self, format: str, *args: object) -> None:
            return

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setattr(adapter, "_CREATE_ORDER", f"http://127.0.0.1:{server.server_port}/v5/order/create")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        transport = adapter._DemoConditionalTransport(credential)
        try:
            if status == 200:
                transport.submit(order, instrument)
            else:
                with pytest.raises(ProviderUnavailable, match="demo_conditional_submit_unconfirmed"):
                    transport.submit(order, instrument)
        finally:
            server.shutdown()
            thread.join(timeout=2)

    assert len(received) == 1
    path, raw_headers, body = received[0]
    assert path == "/v5/order/create"
    payload = json.loads(body)
    assert payload == {
        "category": "linear",
        "symbol": command.symbol,
        "side": side.value.title(),
        "orderType": "Limit",
        "qty": str(order.quantity),
        "price": str(order.price),
        "triggerPrice": str(order.trigger_price),
        "triggerDirection": direction,
        "triggerBy": "LastPrice",
        "timeInForce": "GTC",
        "reduceOnly": True,
        "positionIdx": 0,
        "orderLinkId": record.native_client_order_id,
    }
    headers = {name.lower(): value for name, value in raw_headers.items()}
    signature_prefix = headers["x-bapi-timestamp"] + credential.api_key + headers["x-bapi-recv-window"]
    expected_signature = hmac.new(credential.api_secret, signature_prefix.encode() + body, hashlib.sha256).hexdigest()
    assert hmac.compare_digest(headers["x-bapi-sign"], expected_signature)


def test_native_demo_node_dispatches_the_conditional_order_via_its_execution_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[StopLimitOrder | LimitIfTouchedOrder] = []

    def capture_submit(
        _transport: adapter._DemoConditionalTransport, order: StopLimitOrder | LimitIfTouchedOrder, _instrument: object
    ) -> None:
        sent.append(order)

    monkeypatch.setattr(adapter._DemoConditionalTransport, "submit", capture_submit)
    binding = ProfileBinding("fixture-demo", "100", None, "demo", "linear", BybitRestEndpoint.DEMO.value)
    command = replace(
        _command(),
        environment=Environment.DEMO,
        side=Side.SELL,
        order_type=OrderType.STOP_LIMIT,
        reduce_only=True,
        expected_position_quantity=Decimal("0.020"),
        trigger_price=Decimal(60001),
    )
    loop = asyncio.new_event_loop()
    node = None
    try:
        node, strategy = build_demo_node(
            binding,
            BybitCredentialMaterial("fixture-demo-key", "fixture-demo-signature-material"),
            (command.symbol,),
            loop=loop,
        )
        instrument = _instrument(qualified=True)
        node.cache.add_instrument(instrument)
        client = node.kernel.exec_engine._clients[ClientId("BYBIT")]
        assert isinstance(client, adapter._DemoExecutionClient)
        client._set_account_id(AccountId("BYBIT-001"))
        order = map_bybit_order(
            _record(command), instrument, strategy.trader_id, strategy.id, environment=Environment.DEMO, ts_init_ns=1
        )
        loop.run_until_complete(client._submit_order(SubmitOrder(strategy.trader_id, strategy.id, order, UUID4(), 1)))
        assert sent == [order]
    finally:
        _dispose_node(node, loop)
