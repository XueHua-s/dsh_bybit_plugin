"""Exercise the private Testnet exit frame through a native sandbox and signed fixtures."""

import asyncio
import json
import os
import signal
import sqlite3
import sys
import time
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.data import QuoteTick, TradeTick
from nautilus_trader.model.enums import AggressorSide, OrderSide, OrderType, TimeInForce, TriggerType
from nautilus_trader.model.events import OrderAccepted, OrderCanceled, OrderEvent, OrderFilled, OrderTriggered
from nautilus_trader.model.identifiers import ClientOrderId, TradeId
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.model.orders import LimitIfTouchedOrder, StopLimitOrder
from quant_engine.bybit_owner_bootstrap import main
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_native_market import NativeStressMarket
from quant_execution.bybit_native_node import NativeTestnetRuntime
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_operator_exit import _SEED, _approval, _ExitStrategy, _ExitTransport, _has
from test_bybit_operator_order import _INSTRUMENT_ID, _create_stream, _instrument
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _database, _native, _process, _until


def _venue_file(database: Path | str) -> Path:
    backing = database if isinstance(database, Path) else Path(os.environ["PGSERVICEFILE"])
    return backing.with_suffix(".conditional.json")


def _venue_path() -> Path:
    database = Path(sys.argv[sys.argv.index("--database") + 1]) if "--database" in sys.argv else ""
    return _venue_file(database)


def _read_venue(path: Path) -> dict[str, object]:
    return json.loads(path.read_text()) if path.exists() else {}


def _venue_status(path: Path) -> object:
    row = _read_venue(path).get("order")
    return row.get("orderStatus") if isinstance(row, dict) else None


def _save_venue(path: Path, data: dict[str, object]) -> None:
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(data))
    pending.replace(path)


class _ConditionalTransport(_ExitTransport):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        args = parse_qs(query)
        data = _read_venue(_venue_path())
        row = data.get("order")
        fills = data.get("fills")
        if (
            isinstance(row, dict)
            and url.endswith(("/order/realtime", "/order/history"))
            and (
                args.get("orderLinkId") == [row["orderLinkId"]]
                or ("settleCoin" in args and row["orderStatus"] in {"Untriggered", "Triggered"})
            )
        ):
            return _report([row])
        if isinstance(fills, list) and url.endswith("/execution/list") and "orderId" in args:
            return _report([fill for fill in fills if args["orderId"] == [fill["orderId"]]])
        return super().get(url, query, headers, timeout_seconds)


def _report(rows: list[dict[str, object]]) -> bytes:
    return json.dumps({"retCode": 0, "result": {"category": "linear", "list": rows}}).encode()


class _ConditionalStrategy(_ExitStrategy):
    trigger_quote_size = "1.000"
    publish_trigger_trade = True

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        super().__init__(loop)
        self.venue = _venue_path()
        self.timer: asyncio.TimerHandle | None = None

    def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket:
        self.cache.add_trade_tick(
            TradeTick(
                _INSTRUMENT_ID,
                Price.from_str("10000.0"),
                Quantity.from_str("0.010"),
                AggressorSide.BUYER,
                TradeId("fixture-trade-0"),
                now_ns,
                now_ns,
            )
        )
        return super().stress_market(symbol, now_ns)

    def on_stop(self) -> None:
        if self.timer is not None:
            self.timer.cancel()

    def on_order_event(self, event: OrderEvent) -> None:
        if event.client_order_id == _SEED:
            super().on_order_event(event)
            if isinstance(event, OrderFilled) and "--approved-cancel-fd" in sys.argv:
                asyncio.get_running_loop().call_soon(self._restore_order)
            return
        if not isinstance(event, (OrderAccepted, OrderTriggered, OrderFilled, OrderCanceled)):
            return
        data = _read_venue(self.venue)
        native = self.cache.order(event.client_order_id)
        assert isinstance(native, (StopLimitOrder, LimitIfTouchedOrder))
        assert native.is_reduce_only and native.time_in_force == TimeInForce.GTC
        assert native.trigger_type == TriggerType.LAST_PRICE
        status = "Untriggered"
        if isinstance(event, OrderFilled):
            status = "Filled" if native.filled_qty == native.quantity else "PartiallyFilled"
        elif isinstance(event, OrderTriggered):
            status = "Triggered"
        elif isinstance(event, OrderCanceled):
            status = "Deactivated"
        assert native.venue_order_id is not None
        venue = native.venue_order_id.value
        old = data.get("order")
        if isinstance(old, dict):
            assert old["orderLinkId"] == event.client_order_id.value
            assert old["orderId"] == venue
        row: dict[str, object] = {
            "orderId": venue,
            "orderLinkId": event.client_order_id.value,
            "symbol": "BTCUSDT",
            "side": "Sell",
            "orderStatus": status,
            "updatedTime": str(time.time_ns() // 1_000_000),
            "qty": str(native.quantity),
            "cumExecQty": str(native.filled_qty),
            "price": str(native.price),
            "orderType": "Limit",
            "stopOrderType": "Stop",
            "triggerPrice": str(native.trigger_price),
            "triggerBy": "LastPrice",
            "triggerDirection": 2 if native.order_type is OrderType.STOP_LIMIT else 1,
            "reduceOnly": True,
        }
        prior_fills = data.get("fills")
        fills: list[dict[str, object]] = list(prior_fills) if isinstance(prior_fills, list) else []
        if isinstance(event, OrderFilled):
            fills.append(
                {
                    "orderId": venue,
                    "orderLinkId": event.client_order_id.value,
                    "symbol": "BTCUSDT",
                    "side": "Sell",
                    "execType": "Trade",
                    "execId": event.trade_id.value,
                    "execTime": row["updatedTime"],
                    "execQty": str(event.last_qty),
                    "execPrice": str(event.last_px),
                }
            )
        result: dict[str, object] = {"order": row}
        if fills:
            result["fills"] = fills
        _save_venue(self.venue, result)
        if isinstance(event, OrderAccepted) and "--approved-exit-fd" in sys.argv:
            self.timer = asyncio.get_running_loop().call_later(0.04, self._maybe_trigger)

    def _restore_order(self) -> None:
        row = _read_venue(self.venue)["order"]
        assert isinstance(row, dict) and row["orderStatus"] == "Untriggered"
        constructor = StopLimitOrder if row["triggerDirection"] == 2 else LimitIfTouchedOrder
        self.submit_order(
            constructor(
                self.trader_id,
                self.id,
                _INSTRUMENT_ID,
                ClientOrderId(str(row["orderLinkId"])),
                OrderSide.SELL,
                Quantity.from_str(str(row["qty"])),
                Price.from_str(str(row["price"])),
                Price.from_str(str(row["triggerPrice"])),
                TriggerType.LAST_PRICE,
                UUID4(),
                time.time_ns(),
                time_in_force=TimeInForce.GTC,
                reduce_only=True,
            )
        )

    def _maybe_trigger(self) -> None:
        flag = self.venue.with_suffix(".trigger")
        if not flag.exists():
            self.timer = asyncio.get_running_loop().call_later(0.04, self._maybe_trigger)
            return
        row = _read_venue(self.venue)["order"]
        assert isinstance(row, dict)
        bid = Price.from_str(flag.read_text().strip())
        ask = Price.from_str(str(bid.as_decimal() + Decimal("0.1")))
        now = time.time_ns()
        size = Quantity.from_str(self.trigger_quote_size)
        trade = TradeTick(_INSTRUMENT_ID, bid, size, AggressorSide.SELLER, TradeId("fixture-trigger"), now, now)
        quote = QuoteTick(_INSTRUMENT_ID, bid, ask, size, size, now, now)
        if self.publish_trigger_trade:
            self.msgbus.publish("data.trades.BYBIT.BTCUSDT-LINEAR", trade)
        self.msgbus.publish("data.quotes.BYBIT.BTCUSDT-LINEAR", quote)


def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _ConditionalTransport())


def _runtime(
    binding: BybitAccountBinding, credential: BybitCredentialMaterial, symbols: tuple[str, ...]
) -> NativeTestnetRuntime:
    return _native(binding, credential, symbols, strategy_factory=_ConditionalStrategy, instrument=_instrument())


def _conditional(action: str = "stop_loss") -> dict[str, object]:
    loss = action == "stop_loss"
    return _approval("reduce_only") | {
        "action": action,
        "trigger_price": "9900.0" if loss else "10100.0",
        "limit_price": "9899.9" if loss else "10099.9",
    }


@pytest.mark.parametrize(
    ("action", "bid", "filled"),
    [("stop_loss", "9900.0", True), ("take_profit", "10100.0", True), ("stop_loss", "9850.0", False)],
)
def test_native_conditional_exit_waits_for_trigger_and_enforces_limit(
    tmp_path: Path, action: str, bid: str, filled: bool
) -> None:
    database = _database(tmp_path)
    venue = database.with_suffix(".conditional.json")
    with _process(
        database,
        "--native-symbol",
        "BTCUSDT",
        order=_conditional(action),
        script=__file__,
        action_flag="--approved-exit-fd",
    ) as owner:
        waiting = _until(
            owner, lambda row: _has(row, "command_state", "accepted"), timeout=_COLD_START_TIMEOUT_SECONDS
        )[-1]
        assert waiting["protected"]
        assert _venue_status(venue) == "Untriggered"
        venue.with_suffix(".trigger").write_text(bid)
        if filled:
            settled = _until(owner, lambda row: _has(row, "command_state", "filled"))[-1]
            assert _has(settled, "cumulative_filled", "0.001") and settled["protected"]
        else:
            _until(owner, lambda row: _venue_status(venue) == "Triggered")
            assert "fills" not in _read_venue(venue)
        owner.send_signal(signal.SIGTERM)
        _, errors = owner.communicate(timeout=8)
        assert owner.returncode == 0 and not errors
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT count(*) FROM execution_commands").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM execution_reservations").fetchone() == (0 if filled else 1,)


def test_conditional_replay_and_separate_cancellation_keep_original_identity(
    venue_storage: tuple[Path | str, Engine],
) -> None:
    database, engine = venue_storage
    venue = _venue_file(database)
    with _process(
        database, "--native-symbol", "BTCUSDT", order=_conditional(), script=__file__, action_flag="--approved-exit-fd"
    ) as owner:
        ready = _until(
            owner,
            lambda row: _has(row, "command_state", "accepted"),
            timeout=_COLD_START_TIMEOUT_SECONDS,
        )[-1]
        accepted = ready["operator_exit"]
        assert isinstance(accepted, dict)
        owner.send_signal(signal.SIGTERM)
        assert not owner.communicate(timeout=8)[1]
    with _process(
        database, "--native-symbol", "BTCUSDT", order=_conditional(), script=__file__, action_flag="--approved-exit-fd"
    ) as owner:
        replay = _until(owner, lambda row: _has(row, "outcome", "existing"), timeout=_COLD_START_TIMEOUT_SECONDS)[-1]
        assert _has(replay, "client_order_id", accepted["client_order_id"])
        assert _has(replay, "command_state", "accepted") and replay["protected"]
        owner.send_signal(signal.SIGTERM)
        assert not owner.communicate(timeout=8)[1]

    cancel = {
        **{
            key: value
            for key, value in _conditional().items()
            if key in ("environment", "session_id", "account_ref", "profile_ref", "expires_at_ms")
        },
        "request_id": "cancel-original-conditional",
        "command_id": accepted["command_id"],
    }
    with _process(
        database, "--native-symbol", "BTCUSDT", order=cancel, script=__file__, action_flag="--approved-cancel-fd"
    ) as owner:
        cancelled = _until(
            owner,
            lambda row: (
                isinstance(receipt := row.get("operator_cancel"), dict) and receipt.get("command_state") == "cancelled"
            ),
            timeout=_COLD_START_TIMEOUT_SECONDS,
        )[-1]
        receipt = cancelled["operator_cancel"]
        assert isinstance(receipt, dict)
        assert receipt["client_order_id"] == accepted["client_order_id"] and cancelled["protected"]
        assert _venue_status(venue) == "Deactivated"
        owner.send_signal(signal.SIGTERM)
        assert not owner.communicate(timeout=8)[1]
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 1
        assert db.scalar(text("SELECT count(*) FROM execution_reservations")) == 0


@pytest.mark.parametrize(
    ("action", "override", "outcome", "reason"),
    [
        ("stop_loss", {"trigger_price": "10000.0"}, "refused", "operator_exit_evidence_unavailable"),
        ("stop_loss", {"trigger_price": "9900.01"}, "refused", "operator_exit_evidence_unavailable"),
        ("stop_loss", {"limit_price": "9800.0"}, "risk_rejected", "exit_slippage_limit"),
        ("take_profit", {"max_notional": "10.05"}, "risk_rejected", "exit_notional_limit"),
    ],
)
def test_conditional_exit_refuses_invalid_trigger_and_bounds_price_risk(
    tmp_path: Path, action: str, override: dict[str, str], outcome: str, reason: str
) -> None:
    database = _database(tmp_path)
    with _process(
        database,
        "--native-symbol",
        "BTCUSDT",
        order=_conditional(action) | override,
        script=__file__,
        action_flag="--approved-exit-fd",
    ) as owner:
        ready = _until(owner, lambda row: _has(row, "outcome", outcome), timeout=_COLD_START_TIMEOUT_SECONDS)[-1]
        receipt = ready["operator_exit"]
        assert isinstance(receipt, dict) and reason in receipt["reasons"]
        assert ready["protected"] and not database.with_suffix(".conditional.json").exists()
        owner.send_signal(signal.SIGTERM)
        assert not owner.communicate(timeout=8)[1]


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_runtime)
