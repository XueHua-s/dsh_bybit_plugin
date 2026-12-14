"""Verify signed cash attribution after a real native sandbox opening and a fixture venue close."""

import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import test_bybit_operator_order as order_fixture
from quant_data.migrations import upgrade_sqlite
from quant_data.native_strategy_store import NativeStrategyStore
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine.bybit_owner_bootstrap import main
from quant_engine.bybit_strategy_performance import strategy_performance
from quant_engine.research_testnet_feedback import TestnetFeedbackObserver as _FeedbackObserver
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_transaction_log import TRANSACTION_LOG_PATH
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from test_bybit_owner_process import _drain_until_shutdown, _native, _process, _until
from test_bybit_strategy_execution_process import _grant, _headers, _wait_filled
from test_bybit_strategy_plan_process import _StrategyTransport
from test_paper_capability_process import free_port
from test_research_approval_process import _approved_policy

_PATH = "/api/v1/testnet/strategy-performance"
_SESSION = "owner-fixture-session"
_STRATEGY = "/api/v1/testnet/strategy-requests"
_EXECUTION = "/api/v1/testnet/strategy-executions"
_SYMBOL = "BTCUSDT"
_REQUEST = "position-outcome-native"
_CLOSE_MARKER = "venue-close"


class _PerformanceTransport(_StrategyTransport):
    def __init__(self, close_marker: Path) -> None:
        self._close_marker = close_marker
        self._close_at: int | None = None

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        baseline = super().get(url, query, headers, timeout_seconds)
        if not url.endswith(("/wallet-balance", "/position/list", TRANSACTION_LOG_PATH)):
            return baseline
        now = int(headers["X-BAPI-TIMESTAMP"])
        cash, position, rows = self._venue_state(now)
        result = json.loads(baseline)["result"]
        args = parse_qs(query)
        if url.endswith("/wallet-balance"):
            equity = cash - (Decimal(1000) * Decimal(str(position["size"])) if position is not None else 0)
            wallet = result["list"][0]
            wallet.update(totalEquity=str(equity), totalAvailableBalance=str(cash))
            wallet["coin"][0].update(
                walletBalance=str(cash), equity=str(equity), usdValue=str(equity), unrealisedPnl=str(equity - cash)
            )
        elif url.endswith(TRANSACTION_LOG_PATH):
            first, last = int(args["startTime"][0]), int(args["endTime"][0])
            result["list"] = [row for stamp, row in rows if first <= stamp <= last]
        elif args.get("settleCoin") == ["USDT"] and position is not None:
            result["list"] = [position]
        return json.dumps({"retCode": 0, "result": result}).encode()

    def _venue_state(self, now: int) -> tuple[Decimal, dict[str, object] | None, list[tuple[int, dict[str, str]]]]:
        settled = order_fixture._SETTLEMENT
        if settled is None:
            return Decimal(100), None, []
        _, fill = settled
        opened = int(str(fill["execTime"]))
        if self._close_at is None and self._close_marker.exists():
            self._close_at = max(opened + 3, now + 3)
        qty, price = Decimal(str(fill["execQty"])), Decimal(str(fill["execPrice"]))
        fee = Decimal(str(fill["execFee"]))
        after_open = Decimal(100) - fee
        common = {"category": "linear", "currency": "USDT", "symbol": _SYMBOL, "qty": str(qty)}
        opening = {
            **common,
            "id": "ledger-open",
            "tradeId": str(fill["execId"]),
            "orderId": str(fill["orderId"]),
            "orderLinkId": str(fill["orderLinkId"]),
            "type": "TRADE",
            "side": "Buy",
            "size": str(qty),
            "tradePrice": str(price),
            "cashFlow": "0",
            "funding": "",
            "fee": format(fee, "f"),
            "change": format(-fee, "f"),
            "cashBalance": str(after_open),
            "transactionTime": str(opened),
        }
        rows = [(opened, opening)]
        position: dict[str, object] = {
            "symbol": _SYMBOL,
            "side": "Buy",
            "size": str(qty),
            "avgPrice": str(price),
            "markPrice": str(price - 1000),
            "leverage": "1",
            "liqPrice": "5000",
            "positionStatus": "Normal",
            "updatedTime": str(opened),
            "positionIdx": 0,
            "isReduceOnly": False,
        }
        after_funding = after_open - Decimal("0.004")
        gain = qty * 1000
        closing_fee = Decimal("0.0021")
        after_close = after_funding + gain - closing_fee
        if self._close_at is not None:
            funded, closed = self._close_at - 1, self._close_at
            settlement = {
                **common,
                "id": "ledger-fund",
                "type": "SETTLEMENT",
                "side": "Buy",
                "size": str(qty),
                "tradePrice": str(price),
                "cashFlow": "0",
                "funding": "-0.004",
                "fee": "0",
                "change": "-0.004",
                "cashBalance": str(after_funding),
                "transactionTime": str(funded),
            }
            closing = {
                **common,
                "id": "ledger-close",
                "tradeId": "manual-fill",
                "orderId": "manual-venue-order",
                "orderLinkId": "",
                "type": "TRADE",
                "side": "Sell",
                "size": "0",
                "tradePrice": str(price + 1000),
                "cashFlow": str(gain),
                "funding": "",
                "fee": str(closing_fee),
                "change": str(gain - closing_fee),
                "cashBalance": str(after_close),
                "transactionTime": str(closed),
            }
            rows.extend(((funded, settlement), (closed, closing)))
            if now >= closed:
                return after_close, None, rows
            if now >= funded:
                return after_funding, position, rows
        return (after_open, position, rows) if now >= opened else (Decimal(100), None, rows)


def _poll(
    client: httpx.Client,
    start: int,
    headers: dict[str, str],
    matches: Callable[[dict[str, object]], bool],
    *,
    uncovered_tail_ms: int = 0,
) -> dict[str, object]:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        end = time.time_ns() // 1_000_000 + uncovered_tail_ms
        response = client.get(_PATH, params={"symbol": _SYMBOL, "start_ms": start, "end_ms": end}, headers=headers)
        assert response.status_code == 200, response.text
        result = response.json()
        if matches(result):
            return result
        time.sleep(0.07)
    raise AssertionError("the signed position outcome never arrived")


def _verify_host(origin: str, observation: Path, start: int, end: object) -> None:
    if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1":
        return
    result = subprocess.run(
        [
            "node",
            "apps/dsh-plugin/test/testnet-strategy-performance-process.ts",
            origin,
            str(observation),
            _SESSION,
            str(start),
            str(end),
            _REQUEST,
        ],
        cwd=Path(__file__).resolve().parents[4],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0 and result.stdout == b"testnet_strategy_performance_host_ok\n", result.returncode


def test_native_position_cash_mark_funding_and_restore(
    venue_storage: tuple[Path | str, Engine], tmp_path: Path
) -> None:
    database, engine = venue_storage
    policy = _approved_policy(database)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bqpp-", dir=Path("/tmp").resolve()) as directory:
        observe = Path(directory) / "private" / "observe.sock"
        propose = observe.with_name("propose.sock")
        marker = observe.with_name(_CLOSE_MARKER)
        with (
            _process(
                database,
                "--native-symbol",
                _SYMBOL,
                "--status-capability-socket",
                str(observe),
                "--status-port",
                str(port),
                "--strategy-proposal-socket",
                str(propose),
                script=__file__,
                extra_frames=(("--strategy-policy-fd", policy), ("--strategy-execution-fd", _grant())),
            ) as owner,
            httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
        ):
            _until(
                owner, lambda item: item["equity_history_ready"] is True and item["native_node_state"] == "connected"
            )
            with _drain_until_shutdown(owner) as captured:
                read_headers, write_headers = _headers(observe, origin), _headers(propose, origin)
                start = time.time_ns() // 1_000_000
                query = {"symbol": _SYMBOL, "start_ms": start, "end_ms": start + 2000}
                assert client.get(_PATH, params=query).status_code == 401
                assert client.get(_PATH, params=query, headers=write_headers).status_code == 401
                assert client.get(_PATH, params={**query, "end_ms": start}, headers=read_headers).status_code == 422
                assert client.post(_PATH, params=query, headers=read_headers).status_code == 405
                request = {"request_id": _REQUEST}
                assert (
                    client.post(
                        _STRATEGY,
                        json={**request, "symbols": [_SYMBOL], "entry_revision": 0},
                        headers=write_headers,
                    ).status_code
                    == 202
                )
                _wait_filled(client, request, read_headers)
                (leg,) = client.get(_EXECUTION, params=request, headers=read_headers).json()["legs"]
                assert not _poll(client, start, read_headers, lambda data: data["open_position_seen"] is True)[
                    "closed_positions"
                ]
                time.sleep(0.2)  # Keep an open signed mark across at least the next two reconciliations.
                marker.touch()
                # A reconciliation can cover the request timestamp before the server reads it.
                # Extend beyond the 3 s HTTP timeout to exercise a single uncovered tail.
                reported = _poll(
                    client, start, read_headers, lambda data: bool(data["closed_positions"]), uncovered_tail_ms=5_000
                )
                assert reported["gap_count"] == 1 and not reported["read_limit_reached"]
                assert (
                    reported["unattributed_closures"],
                    reported["ambiguous_movements"],
                    reported["open_position_seen"],
                ) == (0, 0, False)
                positions = reported["closed_positions"]
                assert isinstance(positions, list)
                (position,) = positions
                gain, fee = Decimal(leg["filled_quantity"]) * 1000, Decimal(leg["fee_usdt"])
                assert position["strategy"] == leg["strategy"] and position["evaluation_ref"] == leg["evaluation_ref"]
                assert position["opening_request_id"] == _REQUEST and position["side"] == "long"
                assert Decimal(position["gross_pnl_usdt"]) == gain and position["funding_usdt"] == "-0.004"
                assert Decimal(position["fees_usdt"]) == fee + Decimal("0.0021")
                assert Decimal(position["net_pnl_usdt"]) == gain - fee - Decimal("0.0061")
                assert position["mark_samples"] >= 1 and Decimal(position["sampled_drawdown_usdt"]) >= fee + gain
                assert position["opening_regime"] == leg["regime"]
                assert Decimal(position["entry_notional_usdt"]) == Decimal(leg["filled_quantity"]) * Decimal(
                    leg["average_fill_price"]
                )
                assert Decimal(position["entry_slippage_bps"]).quantize(Decimal("0.00000001")) == Decimal(
                    leg["slippage_bps"]
                )
                assert not any(
                    value in json.dumps(reported) for value in ("manual-fill", "manual-venue-order", "ledger-open")
                )
                result_end = reported["end_ms"]
                assert isinstance(result_end, int)
                observer = _FeedbackObserver(observe, origin)
                observation = observer.read(_SESSION, _SYMBOL, start, result_end)
                assert observation.model_dump(mode="json")["closed_positions"] == positions
                cutoff = position["opened_at_ms"] + 1
                assert not observer.read(_SESSION, _SYMBOL, cutoff, result_end).closed_positions
                carried = observer.read(_SESSION, _SYMBOL, cutoff, result_end, start)
                assert (
                    carried.opened_since_ms == start
                    and carried.model_dump(mode="json")["closed_positions"] == positions
                )
                _verify_host(origin, observe, cutoff, result_end)
            _, diagnostics = captured.result()
            assert owner.returncode == 0 and not diagnostics
    end = int(str(reported["end_ms"]))
    pool = engine
    if isinstance(database, Path):
        engine.dispose()
        backup = upgrade_sqlite(database)
        restored = restore_sqlite(backup.backup, tmp_path / "recovered.sqlite", backup.backup_sha256)
        pool = create_engine(f"sqlite:///{restored}")
    try:
        recovered = strategy_performance(
            NativeStrategyStore(sessionmaker(pool), _SESSION, reversals=True), _SESSION, _SYMBOL, start, end
        )
        assert recovered.model_dump()["closed_positions"] == reported["closed_positions"]
        with pool.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 1
    finally:
        if pool is not engine:
            pool.dispose()


if __name__ == "__main__":
    marker_path = Path(sys.argv[sys.argv.index("--status-capability-socket") + 1]).with_name(_CLOSE_MARKER)

    def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
        return BybitReadOnlyProvider(resolver, _PerformanceTransport(marker_path))

    main(
        provider_factory=_provider,
        stream_factory=order_fixture._create_stream,
        native_factory=lambda binding, credentials, symbols: _native(
            binding,
            credentials,
            symbols,
            strategy_factory=order_fixture._OrderStrategy,
            instrument=order_fixture._instrument(),
        ),
    )
