"""Drive authorized reductions and both phases of a reversal in Nautilus Sandbox."""

import asyncio
import json
import sqlite3
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs

import httpx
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
from quant_execution.bybit_klines import KLINE_PATH
from quant_execution.bybit_native_node import NativeTestnetRuntime
from test_bybit_emergency_control import _control, _state
from test_bybit_operator_order import _create_stream, _instrument, _OrderStrategy
from test_bybit_owner_process import _database, _native, _process, _until
from test_bybit_strategy_execution_process import _STRATEGY, _grant, _headers, _stop
from test_bybit_strategy_plan_process import _StrategyTransport
from test_paper_capability_process import free_port
from test_research_approval_process import _approved_policy

_SEED = ClientOrderId("sandbox-seed")
_SHAPE: dict[str, str] = {}
_POSITIONS: list[dict[str, object]] | None = None
_INITIAL: list[dict[str, object]] = []
_FILLS: dict[str, tuple[dict[str, object], dict[str, object]]] = {}


class _TransitionTransport(_StrategyTransport):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        args = parse_qs(query)
        if url.endswith("/position/list") and ("symbol" in args or args.get("settleCoin") == ["USDT"]):
            if _POSITIONS is None:
                return b'{"retCode":10000}'
            rows = _POSITIONS
            if _SHAPE["mode"] in {"freeze", "restart"} and not Path(_SHAPE["settle"]).exists():
                rows = _INITIAL
            if not rows and "symbol" in args:
                rows = [{"symbol": "BTCUSDT", "leverage": "1", "positionIdx": 0, "size": "0"}]
            return _response(rows)
        if url.endswith("/order/realtime") and "orderLinkId" in args:
            match = _FILLS.get(args["orderLinkId"][0])
            if match is not None:
                return _response([match[0]])
        if url.endswith("/execution/list") and "orderId" in args:
            return _response([row for claim, row in _FILLS.values() if claim["orderId"] == args["orderId"][0]])
        raw = super().get(url, query, headers, timeout_seconds)
        if url.endswith("/instruments-info"):
            doc = json.loads(raw)
            doc["result"]["list"][0]["lotSizeFilter"]["maxOrderQty"] = "100"
            return json.dumps(doc).encode()
        if url.endswith(KLINE_PATH) and _SHAPE["mode"] != "reduce":
            doc = json.loads(raw)
            rows = doc["result"]["list"]
            prices = [row[1:5] for row in reversed(rows)]
            for row, values in zip(rows, prices, strict=True):
                row[1:5] = values
            return json.dumps(doc).encode()
        return raw


def _response(rows: list[dict[str, object]]) -> bytes:
    return json.dumps({"retCode": 0, "result": {"category": "linear", "list": rows}}).encode()


class _TransitionStrategy(_OrderStrategy):
    def on_start(self) -> None:
        asyncio.get_running_loop().call_soon(self._seed)

    def _seed(self) -> None:
        global _POSITIONS
        now = time.time_ns()
        self.stress_market("BTCUSDT", now)
        if _SHAPE["mode"] == "restart" and Path(_SHAPE["settle"]).exists():
            _POSITIONS = []
            return
        self.submit_order(
            MarketOrder(
                trader_id=self.trader_id,
                strategy_id=self.id,
                instrument_id=_instrument().id,
                client_order_id=_SEED,
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str("0.002" if _SHAPE["mode"] == "reduce" else "0.001"),
                init_id=UUID4(),
                ts_init=now,
            )
        )

    def on_order_event(self, event: OrderEvent) -> None:
        if isinstance(event, OrderFilled):
            asyncio.get_running_loop().call_soon(self._reflect_fill, event)

    def _reflect_fill(self, event: OrderFilled) -> None:
        global _POSITIONS, _INITIAL
        ts = str(event.ts_event // 1_000_000)
        _POSITIONS = [
            {
                "symbol": "BTCUSDT",
                "side": "Buy" if pos.is_long else "Sell",
                "size": str(pos.quantity),
                "positionIdx": 0,
                "leverage": "1",
                "avgPrice": "10000",
                "markPrice": "10000",
                "liqPrice": "5000" if pos.is_long else "20000",
                "positionStatus": "Normal",
                "isReduceOnly": False,
                "updatedTime": ts,
            }
            for pos in self.cache.positions_open(instrument_id=event.instrument_id)
        ]
        if event.client_order_id == _SEED:
            _INITIAL = _POSITIONS
            return
        order = self.cache.order(event.client_order_id)
        assert order is not None and order.time_in_force == TimeInForce.IOC
        assert order.is_reduce_only == (not _FILLS) and event.order_side == OrderSide.SELL
        link = event.client_order_id.value
        ids = {"orderId": event.venue_order_id.value, "orderLinkId": link, "symbol": "BTCUSDT", "side": "Sell"}
        _FILLS[link] = (
            {
                **ids,
                "orderStatus": "Filled",
                "updatedTime": ts,
                "qty": str(order.quantity),
                "cumExecQty": str(order.filled_qty),
                "reduceOnly": order.is_reduce_only,
            },
            {
                **ids,
                "execType": "Trade",
                "execId": event.trade_id.value,
                "execTime": ts,
                "execQty": str(event.last_qty),
                "execPrice": str(event.last_px),
            },
        )


def _runtime(
    binding: BybitAccountBinding, credential: BybitCredentialMaterial, symbols: tuple[str, ...]
) -> NativeTestnetRuntime:
    return _native(binding, credential, symbols, strategy_factory=_TransitionStrategy, instrument=_instrument())


def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _TransitionTransport())


@pytest.mark.parametrize("mode", ["reduce", "reverse", "freeze", "restart"])
def test_strategy_position_transition_and_durable_leg_receipts(tmp_path: Path, mode: str) -> None:
    database = _database(tmp_path)
    marker = tmp_path / "settle"
    (tmp_path / "transition_fixture.json").write_text(json.dumps({"mode": mode, "settle": str(marker)}))
    roster = _approved_policy(database, regime="trend_up" if mode == "reduce" else "trend_down")
    roster["max_turnover"] = 0.25
    grant = _grant(position_actions="rebalance" if mode == "reduce" else "reverse")
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bqtr-", dir=Path("/tmp").resolve()) as directory:
        observe = Path(directory) / "private" / "status.sock"
        proposal = observe.with_name("proposal.sock")
        args = ("--status-capability-socket", str(observe), "--status-port", str(port))
        req = {"request_id": "position-transition"}
        with (
            _process(
                database,
                *args,
                "--native-symbol",
                "BTCUSDT",
                "--strategy-proposal-socket",
                str(proposal),
                script=__file__,
                extra_frames=(("--strategy-policy-fd", roster), ("--strategy-execution-fd", grant)),
            ) as owner,
            httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
        ):
            _until(
                owner,
                lambda status: (
                    status.get("equity_history_ready") is True and status.get("native_node_state") == "connected"
                ),
                timeout=20,
            )
            observed = httpx.Headers(_headers(observe, origin))
            assert (
                client.post(
                    _STRATEGY,
                    json={**req, "entry_revision": 0, "symbols": ["BTCUSDT"]},
                    headers=_headers(proposal, origin),
                ).status_code
                == 202
            )
            close = _until_receipt(client, observed, req, lambda value: value["command_state"] == "filled")
            assert close["cumulative_filled"] == "0.001"
            if mode == "reverse":
                receipt = _until_receipt(
                    client,
                    observed,
                    req,
                    _reverse_filled,
                )
                assert receipt["reverse_entry"]["command_id"] != receipt["command_id"]
            elif mode in {"freeze", "restart"}:
                assert close["outcome"] == "awaiting_close" and close["reverse_entry"]["command_id"] is None
                if mode == "freeze":
                    _state(_control(database, "freeze", "--request-id", "freeze-after-close"), "freeze")
                    marker.touch()
                    receipt = _until_receipt(client, observed, req, lambda value: value["outcome"] == "refused")
                    assert receipt["reason"] == "strategy_reversal_grant_unavailable"
                    assert receipt["reverse_entry"]["command_id"] is None
            else:
                assert close["reverse_entry"] is None
            _stop(owner)
        with closing(sqlite3.connect(database)) as db:
            commands = [
                json.loads(row[0]) for row in db.execute("SELECT command_json FROM execution_commands ORDER BY rowid")
            ]
            assert len(commands) == (2 if mode == "reverse" else 1)
            assert commands[0]["reduce_only"] is True
            if mode == "reverse":
                assert commands[1]["reduce_only"] is False and commands[1]["side"] == "sell"
                assert db.execute("SELECT entry_plan_json IS NOT NULL FROM native_strategy_reversals").fetchone() == (
                    1,
                )
        restart_flags: tuple[str, ...] = ()
        restart_frames: tuple[tuple[str, dict[str, object]], ...] = ()
        if mode == "restart":
            marker.touch()
            restart_flags = ("--native-symbol", "BTCUSDT", "--strategy-proposal-socket", str(proposal))
            restart_frames = (("--strategy-policy-fd", roster), ("--strategy-execution-fd", grant))
        with (
            _process(database, *args, *restart_flags, script=__file__, extra_frames=restart_frames) as owner,
            httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
        ):
            _until(owner, lambda status: status.get("private_stream_healthy") is True, timeout=20)
            value = client.get(_STRATEGY, params=req, headers=_headers(observe, origin)).json()
            assert value["command_state"] == "filled"
            response = client.get("/api/v1/testnet/strategy-history", headers=_headers(observe, origin))
            assert response.status_code == 200
            history_item = response.json()["transitions"][0]
            assert history_item["receipt"] == value
            assert history_item["initial"]["targets"][0]["current_exposure"] > 0
            evidence = client.get("/api/v1/testnet/strategy-executions", params=req, headers=_headers(observe, origin))
            assert evidence.status_code == 200
            legs = evidence.json()["legs"]
            assert legs[0]["command_id"] == value["command_id"] and legs[0]["action"] == "reduce"
            assert legs[0]["fee_usdt"] is None and legs[0]["side"] == "sell"
            if mode == "reverse":
                assert value["reverse_entry"]["command_state"] == "filled"
                reversal = history_item["reversal"]
                assert reversal["as_of_ms"] >= history_item["initial"]["as_of_ms"]
                assert reversal["targets"][0]["target_exposure"] < 0
                assert legs[1]["command_id"] == value["reverse_entry"]["command_id"]
                assert legs[1]["leg"] == "reverse_entry" and legs[1]["decision_at_ms"] == reversal["as_of_ms"]
            else:
                assert history_item["reversal"] is None
                assert len(legs) == 1
            if mode == "restart":
                assert value["outcome"] == "interrupted" and value["reason"] == "owner_generation_changed"
                assert value["reverse_entry"]["command_id"] is None
            _stop(owner)
        if mode == "restart":
            with closing(sqlite3.connect(database)) as db:
                assert db.execute("SELECT count(*) FROM execution_commands").fetchone() == (1,)


def _reverse_filled(value: dict[str, object]) -> bool:
    reverse = value.get("reverse_entry")
    return isinstance(reverse, dict) and reverse.get("command_state") == "filled"


def _until_receipt(
    client: httpx.Client, headers: httpx.Headers, params: dict[str, str], check: Callable[[dict[str, object]], bool]
):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        value = client.get(_STRATEGY, headers=headers, params=params).json()
        if check(value):
            return value
        assert value["outcome"] not in {"refused", "risk_rejected"}, value
        time.sleep(0.05)
    raise AssertionError("the strategy transition did not reach its expected receipt")


if __name__ == "__main__":
    _SHAPE = json.loads(
        Path(sys.argv[sys.argv.index("--database") + 1]).with_name("transition_fixture.json").read_text()
    )
    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_runtime)
