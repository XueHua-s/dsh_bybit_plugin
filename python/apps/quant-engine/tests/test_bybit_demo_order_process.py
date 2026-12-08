"""Exercise Demo authorization, native sandbox execution and durable recovery."""

import asyncio
import hashlib
import hmac
import json
import os
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import test_bybit_operator_order as fixtures
from nautilus_trader.adapters.sandbox.config import SandboxExecutionClientConfig
from nautilus_trader.adapters.sandbox.factory import SandboxLiveExecClientFactory
from nautilus_trader.config import LiveExecEngineConfig, LoggingConfig, TradingNodeConfig
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.identifiers import TraderId
from quant_data.commands import CommandRecord, Environment
from quant_data.postgres_runtime import postgres_service_engine
from quant_engine.bybit_demo_owner import main
from quant_engine.bybit_operator_order import OperatorOrder
from quant_engine.market_data import WebSocketConnection
from quant_execution.bybit_account import BybitCredentialMaterial
from quant_execution.bybit_native_node import NativeBybitRuntime, NativeBybitStrategy, NativeOrder
from quant_execution.bybit_preflight import ProfileBinding
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_demo_owner_process import (
    _FLAGS_DIRECTORY,
    _KEY,
    _OWNER_TIMEOUT,
    _PROFILE,
    _REST,
    _SECRET,
    _SESSION,
    _UID,
    _WIRE,
    _DemoSocket,
    _frame,
    _owner,
    _until_demo,
)
from test_bybit_owner_process import _FIXTURE, _database, _drain_until_shutdown
from test_paper_capability_process import fetch_capability, free_port

_REPORT = "publish-demo-fill"
_FAULT = "drop-demo-native-transport"
_RUNTIME = "demo-native-starts"
_KEY_SCOPE = "demo-key-excessive-permission"
_REQUEST = "demo-ioc-fixture"
_LOSE_OWNERSHIP = "demo-lose-ownership-after-prepare"
_SEND_TRACE = "demo-native-sends"


class DemoReports(fixtures._OrderTransport):
    def __init__(self, flags: Path) -> None:
        self._flags = flags

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        path = urlsplit(url).path
        assert url == _REST + path and not path.endswith("/fee-rate")
        message = headers["X-BAPI-TIMESTAMP"] + _KEY + headers["X-BAPI-RECV-WINDOW"] + query
        expected = hmac.new(_SECRET, message.encode(), hashlib.sha256).hexdigest()
        assert headers["X-BAPI-API-KEY"] == _KEY and hmac.compare_digest(headers["X-BAPI-SIGN"], expected)
        data = super().get(url, query, {"X-BAPI-API-KEY": _FIXTURE["api_key"]}, timeout_seconds)
        result = json.loads(data)["result"]
        if path == "/v5/user/query-api":
            result.update(userID=int(_UID), parentUid="326518", uta=1, isMaster=True, ips=[])
            if (self._flags / _KEY_SCOPE).exists():
                result["permissions"]["Wallet"] = ["AccountTransfer"]
        if (
            path in ("/v5/order/realtime", "/v5/execution/list")
            and not (self._flags / _REPORT).exists()
            and {"orderLinkId", "orderId"}.intersection(parse_qs(query))
        ):
            result["list"] = []
        return json.dumps({"retCode": 0, "result": result}).encode()


class _DemoStrategy(fixtures._OrderStrategy):
    environment = Environment.DEMO


class _DemoNative(NativeBybitRuntime):
    def __init__(self, node: TradingNode, strategy: NativeBybitStrategy, flags: Path) -> None:
        super().__init__(node, strategy, startup_timeout=2)
        self._flags = flags

    def _transport_connected(self) -> bool:
        return self._strategy.is_running and not (self._flags / _FAULT).exists()

    def prepare(self, record: CommandRecord, now_ns: int) -> NativeOrder:
        prepared = super().prepare(record, now_ns)
        if (self._flags / _LOSE_OWNERSHIP).exists():
            engine = postgres_service_engine(sys.argv[sys.argv.index("--postgres-service") + 1])
            try:
                fixtures._terminate_fixture_owner(engine, 0x4259444F)
            finally:
                engine.dispose()
        return prepared

    def send(self, order: NativeOrder) -> None:
        with (self._flags / _SEND_TRACE).open("a") as trace:
            trace.write("send\n")
        super().send(order)


def _new_runtime(
    flags: Path,
    binding: ProfileBinding,
    credential: BybitCredentialMaterial,
    symbols: tuple[str, ...],
    *,
    strategy_factory: Callable[[asyncio.AbstractEventLoop], NativeBybitStrategy] = _DemoStrategy,
) -> NativeBybitRuntime:
    assert binding.environment == "demo" and binding.expected_uid == _UID and symbols == ("BTCUSDT",)
    assert credential.api_key == _KEY and credential.api_secret.encode() == _SECRET
    with (flags / _RUNTIME).open("a") as trace:
        trace.write("start\n")
    loop = asyncio.get_running_loop()
    strategy = strategy_factory(loop)
    node = TradingNode(
        TradingNodeConfig(
            trader_id=TraderId("DEMO-001"),
            logging=LoggingConfig(log_level="OFF"),
            exec_engine=LiveExecEngineConfig(reconciliation=False, inflight_check_interval_ms=0),
            exec_clients={
                "BYBIT": SandboxExecutionClientConfig(
                    venue="BYBIT",
                    starting_balances=["100 USDT"],
                    base_currency="USDT",
                    book_type="L1_MBP",
                )
            },
            timeout_post_stop=0.01,
        ),
        loop=loop,
    )
    node.cache.add_instrument(fixtures._instrument())
    node.trader.add_strategy(strategy)
    node.add_exec_client_factory("BYBIT", SandboxLiveExecClientFactory)
    node.build()
    return _DemoNative(node, strategy, flags)


def _approval(**values: object) -> dict[str, object]:
    return {
        **fixtures._approval(),
        "environment": "demo",
        "session_id": _SESSION,
        "account_ref": "demo-alias-fixture",
        "profile_ref": _PROFILE,
        "request_id": _REQUEST,
        "taker_fee_ceiling": "0.0009",
        "expires_at_ms": time.time_ns() // 1_000_000 + 120_000,
        **values,
    }


def _receipt(
    origin: str, endpoint: Path, states: frozenset[str], *, previous: str | None = None, request_id: str = _REQUEST
) -> dict[str, object]:
    cutoff = time.monotonic() + 15
    with httpx.Client(base_url=origin, timeout=2, trust_env=False) as client:
        while time.monotonic() < cutoff:
            try:
                token = fetch_capability(endpoint, _SESSION, origin, environment="demo")
                if token != previous:
                    response = client.get(
                        f"/api/v1/demo/commands/{request_id}", headers={"Authorization": f"Bearer {token}"}
                    )
                    if response.status_code == 200 and (data := response.json())["state"] in states:
                        return data
            except (OSError, ValueError, httpx.TransportError):
                pass
            time.sleep(0.04)
    raise AssertionError("expected Demo command state was unavailable")


def test_demo_order_recovers_original_fill_without_rearming(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    database, engine = venue_storage
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="bqdt-", dir=Path("/tmp").resolve()) as local:
        endpoint = Path(local) / "private" / "observe.sock"
        worker_for = partial(_owner, endpoint=endpoint, port=port, frame=_frame(), script=__file__, flags=tmp_path)
        with worker_for(database, order=_approval()) as worker:
            initial = _until_demo(worker, lambda row: row.get("operator_order_outcome") is not None)[-1]
            assert initial["operator_order_outcome"] == "handed_off", initial.get("operator_order_reasons")
            with _drain_until_shutdown(worker) as receipt:
                pending = _receipt(origin, endpoint, frozenset({"dispatching"}))
                if isinstance(database, str):
                    competitor_flags = tmp_path / "other-owner"
                    competitor_flags.mkdir()
                    with _owner(
                        f"{database}-alias",
                        endpoint.with_name("other.sock"),
                        free_port(),
                        frame=_frame(),
                        flags=competitor_flags,
                    ) as competitor:
                        output, errors = competitor.communicate(timeout=_OWNER_TIMEOUT)
                        assert competitor.returncode == 1 and not output
                        assert errors == b"Demo reconciliation worker failed\n"
                token = fetch_capability(endpoint, _SESSION, origin, environment="demo")
                (tmp_path / _FAULT).touch()
                recovered = _receipt(origin, endpoint, frozenset({"reconciliation_required"}), previous=token)
                assert recovered["command_id"] == pending["command_id"]
                (tmp_path / _REPORT).touch()
                filled = _receipt(origin, endpoint, frozenset({"filled"}), previous=token)
                assert filled["command_id"] == pending["command_id"]
                assert (
                    filled["client_order_id"] == pending["client_order_id"] and filled["cumulative_filled"] == "0.001"
                )
                if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") == "1":
                    host = subprocess.run(
                        [
                            "node",
                            "apps/dsh-plugin/test/demo-observation-process.ts",
                            origin,
                            str(endpoint),
                            _SESSION,
                            _REQUEST,
                        ],
                        cwd=Path(__file__).resolve().parents[4],
                        env={"PATH": os.environ["PATH"]},
                        capture_output=True,
                        timeout=20,
                        check=False,
                    )
                    assert host.returncode == 0, host.stderr.decode()
            output, errors = receipt.result()
            assert worker.returncode == 0 and not errors
            assert any(json.loads(line).get("state") == "native_recovering" for line in output.splitlines())
        with worker_for(database, order=_approval()) as replay:
            _until_demo(replay, lambda row: row.get("ready") is True)
            with _drain_until_shutdown(replay) as replay_logs:
                assert _receipt(origin, endpoint, frozenset({"filled"})) == filled
            assert replay.returncode == 0 and not replay_logs.result()[1]
    assert (tmp_path / _RUNTIME).read_text().splitlines() == ["start"]
    assert (tmp_path / _SEND_TRACE).read_text().splitlines() == ["send"]
    with engine.connect() as db:
        assert db.execute(text("SELECT environment, state FROM execution_commands")).all() == [("demo", "filled")]
        assert db.execute(
            text("SELECT not_rejected, rejected FROM runtime_order_totals WHERE environment='demo'")
        ).fetchone() == (1, 0)


@pytest.mark.parametrize("venue_storage", ["postgres"], indirect=True)
def test_demo_owner_loss_after_prepare_fences_send_and_recovers_receipt(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    database, engine = venue_storage
    assert isinstance(database, str)
    (tmp_path / _LOSE_OWNERSHIP).touch()
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="bqdt-", dir=Path("/tmp").resolve()) as local:
        endpoint = Path(local) / "private" / "observe.sock"
        worker_for = partial(_owner, endpoint=endpoint, port=port, frame=_frame(), script=__file__, flags=tmp_path)
        with worker_for(database, order=_approval()) as lost:
            output, errors = lost.communicate(timeout=_OWNER_TIMEOUT)
            assert lost.returncode == 1 and errors == b"Demo reconciliation worker failed\n"
            assert any(json.loads(line).get("state") == "ownership_lost" for line in output.splitlines())
        assert not endpoint.exists()
        with engine.connect() as db:
            command, identity, state = db.execute(
                text("SELECT id, native_client_order_id, state FROM execution_commands")
            ).one()
            assert state == "dispatching"
        with worker_for(f"{database}-alias", order=_approval()) as replay:
            with _drain_until_shutdown(replay) as logs:
                receipt = _receipt(origin, endpoint, frozenset({"reconciliation_required"}))
                assert (receipt["command_id"], receipt["client_order_id"], receipt["cumulative_filled"]) == (
                    command,
                    identity,
                    "0",
                )
            assert replay.returncode == 0 and not logs.result()[1]
    assert (tmp_path / _RUNTIME).read_text().splitlines() == ["start"]
    assert not (tmp_path / _SEND_TRACE).exists()


def test_demo_order_denies_excessive_key_before_native_start(tmp_path: Path) -> None:
    database = _database(tmp_path)
    (tmp_path / _KEY_SCOPE).touch()
    with TemporaryDirectory(prefix="bqdt-", dir=Path("/tmp").resolve()) as local:
        endpoint = Path(local) / "private" / "observe.sock"
        with _owner(database, endpoint, free_port(), frame=_frame(), order=_approval(), script=__file__) as worker:
            output, errors = worker.communicate(timeout=20)
            assert worker.returncode == 1 and not output and errors == b"Demo reconciliation worker failed\n"
        assert not endpoint.exists() and not (tmp_path / _RUNTIME).exists()


def test_demo_order_requires_its_own_approval_and_fee_ceiling() -> None:
    parse = partial(
        OperatorOrder.parse,
        session_id=_SESSION,
        account_ref="demo-alias-fixture",
        profile_ref=_PROFILE,
        symbols=("BTCUSDT",),
    )
    frame = _approval()
    with pytest.raises(ValueError, match="operator_frame_scope_invalid"):
        parse(json.dumps(frame).encode(), environment="testnet")
    with pytest.raises(ValueError, match="demo_fee_outside_risk_buffer"):
        parse(json.dumps(_approval(taker_fee_ceiling="0.01")).encode(), environment="demo")


def test_demo_order_records_risk_veto_without_dispatch(tmp_path: Path) -> None:
    database = _database(tmp_path)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="bqdt-", dir=Path("/tmp").resolve()) as local:
        endpoint = Path(local) / "private" / "observe.sock"
        with _owner(
            database,
            endpoint,
            port,
            frame=_frame(),
            order=_approval(risk_policy=fixtures._approval(cap="5")["risk_policy"]),
            script=__file__,
        ) as worker:
            result = _until_demo(worker, lambda row: row.get("operator_order_outcome") is not None)[-1]
            assert result["operator_order_outcome"] == "risk_rejected"
            with _drain_until_shutdown(worker) as logs:
                assert _receipt(origin, endpoint, frozenset({"risk_rejected"}))["cumulative_filled"] == "0"
            assert worker.returncode == 0 and not logs.result()[1]
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("SELECT environment, state FROM execution_commands").fetchall() == [("demo", "risk_rejected")]
        assert db.execute("SELECT risk_rejections FROM runtime_order_totals WHERE environment='demo'").fetchone() == (
            1,
        )
        assert db.execute(
            "SELECT count(*) FROM command_events WHERE event_id='internal:native-handoff'"
        ).fetchone() == (0,)


if __name__ == "__main__":
    flags = Path(os.environ[_FLAGS_DIRECTORY])

    async def connect(url: str) -> WebSocketConnection:
        assert url == _WIRE
        return _DemoSocket(flags, first=False)

    main(
        transport=DemoReports(flags),
        connector=connect,
        lock_directory=flags / "account-locks",
        runtime_factory=lambda binding, credential, symbols: _new_runtime(flags, binding, credential, symbols),
    )
