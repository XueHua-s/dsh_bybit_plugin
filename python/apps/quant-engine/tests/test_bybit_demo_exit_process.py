"""Exercise the Demo exit pipe, native sandbox, signed recovery and cancellation."""

import json
import os
import time
from collections.abc import Mapping
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs

import pytest
from quant_data.commands import Environment
from quant_engine.bybit_demo_owner import main
from quant_engine.bybit_operator_exit import OperatorExit
from quant_engine.market_data import WebSocketConnection
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_conditional_exit import _conditional, _ConditionalStrategy, _read_venue, _venue_path
from test_bybit_demo_order_process import _RUNTIME, _SEND_TRACE, DemoReports, _new_runtime, _receipt
from test_bybit_demo_owner_process import (
    _FLAGS_DIRECTORY,
    _PROFILE,
    _SESSION,
    _WIRE,
    _DemoSocket,
    _frame,
    _owner,
    _until_demo,
)
from test_bybit_owner_process import _drain_until_shutdown
from test_paper_capability_process import free_port

_ACCOUNT = "demo-alias-fixture"
_REQUEST = "demo-conditional-exit"


class _DemoExitStrategy(_ConditionalStrategy):
    environment = Environment.DEMO


class _DemoExitReports(DemoReports):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        reply = json.loads(super().get(url, query, headers, timeout_seconds))
        result = reply["result"]
        params = parse_qs(query)
        data = _read_venue(_venue_path())
        order, fills = data.get("order"), data.get("fills")
        if url.endswith("/instruments-info"):
            result["list"][0].update(contractType="LinearPerpetual", settleCoin="USDT", status="Trading")
            result["list"][0]["lotSizeFilter"]["maxOrderQty"] = "100"
        if url.endswith("/position/list") and ("symbol" in params or params.get("settleCoin") == ["USDT"]):
            result["list"] = [
                {
                    "symbol": "BTCUSDT",
                    "side": "Buy",
                    "size": "0.001" if isinstance(fills, list) and fills else "0.002",
                    "positionIdx": 0,
                    "leverage": "1",
                    "avgPrice": "10000",
                    "updatedTime": str(time.time_ns() // 1_000_000),
                }
            ]
        if (
            isinstance(order, dict)
            and url.endswith(("/order/realtime", "/order/history"))
            and (
                params.get("orderLinkId") == [order["orderLinkId"]]
                or (params.get("settleCoin") == ["USDT"] and order["orderStatus"] in {"Untriggered", "Triggered"})
            )
        ):
            result["list"] = [order]
        if isinstance(fills, list) and url.endswith("/execution/list") and "orderId" in params:
            result["list"] = [fill for fill in fills if params["orderId"] == [fill["orderId"]]]
        return json.dumps(reply).encode()


def _approval(**override: object) -> dict[str, object]:
    return _conditional() | {
        "environment": "demo",
        "session_id": _SESSION,
        "account_ref": _ACCOUNT,
        "profile_ref": _PROFILE,
        "request_id": _REQUEST,
        "taker_fee_ceiling": "0.0009",
        "expires_at_ms": time.time_ns() // 1_000_000 + 120_000,
        **override,
    }


def test_demo_conditional_exit_cancel_after_restart(venue_storage: tuple[Path | str, Engine], tmp_path: Path) -> None:
    database, engine = venue_storage
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="bqdx-", dir=Path("/tmp").resolve()) as local:
        endpoint = Path(local) / "private" / "observe.sock"
        process = partial(_owner, database, endpoint, port, frame=_frame(), script=__file__, flags=tmp_path)
        with process(order=_approval(), action_flag="--approved-exit-fd") as worker:
            status = _until_demo(worker, lambda row: row.get("operator_exit_outcome") is not None)[-1]
            assert status["operator_exit_outcome"] == "handed_off", status
            with _drain_until_shutdown(worker) as logs:
                original = _receipt(origin, endpoint, frozenset({"accepted"}), request_id=_REQUEST)
            assert worker.returncode == 0 and not logs.result()[1]

        with process(order=_approval(), action_flag="--approved-exit-fd") as replay:
            _until_demo(replay, lambda row: row.get("operator_exit_outcome") == "existing")
            with _drain_until_shutdown(replay) as logs:
                assert _receipt(origin, endpoint, frozenset({"accepted"}), request_id=_REQUEST) == original
            assert replay.returncode == 0 and not logs.result()[1]

        cancel = {
            key: _approval()[key]
            for key in ("environment", "session_id", "account_ref", "profile_ref", "expires_at_ms")
        } | {"request_id": "demo-cancel-conditional", "command_id": original["command_id"]}
        with process(order=cancel, action_flag="--approved-cancel-fd") as worker:
            status = _until_demo(worker, lambda row: row.get("operator_cancel_outcome") is not None)[-1]
            assert status["operator_cancel_outcome"] == "handed_off", status
            with _drain_until_shutdown(worker) as logs:
                cancelled = _receipt(origin, endpoint, frozenset({"cancelled"}), request_id=_REQUEST)
                assert cancelled["client_order_id"] == original["client_order_id"]
            assert worker.returncode == 0 and not logs.result()[1]

    assert (tmp_path / _RUNTIME).read_text().splitlines() == ["start", "start"]
    assert (tmp_path / _SEND_TRACE).read_text().splitlines() == ["send"]
    with engine.connect() as db:
        assert db.execute(text("SELECT environment, state FROM execution_commands")).all() == [("demo", "cancelled")]
        assert db.scalar(text("SELECT count(*) FROM execution_reservations")) == 0
        assert db.scalar(text("SELECT protected FROM account_sessions WHERE id=:id"), {"id": _SESSION}) == 1


def test_demo_exit_requires_the_scoped_fee_ceiling() -> None:
    parse = partial(
        OperatorExit.parse, session_id=_SESSION, account_ref=_ACCOUNT, profile_ref=_PROFILE, symbols=("BTCUSDT",)
    )
    frame = _approval()
    decoded = parse(json.dumps(frame).encode(), environment="demo")
    assert decoded.command.environment is Environment.DEMO and decoded.command.reduce_only
    with pytest.raises(ValueError, match="operator_frame_scope_invalid"):
        parse(json.dumps(frame).encode(), environment="testnet")
    with pytest.raises(ValueError, match="operator_demo_exit_fee_ceiling_invalid"):
        parse(json.dumps(_approval(taker_fee_ceiling="0")).encode(), environment="demo")
    frame.pop("taker_fee_ceiling")
    with pytest.raises(ValueError, match="operator_frame_scope_invalid"):
        parse(json.dumps(frame).encode(), environment="demo")


if __name__ == "__main__":
    flags = Path(os.environ[_FLAGS_DIRECTORY])

    async def connect(url: str) -> WebSocketConnection:
        assert url == _WIRE
        return _DemoSocket(flags, first=False)

    main(
        transport=_DemoExitReports(flags),
        connector=connect,
        lock_directory=flags / "account-locks",
        runtime_factory=partial(_new_runtime, flags, strategy_factory=_DemoExitStrategy),
    )
