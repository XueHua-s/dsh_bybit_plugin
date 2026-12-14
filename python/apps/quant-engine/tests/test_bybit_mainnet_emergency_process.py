"""Exercise an approved Mainnet emergency while the signed venue fixture delays settlement."""

import asyncio
import hashlib
import os
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path

import httpx
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.data import QuoteTick
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.events import OrderAccepted, OrderCanceled, OrderEvent
from nautilus_trader.model.identifiers import ClientOrderId, InstrumentId
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.model.orders import LimitOrder
from quant_data.commands import CommandState
from quant_data.native_cancel import NativeCancelTarget
from quant_engine.bybit_mainnet_control import MainnetRuntimeFactory
from quant_engine.bybit_mainnet_control_api import MainnetOrderOutcome
from quant_engine.bybit_mainnet_status import MainnetEmergencyStatus, MainnetOwnerStatus
from quant_execution.bybit_native_node import NativeOrder
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_mainnet_control_process import _BASE, _eventually, _launcher_policy, _probe
from test_bybit_mainnet_execution import _ExecutionReports, _MainnetSandboxStrategy, _Sandbox
from test_bybit_mainnet_owner import _SESSION, _complete, _owner, _stop
from test_bybit_owner_process import _until
from test_paper_capability_process import fetch_capability, free_port


class _EmergencyReports(_ExecutionReports):
    def __init__(self, directory: Path) -> None:
        super().__init__()
        self.directory = directory
        self.accepted: dict[str, object] | None = None
        self.cancelled: dict[str, object] | None = None

    def _result(self, path: str, params: Mapping[str, list[str]]) -> dict[str, object]:
        if path == "/v5/account/wallet-balance" and (self.directory / "zero-available-margin").exists():
            self.available = "0"
        if (
            path not in {"/v5/order/realtime", "/v5/order/history"}
            or self.accepted is None
            or params.get("category") != ["linear"]
            or ("settleCoin" in params and params["settleCoin"] != ["USDT"])
        ):
            return super()._result(path, params)
        report = self.cancelled if (self.directory / "confirm-cancel").exists() else None
        report = report or self.accepted
        if params.get("orderLinkId") == [report["orderLinkId"]]:
            rows = [report]
        elif path == "/v5/order/realtime" and "settleCoin" in params:
            rows = [report] if report["orderStatus"] == "New" else []
            if (self.directory / "external-order").exists():
                rows.append(
                    {
                        **self.accepted,
                        "orderId": "unmanaged-venue-order",
                        "orderLinkId": "",
                        "orderStatus": "Untriggered",
                        "side": "Sell",
                        "stopOrderType": "StopLoss",
                        "triggerPrice": "49000",
                        "triggerDirection": 2,
                        "triggerBy": "MarkPrice",
                        "reduceOnly": True,
                        "updatedTime": str(time.time_ns() // 1_000_000),
                    }
                )
        else:
            rows = []
        return {"category": "linear", "list": rows, "nextPageCursor": ""}


class _RestingStrategy(_MainnetSandboxStrategy):
    def __init__(self, reports: _EmergencyReports) -> None:
        super().__init__(asyncio.get_running_loop())
        self._reports = reports

    def on_start(self) -> None:
        # Model the venue's recovered working order when a new sandbox node connects.
        if self._reports.accepted is not None and self._reports.cancelled is None:
            asyncio.get_running_loop().call_soon(self._recover_venue_order)

    def _recover_venue_order(self) -> None:
        report = self._reports.accepted
        assert report is not None
        instrument = InstrumentId.from_str("BTCUSDT-LINEAR.BYBIT")
        self.resting_quote(instrument)
        self.submit_order(
            LimitOrder(
                trader_id=self.trader_id,
                strategy_id=self.id,
                instrument_id=instrument,
                client_order_id=ClientOrderId(str(report["orderLinkId"])),
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str(str(report["qty"])),
                price=Price.from_str("10000"),
                time_in_force=TimeInForce.GTC,
                init_id=UUID4(),
                ts_init=time.time_ns(),
            )
        )

    def resting_quote(self, instrument: InstrumentId) -> None:
        now = time.time_ns()
        quote = QuoteTick(
            instrument,
            Price.from_str("10000.4"),
            Price.from_str("10000.5"),
            Quantity.from_str("1.000"),
            Quantity.from_str("1.000"),
            now,
            now,
        )
        self.cache.add_quote_tick(quote)
        self.msgbus.publish("data.quotes.BYBIT.BTCUSDT-LINEAR", quote)

    def on_order_event(self, event: OrderEvent) -> None:
        super().on_order_event(event)
        if not isinstance(event, (OrderAccepted, OrderCanceled)):
            return
        order = self.cache.order(event.client_order_id)
        assert order is not None and event.venue_order_id is not None
        report = {
            "orderId": event.venue_order_id.value,
            "orderLinkId": event.client_order_id.value,
            "symbol": "BTCUSDT",
            "side": "Buy",
            "orderStatus": "New" if isinstance(event, OrderAccepted) else "Cancelled",
            "updatedTime": str(event.ts_event // 1_000_000),
            "qty": str(order.quantity),
            "cumExecQty": str(order.filled_qty),
        }
        if isinstance(event, OrderAccepted):
            if self._reports.accepted is not None:
                assert self._reports.accepted["orderId"] == report["orderId"]
            self._reports.accepted = report
        else:
            self._reports.cancelled = report


class _RestingSandbox(_Sandbox):
    def __init__(self, reports: _EmergencyReports) -> None:
        self._resting_strategy = _RestingStrategy(reports)
        super().__init__(lambda: None, uncertain=False, strategy=self._resting_strategy)
        self._cancels = reports.directory / "sandbox-cancels"

    def send(self, order: NativeOrder) -> None:
        # The signed fixture represents an exchange still reporting the original order as live.
        assert isinstance(order, LimitOrder) and order.time_in_force is TimeInForce.IOC
        self._resting_strategy.resting_quote(order.instrument_id)
        resting = LimitOrder(
            trader_id=order.trader_id,
            strategy_id=order.strategy_id,
            instrument_id=order.instrument_id,
            client_order_id=order.client_order_id,
            order_side=order.side,
            quantity=order.quantity,
            price=order.price,
            time_in_force=TimeInForce.GTC,
            init_id=UUID4(),
            ts_init=order.ts_init,
        )
        super().send(resting)

    def cancel(self, target: NativeCancelTarget) -> None:
        with self._cancels.open("a", encoding="utf-8") as stream:
            stream.write(target.command.native_client_order_id + "\n")
        super().cancel(target)


def venue_fixture(directory: Path) -> tuple[_EmergencyReports, MainnetRuntimeFactory]:
    reports = _EmergencyReports(directory)

    async def sandbox(*_args: object) -> _RestingSandbox:
        return _RestingSandbox(reports)

    return reports, sandbox


def test_emergency_stop_cancels_original_order_and_holds_until_signed_settlement(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    database, engine = venue_storage
    (tmp_path / "emergency-fixture").touch()
    use_host = os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1"
    with tempfile.TemporaryDirectory(prefix="bqme-", dir=Path("/tmp").resolve()) as directory:
        root = Path(directory) / "private"
        sockets = (root / "status.sock", root / "control.sock", root / "order.sock")
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        scope = {"environment": "mainnet", "session_id": _SESSION}
        with (
            _owner(
                database,
                flags=tmp_path,
                status=(sockets[0], port),
                control=(sockets[1], sockets[2], _launcher_policy()),
            ) as process,
            httpx.Client(base_url=origin, timeout=5, trust_env=False) as client,
        ):
            _until(process, _complete, timeout=20)
            observe, control, dispatch = [
                {"Authorization": "Bearer " + fetch_capability(p, _SESSION, origin, environment="mainnet")}
                for p in sockets
            ]

            def post(path: str, body: object, principal: dict[str, str] = control) -> httpx.Response:
                return client.post(f"{_BASE}/{path}", json=body, headers=principal)

            def status() -> MainnetOwnerStatus:
                return MainnetOwnerStatus.model_validate(client.get(f"{_BASE}/status", headers=observe).json())

            def emergency_status() -> MainnetEmergencyStatus:
                result = status().emergency
                assert result is not None
                return result

            request = {**scope, "request_id": "allow-sandbox-entry", "duration_seconds": 45}
            preview = post("activation/prepare", request)
            assert preview.status_code == 200
            grant = {
                **scope,
                "request_id": request["request_id"],
                "preview_digest": preview.json()["preview_digest"],
                "approval_ref": "sandbox-first-entry",
            }
            assert post("activation/confirm", grant).status_code == 200
            _eventually(lambda: status().order_submission_allowed)
            order = {
                **scope,
                "request_id": "still-working",
                "symbol": "BTCUSDT",
                "quantity": "0.001",
                "limit_price": "10000",
                "side": "buy",
            }
            submitted = post("orders", order, dispatch)
            assert submitted.status_code == 200 and submitted.json()["outcome"] == "handed_off", submitted.text
            original = submitted.json()["client_order_id"]

            def receipt() -> MainnetOrderOutcome:
                observed = client.get(
                    f"{_BASE}/orders/by-request", params={"request_id": order["request_id"]}, headers=dispatch
                )
                return MainnetOrderOutcome.model_validate_json(observed.content)

            _eventually(lambda: receipt().command_state is CommandState.ACCEPTED)
            (tmp_path / "external-order").touch()
            (tmp_path / "zero-available-margin").touch()
            request_id = (
                "dsh-emergency-" + hashlib.sha256(b"mainnet fixture emergency").hexdigest()
                if use_host
                else "sandbox-emergency"
            )
            emergency = {
                **scope,
                "request_id": request_id,
                "approval_ref": hashlib.sha256((request_id + ":approval").encode()).hexdigest(),
            }
            assert post("activation/emergency-stop", emergency, observe).status_code == 401
            assert post("activation/emergency-stop", emergency, dispatch).status_code == 401
            if use_host:
                _probe(origin, sockets, "emergency")
            approved = post("activation/emergency-stop", emergency)
            assert approved.status_code == 200 and approved.json()["revocation_sequence"] > 0
            assert post("activation/emergency-stop", {**emergency, "approval_ref": "forged-proof"}).status_code == 409
            assert status().protected and not status().order_submission_allowed
            assert post("orders", {**order, "request_id": "blocked-entry"}, dispatch).status_code == 409
            assert post("activation/confirm", grant).status_code == 409
            _eventually(lambda: emergency_status().claimed_pending == 1)
            assert receipt().command_state is CommandState.ACCEPTED
            assert (tmp_path / "sandbox-cancels").read_text().splitlines() == [original]
            assert post("activation/prepare", {**request, "request_id": "early-restore"}).status_code == 409
            assert post("activation/emergency-stop", emergency).json() == approved.json()
            (tmp_path / "confirm-cancel").touch()
            _eventually(lambda: receipt().command_state is CommandState.CANCELLED)
            _eventually(lambda: emergency_status().claimed_settled == 1)
            assert emergency_status().outside_orders == 1
            assert post("activation/prepare", {**request, "request_id": "outside-restore"}).status_code == 409
            _stop(process)

        with (
            _owner(database, flags=tmp_path, status=(sockets[0], port)) as restarted,
            httpx.Client(base_url=origin, timeout=5, trust_env=False) as client,
        ):
            _until(restarted, _complete, timeout=20)
            token = fetch_capability(sockets[0], _SESSION, origin, environment="mainnet")
            restored = MainnetOwnerStatus.model_validate(
                client.get(f"{_BASE}/status", headers={"Authorization": "Bearer " + token}).json()
            )
            assert restored.protected and not restored.order_submission_allowed
            assert restored.emergency is not None
            assert restored.emergency.claimed_settled == 1 and not restored.emergency.permit_active
            _stop(restarted)

    with engine.connect() as db:
        assert db.execute(text("SELECT COUNT(*) FROM mainnet_emergency_approvals")).fetchone() == (1,)
        assert db.execute(text("SELECT COUNT(*) FROM emergency_events WHERE state='cancel_open'")).fetchone() == (1,)
        assert (tmp_path / "sandbox-cancels").read_text().splitlines() == [original]
