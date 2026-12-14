"""Exercise the Demo cancellation CLI against the native sandbox and signed reports."""

import asyncio
import json
import os
import sqlite3
import subprocess
import time
from collections.abc import Mapping
from contextlib import closing
from decimal import Decimal
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs

import httpx
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import OrderSide, TimeInForce
from nautilus_trader.model.events import OrderAccepted, OrderCanceled, OrderEvent
from nautilus_trader.model.identifiers import ClientOrderId
from nautilus_trader.model.objects import Price, Quantity
from nautilus_trader.model.orders import LimitOrder
from quant_data.commands import (
    CommandRecord,
    Environment,
    OrderCommand,
    OrderType,
    RiskCode,
    Side,
    canonical,
    fingerprint,
)
from quant_data.ledger import CommandLedger
from quant_data.reconciliation_contracts import ReconciliationEnvironment, ReconciliationEvidence
from quant_engine.bybit_demo_owner import main
from quant_engine.bybit_session import BybitEntrySession
from quant_engine.market_data import WebSocketConnection
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from test_bybit_demo_order_process import _FAULT, _RUNTIME, DemoReports, _DemoStrategy, _new_runtime
from test_bybit_demo_owner_process import (
    _FLAGS_DIRECTORY,
    _PROFILE,
    _SESSION,
    _UID,
    _WIRE,
    _DemoSocket,
    _frame,
    _owner,
    _until_demo,
)
from test_bybit_operator_order import _INSTRUMENT_ID
from test_bybit_owner_process import _database, _drain_until_shutdown
from test_paper_capability_process import fetch_capability, free_port

_ACCOUNT = "demo-alias-fixture"
_ORDER_REQUEST = "demo-previous-order"
_CANCEL_REQUEST = "demo-cancel-fixture"
_CLIENT_ID = (
    "q" + fingerprint(canonical({"environment": "demo", "account_ref": _ACCOUNT, "request_id": _ORDER_REQUEST}))[:32]
)
_OPEN = "demo-accepted-order"
_CANCELLED = "demo-cancelled-order"
_PUBLISH = "demo-publish-cancel-report"


class _CancelReports(DemoReports):
    def __init__(self, flags: Path) -> None:
        super().__init__(flags)
        self.flags = flags

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        response = super().get(url, query, headers, timeout_seconds)
        if not url.endswith("/order/realtime") or not (self.flags / _OPEN).exists():
            return response
        params = parse_qs(query)
        terminal = (self.flags / _PUBLISH).exists()
        if params.get("orderLinkId") != [_CLIENT_ID] and ("settleCoin" not in params or terminal):
            return response
        result = json.loads(response)
        result["result"]["list"] = [json.loads((self.flags / (_CANCELLED if terminal else _OPEN)).read_bytes())]
        return json.dumps(result).encode()


class _PriorOrderStrategy(_DemoStrategy):
    def __init__(self, loop: asyncio.AbstractEventLoop, flags: Path) -> None:
        super().__init__(loop)
        self.flags = flags

    def on_start(self) -> None:
        asyncio.get_running_loop().call_soon(self._seed_order)

    def _seed_order(self) -> None:
        # Keep the sandbox order open while the fixture withholds its terminal IOC report.
        now = time.time_ns()
        self.stress_market("BTCUSDT", now)
        self.submit_order(
            LimitOrder(
                trader_id=self.trader_id,
                strategy_id=self.id,
                instrument_id=_INSTRUMENT_ID,
                client_order_id=ClientOrderId(_CLIENT_ID),
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str("0.001"),
                price=Price.from_str("9990.0"),
                time_in_force=TimeInForce.GTC,
                init_id=UUID4(),
                ts_init=now,
            )
        )

    def on_order_event(self, event: OrderEvent) -> None:
        super().on_order_event(event)
        if isinstance(event, (OrderAccepted, OrderCanceled)):
            assert event.client_order_id.value == _CLIENT_ID and event.venue_order_id is not None
            cancelled = isinstance(event, OrderCanceled)
            report = {
                "orderId": event.venue_order_id.value,
                "orderLinkId": _CLIENT_ID,
                "symbol": "BTCUSDT",
                "side": "Buy",
                "orderStatus": "Cancelled" if cancelled else "New",
                "updatedTime": str(event.ts_event // 1_000_000),
                "qty": "0.001",
                "cumExecQty": "0",
            }
            path = self.flags / (_CANCELLED if cancelled else _OPEN)
            with path.open("x") as trace:
                json.dump(report, trace)


def _seed(engine: Engine) -> CommandRecord:
    sessions = sessionmaker(engine)
    profile = ProfileBinding(_PROFILE, _UID, "326518", "demo", "linear", BybitRestEndpoint.DEMO.value)
    account = BybitEntrySession(
        sessions,
        session_id=_SESSION,
        account_ref=_ACCOUNT,
        binding=profile,
        config_fingerprint=fingerprint(canonical(vars(profile))),
        environment=ReconciliationEnvironment.DEMO,
        demo_entry_revision=0,
    )
    now = time.time_ns()
    account.open()
    account.record_reconciliation(
        ReconciliationEvidence(_SESSION, 1, {}, [], [], [], True, now, environment=ReconciliationEnvironment.DEMO)
    )
    account.activate(1, now)
    ledger = CommandLedger(sessions)
    original = ledger.admit_native(
        OrderCommand(
            Environment.DEMO,
            _ACCOUNT,
            _ORDER_REQUEST,
            "BTCUSDT",
            Side.BUY,
            OrderType.LIMIT,
            Decimal("0.001"),
            Decimal("9990.0"),
            immediate_or_cancel=True,
        ),
        _SESSION,
        0,
        1,
        True,
        RiskCode.APPROVED,
        risk_book_version=ledger.native_risk_book(_SESSION, _ACCOUNT, 0, 1, now, environment=Environment.DEMO).version,
        policy_fingerprint="c" * 64,
        context_fingerprint="d" * 64,
        evaluated_at_ns=now,
        expires_at_ns=now + 10**9,
        reservation_price=Decimal(9990),
    )
    assert original.native_client_order_id == _CLIENT_ID
    assert ledger.claim_native_dispatch(original.id, _SESSION, 0, 1, now)[0]
    assert ledger.claim_native_dispatch(original.id, _SESSION, 0, 1, now, handoff=True)[0]
    account.protect("fixture_owner_stopped")
    return original


def _approval(command_id: str, *, environment: str = "demo") -> dict[str, object]:
    return {
        "environment": environment,
        "profile_ref": _PROFILE,
        "account_ref": _ACCOUNT,
        "session_id": _SESSION,
        "request_id": _CANCEL_REQUEST,
        "command_id": command_id,
        "expires_at_ms": time.time_ns() // 1_000_000 + 30_000,
    }


def _receipt(origin: str, socket: Path, state: str, *, previous: str | None = None) -> dict[str, object]:
    deadline = time.monotonic() + 12
    with httpx.Client(base_url=origin, trust_env=False, timeout=2) as client:
        while time.monotonic() < deadline:
            try:
                token = fetch_capability(socket, _SESSION, origin, environment="demo")
                if token != previous:
                    response = client.get(
                        f"/api/v1/demo/cancellations/{_CANCEL_REQUEST}", headers={"Authorization": f"Bearer {token}"}
                    )
                    if response.status_code == 200 and (data := response.json())["state"] == state:
                        return data
            except (OSError, ValueError, httpx.TransportError):
                pass
            time.sleep(0.04)
    raise AssertionError("missing Demo cancellation receipt")


def test_demo_cancel_recovers_signed_terminal_status_without_resending(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    database, engine = venue_storage
    original = _seed(engine)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="bqdc-", dir=Path("/tmp").resolve()) as local:
        socket = Path(local) / "private" / "observe.sock"
        worker_for = partial(
            _owner,
            database,
            socket,
            port,
            frame=_frame(),
            script=__file__,
            action_flag="--approved-cancel-fd",
            flags=tmp_path,
        )
        with worker_for(order=_approval(original.id)) as worker:
            rows = _until_demo(worker, lambda row: row.get("operator_cancel_outcome") is not None)
            assert rows[-1]["operator_cancel_outcome"] == "handed_off", rows[-1]
            assert all(row["protected"] for row in rows)
            with _drain_until_shutdown(worker) as logs:
                pending = _receipt(origin, socket, "accepted")
                assert pending["request_id"] == _CANCEL_REQUEST and pending["command_id"] == original.id
                deadline = time.monotonic() + 3
                while not (tmp_path / _CANCELLED).exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                assert (tmp_path / _CANCELLED).exists()
                token = fetch_capability(socket, _SESSION, origin, environment="demo")
                (tmp_path / _FAULT).touch()
                assert _receipt(origin, socket, "accepted", previous=token) == pending
                (tmp_path / _PUBLISH).touch()
                settled = _receipt(origin, socket, "cancelled", previous=token)
                assert settled == {**pending, "state": "cancelled"}
                if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1":
                    result = subprocess.run(
                        [
                            "node",
                            "apps/dsh-plugin/test/demo-observation-process.ts",
                            origin,
                            str(socket),
                            _SESSION,
                            _CANCEL_REQUEST,
                            "cancellation",
                        ],
                        cwd=Path(__file__).resolve().parents[4],
                        env={"PATH": os.environ["PATH"]},
                        capture_output=True,
                        check=False,
                        timeout=20,
                    )
                    assert result.returncode == 0, result.stderr.decode()
            assert worker.returncode == 0 and not logs.result()[1]
        with worker_for(order=_approval(original.id)) as replay:
            _until_demo(replay, lambda row: row.get("operator_cancel_outcome") == "existing")
            with _drain_until_shutdown(replay) as replay_logs:
                assert _receipt(origin, socket, "cancelled") == settled
            assert replay.returncode == 0 and not replay_logs.result()[1]
        with worker_for(order=_approval("other-order")) as conflict:
            row = _until_demo(conflict, lambda item: item.get("operator_cancel_outcome") == "refused")[-1]
            assert row["operator_cancel_reasons"] == ["operator_cancel_request_conflict"]
            with _drain_until_shutdown(conflict) as conflict_logs:
                assert _receipt(origin, socket, "cancelled") == settled
            assert conflict.returncode == 0 and not conflict_logs.result()[1]
    assert (tmp_path / _RUNTIME).read_text().splitlines() == ["start"]
    with engine.connect() as db:
        assert db.execute(text("SELECT state, command_id FROM emergency_events ORDER BY sequence")).all() == [
            ("freeze_new", original.id),
            ("cancel_open", original.id),
        ]
        assert db.execute(text("SELECT environment, state FROM execution_commands")).all() == [("demo", "cancelled")]


def test_demo_cancel_rejects_cross_environment_and_unmanaged_order(tmp_path: Path) -> None:
    database = _database(tmp_path)
    with TemporaryDirectory(prefix="bqdc-", dir=Path("/tmp").resolve()) as local:
        socket = Path(local) / "private" / "observe.sock"
        port = free_port()
        worker_for = partial(
            _owner, database, socket, port, frame=_frame(), script=__file__, action_flag="--approved-cancel-fd"
        )
        wrong = _approval("unmanaged-order", environment="testnet")
        with worker_for(order=wrong) as worker:
            output, errors = worker.communicate(timeout=12)
            assert worker.returncode == 1 and not output and errors == b"Demo reconciliation worker failed\n"
        with worker_for(order=_approval("unmanaged-order")) as worker:
            row = _until_demo(worker, lambda item: item.get("operator_cancel_outcome") == "refused")[-1]
            assert row["operator_cancel_reasons"] == ["operator_cancel_evidence_unavailable"]
            with _drain_until_shutdown(worker):
                token = fetch_capability(socket, _SESSION, f"http://127.0.0.1:{port}", environment="demo")
                with httpx.Client(trust_env=False, timeout=2) as client:
                    url = f"http://127.0.0.1:{port}/api/v1/demo/cancellations/{_CANCEL_REQUEST}"
                    assert client.get(url).status_code == 401
                    assert client.get(url, headers={"Authorization": f"Bearer {token}"}).status_code == 404
    assert not (tmp_path / _RUNTIME).exists()
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT count(*) FROM emergency_events").fetchone() == (0,)


if __name__ == "__main__":
    flags = Path(os.environ[_FLAGS_DIRECTORY])

    async def connect(url: str) -> WebSocketConnection:
        assert url == _WIRE
        return _DemoSocket(flags, first=False)

    main(
        transport=_CancelReports(flags),
        connector=connect,
        lock_directory=flags / "account-locks",
        runtime_factory=lambda binding, credential, symbols: _new_runtime(
            flags, binding, credential, symbols, strategy_factory=lambda loop: _PriorOrderStrategy(loop, flags)
        ),
    )
