"""Verify Mainnet conditional authority and signed settlement in a local sandbox."""

import asyncio
import hashlib
import os
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from nautilus_trader.model.events import OrderAccepted, OrderEvent, OrderFilled
from nautilus_trader.model.orders import LimitIfTouchedOrder, StopLimitOrder
from quant_data.commands import CommandState
from quant_data.mainnet_emergency import MainnetEmergencyStore
from quant_engine.bybit_mainnet_control import MainnetRuntimeFactory
from quant_engine.bybit_mainnet_execution import MainnetNativeAuthority
from quant_execution.bybit_native_node import NativeOrder
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_conditional_exit import _ConditionalStrategy, _read_venue, _venue_file, _venue_path
from test_bybit_mainnet_control_process import _BASE, _eventually, _launcher_policy, _probe
from test_bybit_mainnet_execution import _ExecutionReports, _MainnetSandboxStrategy, _Sandbox
from test_bybit_mainnet_exit_process import _Venue
from test_bybit_mainnet_owner import _SESSION, _assert_clean_shutdown, _complete, _owner
from test_bybit_operator_exit import _SEED
from test_bybit_owner_process import _drain_until_shutdown, _until
from test_paper_capability_process import fetch_capability, free_port


class _ConditionalVenue(_Venue):
    def _result(self, path: str, params: Mapping[str, list[str]]) -> dict[str, object]:
        venue = _venue_path()
        data = _read_venue(venue)
        order, fills = data.get("order"), data.get("fills")
        if (
            isinstance(order, dict)
            and isinstance(fills, list)
            and len(fills) > 1
            and not venue.with_suffix(".complete").exists()
        ):
            # REST catches up to the native executions in two signed revisions.
            fills = fills[:1]
            order = order | {"orderStatus": "PartiallyFilled", "cumExecQty": fills[0]["execQty"]}
        if (
            isinstance(order, dict)
            and path in {"/v5/order/realtime", "/v5/order/history"}
            and (
                params.get("orderLinkId") == [order["orderLinkId"]]
                or (
                    params.get("settleCoin") == ["USDT"]
                    and order["orderStatus"] in {"Untriggered", "Triggered", "PartiallyFilled"}
                )
            )
        ):
            return {"category": "linear", "list": [order], "nextPageCursor": ""}
        if isinstance(fills, list) and path == "/v5/execution/list" and "orderId" in params:
            rows = [fill for fill in fills if params["orderId"] == [fill["orderId"]]]
            return {"category": "linear", "list": rows, "nextPageCursor": ""}
        result = super()._result(path, params)
        if isinstance(order, dict) and path == "/v5/position/list" and params.get("settleCoin") == ["USDT"]:
            rows = result["list"]
            assert isinstance(rows, list) and len(rows) == 1
            rows[0] = {**rows[0], "size": str(Decimal("0.002") - Decimal(str(order["cumExecQty"])))}
        return result


class _ConditionalMainnetStrategy(_ConditionalStrategy, _MainnetSandboxStrategy):
    environment = _MainnetSandboxStrategy.environment
    trigger_quote_size = "0.001"
    publish_trigger_trade = False

    def __init__(self, restore: bool) -> None:
        super().__init__(asyncio.get_running_loop())
        self._restore = restore

    def on_order_event(self, event: OrderEvent) -> None:
        super().on_order_event(event)
        if event.client_order_id == _SEED:
            if self._restore and isinstance(event, OrderFilled):
                asyncio.get_running_loop().call_soon(self._restore_order)
            return
        if not self._restore and isinstance(event, OrderAccepted) and self.timer is None:
            self.timer = asyncio.get_running_loop().call_later(0.04, self._maybe_trigger)


class _ConditionalSandbox(_Sandbox):
    def __init__(self, directory: Path, restore: bool) -> None:
        super().__init__(lambda: None, uncertain=False, strategy=_ConditionalMainnetStrategy(restore))
        self._directory = directory

    def send(self, order: NativeOrder) -> None:
        assert isinstance(order, (StopLimitOrder, LimitIfTouchedOrder)) and order.is_reduce_only
        with (self._directory / "conditional-enqueues").open("a", encoding="utf-8") as stream:
            stream.write(order.client_order_id.value + "\n")
        super().send(order)


def venue_fixture(directory: Path) -> tuple[_ExecutionReports, MainnetRuntimeFactory]:
    async def sandbox(
        _session: object, _reader: object, authority: MainnetNativeAuthority, _symbols: object
    ) -> _ConditionalSandbox:
        return _ConditionalSandbox(directory, restore=isinstance(authority, MainnetEmergencyStore))

    return _ConditionalVenue(), sandbox


@pytest.mark.parametrize("operation", ["stop-loss", "take-profit"])
def test_mainnet_conditional_exit_persists_approval_and_native_identity(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine], operation: str
) -> None:
    database, engine = venue_storage
    venue = _venue_file(database)
    (tmp_path / "mainnet-conditional-exit-fixture").touch()
    stop = operation == "stop-loss"
    scope = {"environment": "mainnet", "session_id": _SESSION}
    condition = {"action": "stop_loss" if stop else "take_profit", "trigger_price": "9900" if stop else "10100"}
    intent = {
        **scope,
        "request_id": "review-native-condition",
        "symbol": "BTCUSDT",
        "quantity": "0.001" if stop else "0.002",
        "limit_price": "9899.9" if stop else "10099.9",
        "condition": condition,
    }
    policy = _launcher_policy() | {"max_order_notional_usdt": "25", "max_total_notional_usdt": "30"}
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    use_host = os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1"
    with tempfile.TemporaryDirectory(prefix="bqmc-", dir=Path("/tmp").resolve()) as directory:
        root = Path(directory) / "private"
        sockets = (root / "status.sock", root / "control.sock", root / "order.sock")

        @contextmanager
        def launch() -> Iterator[None]:
            with _owner(
                database, flags=tmp_path, status=(sockets[0], port), control=(sockets[1], sockets[2], policy)
            ) as worker:
                _until(worker, _complete, timeout=20)
                with _drain_until_shutdown(worker) as shutdown:
                    yield
                _assert_clean_shutdown(worker, *shutdown.result())

        def auth(socket: Path) -> dict[str, str]:
            return {"Authorization": "Bearer " + fetch_capability(socket, _SESSION, origin, environment="mainnet")}

        with httpx.Client(base_url=origin, timeout=4, trust_env=False) as client:

            def post(path: str, body: object, headers: dict[str, str]) -> httpx.Response:
                return client.post(f"{_BASE}/{path}", json=body, headers=headers)

            def read(path: str, headers: dict[str, str], **query: str) -> dict[str, object]:
                response = client.get(f"{_BASE}/{path}", headers=headers, params=query)
                return response.json() if response.status_code == 200 else {}

            with launch():
                controller, orders = auth(sockets[1]), auth(sockets[2])
                assert post("orders", intent | {"side": "sell"}, orders).status_code == 422
                assert (
                    post(
                        "position-exit/prepare", intent | {"condition": {"action": "stop_loss"}}, controller
                    ).status_code
                    == 422
                )
                assert post("position-exit/prepare", intent, orders).status_code == 401
                prepared = post("position-exit/prepare", intent, controller)
                assert prepared.status_code == 200, prepared.text
                assert prepared.json()["condition"] == condition | {
                    "trigger_basis": "LastPrice",
                    "trigger_direction": "fall" if stop else "rise",
                    "time_in_force": "GTC",
                }
                replay = intent | {"condition": condition | {"trigger_price": "10001"}}
                assert post("position-exit/prepare", replay, controller).status_code == 409
                assert not (tmp_path / "conditional-enqueues").exists()
                if use_host:
                    _probe(origin, sockets, operation)
                    request_id = "dsh-exit-" + hashlib.sha256(f"mainnet fixture {operation}".encode()).hexdigest()
                else:
                    request_id = str(intent["request_id"])
                    confirm = {
                        **scope,
                        "request_id": request_id,
                        "approval_ref": "fixture-conditional-approval",
                        "preview_digest": prepared.json()["preview_digest"],
                    }
                    receipt = post("position-exit/confirm", confirm, controller)
                    assert receipt.status_code == 200, receipt.text
                    assert post("position-exit/confirm", confirm, controller).json() == receipt.json()
                _eventually(
                    lambda: read("orders/by-request", orders, request_id=request_id).get("command_state") == "accepted"
                )
                accepted = read("orders/by-request", orders, request_id=request_id)
                if not stop:
                    venue.with_suffix(".trigger").write_text("10100.0")
                    _eventually(
                        lambda: (
                            read("orders/by-request", orders, request_id=request_id).get("command_state")
                            == "partially_filled"
                        )
                    )
                    assert read("orders/by-request", orders, request_id=request_id)["filled_quantity"] == "0.001"
                    with engine.connect() as ledger:
                        assert ledger.scalar(text("SELECT remaining_quantity FROM execution_reservations")) == "0.001"
                    venue.with_suffix(".complete").touch()
                    _eventually(
                        lambda: (
                            read("orders/by-request", orders, request_id=request_id).get("command_state") == "filled"
                        )
                    )
                    assert read("orders/by-request", orders, request_id=request_id)["filled_quantity"] == "0.002"

            if stop:
                with launch():
                    observer, controller, orders = (auth(path) for path in sockets)
                    current = read("orders/by-request", orders, request_id=request_id)
                    assert (
                        current["command_state"] == "accepted"
                        and current["client_order_id"] == accepted["client_order_id"]
                    )
                    assert read("status", observer)["order_submission_allowed"] is False
                    if use_host:
                        _probe(origin, sockets, "emergency")
                    else:
                        cancel = post(
                            "activation/emergency-stop",
                            {
                                **scope,
                                "request_id": "separate-conditional-cancel",
                                "approval_ref": "fixture-cancel-approval",
                            },
                            controller,
                        )
                        assert cancel.status_code == 200, cancel.text
                    _eventually(
                        lambda: (
                            read("orders/by-request", orders, request_id=request_id).get("command_state") == "cancelled"
                        )
                    )
                    assert (
                        read("orders/by-request", orders, request_id=request_id)["client_order_id"]
                        == accepted["client_order_id"]
                    )

    assert (tmp_path / "conditional-enqueues").read_text().splitlines() == [accepted["client_order_id"]]
    with engine.connect() as db:
        assert db.execute(text("SELECT environment, state FROM execution_commands")).all() == [
            ("mainnet", CommandState.CANCELLED if stop else CommandState.FILLED)
        ]
        reservations = db.scalars(text("SELECT remaining_quantity FROM execution_reservations")).all()
        assert not reservations
