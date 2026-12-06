"""Drive a protected Mainnet reduction through the DSH Host and Nautilus sandbox."""

import asyncio
import hashlib
import json
import os
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path

import httpx
import pytest
import test_bybit_operator_exit as venue
from nautilus_trader.model.data import QuoteTick
from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.model.orders import LimitOrder
from quant_data.commands import CommandState
from quant_engine.bybit_mainnet_control import MainnetRuntimeFactory
from quant_engine.bybit_mainnet_control_api import MainnetOrderOutcome
from quant_engine.bybit_mainnet_status import MainnetOwnerStatus
from quant_execution.bybit_native_node import NativeOrder
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_mainnet_control_process import _BASE, _eventually, _launcher_policy, _probe
from test_bybit_mainnet_execution import _ExecutionReports, _MainnetSandboxStrategy, _Sandbox
from test_bybit_mainnet_owner import _SESSION, _complete, _owner, _stop
from test_bybit_owner_process import _until
from test_paper_capability_process import fetch_capability, free_port


class _Venue(_ExecutionReports):
    _partial_reported = False

    def _result(self, path: str, params: Mapping[str, list[str]]) -> dict[str, object]:
        if (
            path == "/v5/position/list"
            and params.get("settleCoin") == ["USDT"]
            and params.get("category") == ["linear"]
        ):
            positions = venue._POSITIONS
            if positions is None:
                positions = [
                    {
                        "symbol": "BTCUSDT",
                        "side": "Buy",
                        "size": "0.002",
                        "positionIdx": 0,
                        "leverage": "1",
                        "avgPrice": "10000",
                        "updatedTime": str(time.time_ns() // 1_000_000),
                    }
                ]
            return {
                "category": "linear",
                "list": [
                    {**row, "markPrice": "10000", "liqPrice": "100", "positionStatus": "Normal", "isReduceOnly": False}
                    for row in positions
                ],
                "nextPageCursor": "",
            }
        if venue._EXIT is not None:
            order, execution = venue._EXIT
            if path in {"/v5/order/realtime", "/v5/order/history"} and params.get("orderLinkId") == [
                order["orderLinkId"]
            ]:
                if order["qty"] != order["cumExecQty"]:
                    # The signed venue fixture supplies the final disposition of the IOC remainder.
                    state = "Cancelled" if self._partial_reported else "PartiallyFilled"
                    self._partial_reported = True
                    order = {**order, "orderStatus": state}
                return {"category": "linear", "list": [order], "nextPageCursor": ""}
            if path == "/v5/execution/list" and params.get("orderId") == [order["orderId"]]:
                return {"category": "linear", "list": [execution], "nextPageCursor": ""}
        return super()._result(path, params)


class _PositionStrategy(venue._ExitStrategy, _MainnetSandboxStrategy):
    environment = _MainnetSandboxStrategy.environment

    def deplete_book(self) -> None:
        now = time.time_ns()
        quote = QuoteTick(
            venue._INSTRUMENT_ID,
            Price.from_str("9999.9"),
            Price.from_str("10000.0"),
            Quantity.from_str("0.001"),
            Quantity.from_str("1.000"),
            now,
            now,
        )
        self.msgbus.publish("data.quotes.BYBIT.BTCUSDT-LINEAR", quote)


class _PositionSandbox(_Sandbox):
    def __init__(self, directory: Path) -> None:
        self.position_strategy = _PositionStrategy(asyncio.get_running_loop())
        super().__init__(lambda: None, uncertain=False, strategy=self.position_strategy)
        self._sends = directory / "exit-enqueues"
        self._partial_ioc = (directory / "position-exit-partial-ioc").exists()

    def send(self, order: NativeOrder) -> None:
        assert isinstance(order, LimitOrder) and order.is_reduce_only and order.time_in_force is TimeInForce.IOC
        if self._partial_ioc:
            self.position_strategy.deplete_book()
        with self._sends.open("a", encoding="utf-8") as stream:
            stream.write(order.client_order_id.value + "\n")
        super().send(order)


def venue_fixture(directory: Path) -> tuple[_ExecutionReports, MainnetRuntimeFactory]:
    async def sandbox(*_args: object) -> _PositionSandbox:
        return _PositionSandbox(directory)

    return _Venue(), sandbox


@pytest.mark.parametrize(
    ("action", "quantity", "start_entry", "expected_state", "expected_fill", "remaining"),
    [
        ("reduce-partial", "0.001", True, CommandState.FILLED, "0.001", "0.001"),
        ("reduce-full", "0.002", False, CommandState.FILLED, "0.002", "0"),
        ("reduce-partial-ioc", "0.002", False, CommandState.CANCELLED, "0.001", "0.001"),
    ],
)
def test_mainnet_position_exit_uses_one_approval_and_original_native_id(
    tmp_path: Path,
    venue_storage: tuple[Path | str, Engine],
    action: str,
    quantity: str,
    start_entry: bool,
    expected_state: CommandState,
    expected_fill: str,
    remaining: str,
) -> None:
    database, engine = venue_storage
    (tmp_path / "position-exit-fixture").touch()
    if action == "reduce-partial-ioc":
        (tmp_path / "position-exit-partial-ioc").touch()
    use_host = os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1"
    with tempfile.TemporaryDirectory(prefix="bqmx-", dir=Path("/tmp").resolve()) as directory:
        root = Path(directory) / "private"
        sockets = (root / "status.sock", root / "control.sock", root / "order.sock")
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        scope = {"environment": "mainnet", "session_id": _SESSION}
        policy = _launcher_policy() | {"max_order_notional_usdt": "25", "max_total_notional_usdt": "30"}
        with (
            _owner(
                database, flags=tmp_path, status=(sockets[0], port), control=(sockets[1], sockets[2], policy)
            ) as process,
            httpx.Client(base_url=origin, timeout=5, trust_env=False) as client,
        ):
            _until(process, _complete, timeout=20)
            observe, control, orders = [
                {"Authorization": "Bearer " + fetch_capability(p, _SESSION, origin, environment="mainnet")}
                for p in sockets
            ]

            def post(path: str, body: object, principal: dict[str, str] = control) -> httpx.Response:
                return client.post(f"{_BASE}/{path}", json=body, headers=principal)

            def status() -> MainnetOwnerStatus:
                return MainnetOwnerStatus.model_validate_json(client.get(f"{_BASE}/status", headers=observe).content)

            if start_entry:
                entry = {**scope, "request_id": "entry-before-exit", "duration_seconds": 40}
                prior = post("activation/prepare", entry)
                assert prior.status_code == 200
                assert (
                    post(
                        "activation/confirm",
                        {
                            **scope,
                            "request_id": entry["request_id"],
                            "preview_digest": prior.json()["preview_digest"],
                            "approval_ref": "previous-entry",
                        },
                    ).status_code
                    == 200
                )
                _eventually(lambda: status().order_submission_allowed)

            intent = {
                **scope,
                "request_id": "separate-preview",
                "symbol": "BTCUSDT",
                "quantity": quantity,
                "limit_price": "9999.9",
            }
            assert post("position-exit/prepare", intent, observe).status_code == 401
            assert post("position-exit/prepare", intent, orders).status_code == 401
            assert post("position-exit/prepare", {**intent, "side": "buy"}).status_code == 422
            assert post("position-exit/prepare", {**intent, "quantity": "0.003"}).status_code == 422
            preview = post("position-exit/prepare", intent)
            assert preview.status_code == 200, preview.text
            assert preview.json()["position_quantity"] == "0.002" and preview.json()["side"] == "sell"
            confirm = {
                **scope,
                "request_id": intent["request_id"],
                "preview_digest": preview.json()["preview_digest"],
                "approval_ref": "separate-approved-exit",
            }
            malformed = {**confirm, "preview_digest": "a" * 64}
            assert post("position-exit/confirm", malformed).status_code == 409
            assert status().position_exit is None and not (tmp_path / "exit-enqueues").exists()
            assert post("position-exit/confirm", confirm, orders).status_code == 401
            if use_host:
                _probe(origin, sockets, action)
                observed = status().position_exit
                assert observed is not None
                request_id = observed.request_id
                assert request_id == "dsh-exit-" + hashlib.sha256(f"mainnet fixture {action}".encode()).hexdigest()
            else:
                approved = post("position-exit/confirm", confirm)
                assert approved.status_code == 200, approved.text
                assert post("position-exit/confirm", confirm).json() == approved.json()
                request_id = str(intent["request_id"])

            assert not status().order_submission_allowed
            assert (
                post("position-exit/confirm", confirm | {"approval_ref": "older-preview"}, observe).status_code == 401
            )

            def outcome() -> MainnetOrderOutcome | None:
                observed = client.get(f"{_BASE}/orders/by-request", params={"request_id": request_id}, headers=orders)
                return (
                    None if observed.status_code == 404 else MainnetOrderOutcome.model_validate_json(observed.content)
                )

            def settled() -> bool:
                result = outcome()
                return result is not None and result.command_state is expected_state

            _eventually(settled)
            result = outcome()
            assert result is not None and result.filled_quantity == expected_fill and result.client_order_id is not None
            observed_exit = status().position_exit
            assert observed_exit is not None and observed_exit.filled_quantity == expected_fill
            ledger = client.get(f"{_BASE}/book", headers=observe)
            assert ledger.status_code == 200
            fills = ledger.json()["recent_fills"]
            assert len(fills) == 1 and fills[0]["quantity"] == expected_fill and fills[0]["side"] == "sell"
            assert fills[0]["symbol"] == "BTCUSDT"
            assert (tmp_path / "exit-enqueues").read_text().splitlines() == [result.client_order_id]
            _stop(process)
    with engine.connect() as db:
        position = db.scalar(
            text(
                "SELECT positions_json FROM reconciliation_snapshots WHERE complete = 1 ORDER BY revision DESC LIMIT 1"
            )
        )
        assert isinstance(position, str)
        positions = json.loads(position)
        assert (positions[0]["quantity"] if positions else "0") == remaining
        assert db.execute(text("SELECT COUNT(*) FROM mainnet_exit_approvals")).fetchone() == (1,)
        assert db.execute(text("SELECT COUNT(*) FROM mainnet_exit_dispatches")).fetchone() == (1,)
        assert db.execute(text("SELECT COUNT(*) FROM mainnet_dispatch_bindings")).fetchone() == (0,)
        if action == "reduce-partial-ioc":
            states = [state for (state,) in db.execute(text("SELECT state FROM command_events ORDER BY id"))]
            assert states[-2:] == [CommandState.PARTIALLY_FILLED, CommandState.CANCELLED]
