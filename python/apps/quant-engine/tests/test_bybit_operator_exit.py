"""Drive protected reduce-only and close approvals through the Nautilus sandbox."""

import asyncio
import json
import signal
import sqlite3
import time
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.events import OrderEvent, OrderFilled
from nautilus_trader.model.identifiers import ClientOrderId
from nautilus_trader.model.objects import Quantity
from nautilus_trader.model.orders import MarketOrder
from quant_engine.bybit_owner_bootstrap import main
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_native_node import NativeTestnetRuntime
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_operator_order import _INSTRUMENT_ID, _create_stream, _instrument, _OrderStrategy, _OrderTransport
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _database, _native, _process, _until

_SEED = ClientOrderId("fixture-opening-fill")
_POSITIONS: list[dict[str, object]] | None = None
_EXIT: tuple[dict[str, object], dict[str, object]] | None = None


class _ExitTransport(_OrderTransport):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        args = parse_qs(query)
        rows: list[dict[str, object]]
        category = "linear"
        if url.endswith("/position/list") and ("symbol" in args or args.get("settleCoin") == ["USDT"]):
            position = _POSITIONS
            if position is None:
                return b'{"retCode":10000}'
            rows = position or (
                [{"symbol": "BTCUSDT", "leverage": "1", "positionIdx": 0, "size": "0"}] if "symbol" in args else []
            )
        elif url.endswith("/instruments-info"):
            reply = json.loads(super().get(url, query, headers, timeout_seconds))
            reply["result"]["list"][0]["lotSizeFilter"]["maxOrderQty"] = "100"
            return json.dumps(reply).encode()
        elif _EXIT is not None:
            order, execution = _EXIT
            if url.endswith("/order/realtime") and args.get("orderLinkId") == [order["orderLinkId"]]:
                rows = [order]
            elif url.endswith("/execution/list") and args.get("orderId") == [order["orderId"]]:
                rows = [execution]
            else:
                return super().get(url, query, headers, timeout_seconds)
        else:
            return super().get(url, query, headers, timeout_seconds)
        return json.dumps({"retCode": 0, "result": {"category": category, "list": rows}}).encode()


class _ExitStrategy(_OrderStrategy):
    def on_start(self) -> None:
        asyncio.get_running_loop().call_soon(self._seed_position)

    def _seed_position(self) -> None:
        now = time.time_ns()
        self.stress_market("BTCUSDT", now)
        self.submit_order(
            MarketOrder(
                trader_id=self.trader_id,
                strategy_id=self.id,
                instrument_id=_INSTRUMENT_ID,
                client_order_id=_SEED,
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str("0.002"),
                init_id=UUID4(),
                ts_init=now,
            )
        )

    def on_order_event(self, event: OrderEvent) -> None:
        if isinstance(event, OrderFilled):
            asyncio.get_running_loop().call_soon(self._publish_fill, event)

    def _publish_fill(self, event: OrderFilled) -> None:
        global _EXIT, _POSITIONS
        timestamp = str(event.ts_event // 1_000_000)
        native_position = self.cache.positions_open(instrument_id=_INSTRUMENT_ID)
        _POSITIONS = [
            {
                "symbol": "BTCUSDT",
                "side": "Buy",
                "size": str(position.quantity),
                "positionIdx": 0,
                "leverage": "1",
                "avgPrice": str(position.avg_px_open),
                "updatedTime": timestamp,
            }
            for position in native_position
            if position.is_long
        ]
        assert len(_POSITIONS) == len(native_position)
        if event.client_order_id == _SEED:
            return
        order = self.cache.order(event.client_order_id)
        assert order is not None and order.is_reduce_only and order.time_in_force == TimeInForce.IOC
        assert _EXIT is None and event.order_side == OrderSide.SELL
        ids = {
            "orderId": event.venue_order_id.value,
            "orderLinkId": event.client_order_id.value,
            "symbol": "BTCUSDT",
            "side": "Sell",
        }
        _EXIT = (
            {
                **ids,
                "orderStatus": "Filled",
                "updatedTime": timestamp,
                "qty": str(order.quantity),
                "cumExecQty": str(order.filled_qty),
                "reduceOnly": order.is_reduce_only,
            },
            {
                **ids,
                "execType": "Trade",
                "execId": event.trade_id.value,
                "execTime": timestamp,
                "execQty": str(event.last_qty),
                "execPrice": str(event.last_px),
            },
        )


def _runtime(
    binding: BybitAccountBinding, credential: BybitCredentialMaterial, symbols: tuple[str, ...]
) -> NativeTestnetRuntime:
    return _native(binding, credential, symbols, strategy_factory=_ExitStrategy, instrument=_instrument())


def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _ExitTransport())


def _approval(action: str) -> dict[str, object]:
    frame: dict[str, object] = {
        "action": action,
        "environment": "testnet",
        "session_id": "owner-fixture-session",
        "account_ref": "fixture-account",
        "profile_ref": "fixture-profile",
        "request_id": "operator-exit-fixture",
        "symbol": "BTCUSDT",
        "position_side": "long",
        "position_quantity": "0.002",
        "limit_price": "9999.9",
        "max_notional": "30",
        "max_slippage_fraction": "0.001",
        "max_spread_fraction": "0.001",
        "max_liquidity_participation": "0.1",
        "expires_at_ms": time.time_ns() // 1_000_000 + 10_000,
    }
    if action == "reduce_only":
        frame["quantity"] = "0.001"
    return frame


def _has(row: Mapping[str, object], field: str, expected: object) -> bool:
    receipt = row.get("operator_exit")
    return isinstance(receipt, dict) and receipt.get(field) == expected


@pytest.mark.parametrize(
    ("action", "journal", "filled", "remaining"),
    [("reduce_only", "reduce_only", "0.001", "0.001"), ("close_position", "close_positions", "0.002", "0")],
)
def test_operator_exit_settles_against_remaining_signed_position(
    venue_storage: tuple[Path | str, Engine], action: str, journal: str, filled: str, remaining: str
) -> None:
    target, engine = venue_storage
    with _process(
        target,
        "--native-symbol",
        "BTCUSDT",
        order=_approval(action),
        script=__file__,
        action_flag="--approved-exit-fd",
    ) as worker:
        rows = _until(worker, lambda row: _has(row, "command_state", "filled"), timeout=_COLD_START_TIMEOUT_SECONDS)
        assert all(row["protected"] for row in rows)
        assert _has(rows[-1], "outcome", "handed_off")
        assert _has(rows[-1], "cumulative_filled", filled)
        worker.send_signal(signal.SIGTERM)
        _, errors = worker.communicate(timeout=8)
        assert worker.returncode == 0 and not errors
    with engine.connect() as db:
        position = db.scalar(
            text(
                "SELECT positions_json FROM reconciliation_snapshots WHERE complete = 1 ORDER BY revision DESC LIMIT 1"
            )
        )
        assert isinstance(position, str)
        positions = json.loads(position)
        assert (positions[0]["quantity"] if positions else "0") == remaining
        assert db.scalars(text("SELECT state FROM emergency_events")).all() == [journal]
    with _process(
        target,
        "--native-symbol",
        "BTCUSDT",
        order=_approval(action),
        action_flag="--approved-exit-fd",
    ) as replacement:
        row = _until(replacement, lambda row: _has(row, "outcome", "existing"), timeout=_COLD_START_TIMEOUT_SECONDS)[-1]
        assert _has(row, "cumulative_filled", filled)
        replacement.send_signal(signal.SIGTERM)
        _, errors = replacement.communicate(timeout=8)
        assert replacement.returncode == 0 and not errors


@pytest.mark.parametrize(
    ("overrides", "outcome"),
    [
        ({"position_quantity": "0.003"}, "refused"),
        ({"position_side": "short"}, "refused"),
        ({"max_notional": "5"}, "risk_rejected"),
    ],
)
def test_operator_exit_rejects_changed_position_or_notional(
    tmp_path: Path, overrides: dict[str, str], outcome: str
) -> None:
    path = _database(tmp_path)
    with _process(
        path,
        "--native-symbol",
        "BTCUSDT",
        order=_approval("reduce_only") | overrides,
        script=__file__,
        action_flag="--approved-exit-fd",
    ) as worker:
        row = _until(worker, lambda row: _has(row, "outcome", outcome), timeout=_COLD_START_TIMEOUT_SECONDS)[-1]
        assert row["protected"]
        worker.send_signal(signal.SIGTERM)
        _, errors = worker.communicate(timeout=8)
        assert worker.returncode == 0 and not errors
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM emergency_events").fetchone() == (0,)


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_runtime)
