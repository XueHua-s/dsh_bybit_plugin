"""Exercise the replay contract with timed market data and a real offline engine."""

import json
import os
import subprocess
import sys
import threading
from decimal import Decimal
from pathlib import Path
from time import time_ns

import pytest
import uvicorn
from market_http_fixture import MARKET_CAPABILITY, create_test_app, market_client
from pydantic import ValidationError
from quant_engine.local_capability import LocalCapabilityBroker
from quant_engine.research_evaluation import EvaluationReport
from quant_engine.research_history import HistoricalInput, _strategy_steps, run_historical_experiment
from quant_engine.research_strategy_api import load_strategy_datasets
from quant_engine.research_venue_archive import write_venue_archive
from quant_engine.research_venue_datasets import load_venue_datasets
from quant_engine.service import EngineService
from quant_execution.bybit_klines import HOUR_MS, WINDOW
from test_paper_capability_process import free_port
from test_research_venue_replay import _archive as venue_archive
from test_research_venue_replay import _spec as venue_spec
from test_service import Socket

_START = 1_700_006_400_000


def _input(*, historical_bars: int = 30, holdout_bars: int = 30, fold_bars: int = 30) -> dict[str, object]:
    first = _START // (8 * HOUR_MS) * 8 * HOUR_MS
    count = WINDOW + 1 + historical_bars + holdout_bars + 2 * fold_bars + 1
    candles = []
    for index in range(count):
        price = Decimal(100) + Decimal(min(index, 155) - max(index - 155, 0)) / 10
        candles.append(
            {
                "start_ms": first + index * HOUR_MS,
                "open": str(price),
                "high": str(price + 1),
                "low": str(price - 1),
                "close": str(price),
                "volume": "400",
            }
        )
    return {
        "format_version": 1,
        "symbol": "BTCUSDT",
        "dataset_version": "mock-hourly-replay",
        "source": "offline_fixture",
        "funding_interval_hours": 8,
        "funding": [{"timestamp_ms": first + index * HOUR_MS, "rate": "0.0002"} for index in range(0, count, 8)],
        "candles": candles,
        "instrument": {
            "price_increment": "0.1",
            "size_increment": "0.001",
            "min_quantity": "0.001",
            "max_quantity": "100",
            "min_notional": "5",
        },
        "costs": {
            "initial_cash": "1000",
            "taker_fee_bps": "6",
            "maker_fee_bps": "2",
            "half_spread_bps": "3",
            "slippage_bps": "1",
            "market_impact_bps": "1",
            "depth_fraction": "0.001",
            "max_depth_quantity": "0.4",
            "exposure_fraction": "0.5",
            "delay_hours": 1,
        },
        "splits": {
            "historical_bars": historical_bars,
            "holdout_bars": holdout_bars,
            "fold_bars": fold_bars,
            "folds": 2,
        },
    }


@pytest.mark.parametrize("strategy_id", ["sma_cross", "multi_timeframe_momentum"])
def test_causal_replay_uses_prior_closed_signals_and_complete_funding_grid(strategy_id: str) -> None:
    schema = HistoricalInput.model_json_schema()
    assert schema["$defs"]["_Candle"]["properties"]["open"]["type"] == "string"
    data = _input()
    baseline = HistoricalInput.model_validate(data)
    index = WINDOW + 1
    candles = data["candles"]
    assert isinstance(candles, list)
    candles[index].update({"high": "100000", "close": "99999", "volume": "0"})
    changed = HistoricalInput.model_validate(data)
    original, _ = _strategy_steps(baseline, strategy_id)
    mutated, _ = _strategy_steps(changed, strategy_id)
    assert original[index] == mutated[index]
    assert original[index + 1].target == mutated[index + 1].target
    assert mutated[index + 1].quote.size == 0
    funding = data["funding"]
    assert isinstance(funding, list)
    funding.pop(12)
    with pytest.raises(ValidationError, match="historical_funding_coverage_incomplete"):
        HistoricalInput.model_validate(data)


def test_replay_retains_deterministic_fill_trace_and_disjoint_test_windows() -> None:
    job = HistoricalInput.model_validate(_input())
    result = run_historical_experiment(job, "sma_cross")
    assert result == run_historical_experiment(job, "sma_cross")
    windows = result["windows"]
    assert isinstance(windows, list)
    assert [row["phase"] for row in windows] == ["backtest", "out_of_sample", "walk_forward", "walk_forward", "native"]
    assert all(windows[index]["end_ms"] == windows[index + 1]["start_ms"] for index in range(3))
    assert all(row["train_end_ms"] < row["start_ms"] for row in windows[2:4])
    assert [row["samples"] for row in windows] == [30, 30, 30, 30, 120]
    assert windows[-1]["metrics"]["partial_orders"] > 0
    assert windows[-1]["metrics"]["commission_usdt"] > 0
    assert windows[-1]["metrics"]["execution_friction_usdt"] > 0
    assert windows[-1]["metrics"]["modeled_slippage_usdt"] > 0
    assert all(row["metrics"]["hourly_return_samples"] == row["samples"] for row in windows)
    assert all(row["metrics"]["hourly_expected_shortfall_95"] >= row["metrics"]["hourly_var_95"] for row in windows)
    assert all("closed_position_episodes" in row["metrics"] for row in windows)
    trace = result["final_trace"]
    assert isinstance(trace, dict)
    fills = trace["fills"]
    assert isinstance(fills, list)
    assert fills[0]["timestamp_ns"] == windows[0]["start_ms"] * 1_000_000
    assert {fill["side"] for fill in fills} == {"BUY", "SELL"}


def test_research_cli_emits_draft_and_holds_paper_gate(tmp_path: Path) -> None:
    dataset, isolation = tmp_path / "dataset.json", tmp_path / "isolated.json"
    dataset.write_text(json.dumps(_input()), encoding="utf-8")
    isolation.write_text(
        json.dumps(
            {
                "artifact_sha256": "a" * 64,
                "runtime_sha256": "b" * 64,
                "finished_at_ms": _START,
                "credential_free": True,
                "network_disabled": True,
                "passed": True,
            }
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "quant_engine.research_cli",
            "replay",
            "--input",
            str(dataset),
            "--strategy-id",
            "sma_cross",
            "--isolation-receipt",
            str(isolation),
            "--confidence",
            "0.6",
            "--regime",
            "trend_up",
            "--hypothesis",
            "A synthetic fixture with a trend reversal",
        ],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode()
    data = json.loads(result.stdout)
    draft = EvaluationReport.model_validate(data["evaluation"])
    assert draft.native is not None and draft.native.trades > 0
    assert draft.out_of_sample is not None and draft.out_of_sample.samples == 30
    assert draft.native.artifact_sha256 == data["windows"][-1]["artifact_sha256"]
    assert draft.paper is None
    with pytest.raises(ValueError, match="strategy_evaluation_incomplete"):
        draft.require_testnet_eligible(time_ns() // 1_000_000)


def test_strategy_tool_api_replays_same_archive_for_each_exact_version(tmp_path: Path) -> None:
    archive = tmp_path / "dataset.json"
    archive.write_text(json.dumps(_input()), encoding="utf-8")
    client = market_client(create_test_app(("BTCUSDT",), strategy_datasets=load_strategy_datasets([archive])))
    catalog = client.get("/api/v1/research/strategies")
    assert client.get("/api/v1/strategies").json() == catalog.json()
    assert catalog.status_code == 200
    data = catalog.json()["datasets"][0]
    assert data["source"] == "offline_fixture"
    assert len(catalog.json()["strategies"]) == 27
    details = client.get("/api/v1/research/strategies/sma_cross/0.1.0")
    assert details.status_code == 200
    detail = details.json()
    assert detail["current_status"] == "research" and detail["backtest_metrics"] == []
    assert detail["source_repository"] == "internal://bybit-quant"
    assert any(row == {"name": "fast", "value": 10.0} for row in detail["defaults"])
    assert client.get("/api/v1/research/strategies/sma_cross/9.9.9").status_code == 404

    dataset = data["dataset_version"]
    incompatible = client.post(
        "/api/v1/research/strategy-backtests",
        json={"dataset_version": dataset, "strategies": [{"strategy_id": "volume_profile", "version": "0.1.0"}]},
    )
    assert incompatible.status_code == 422 and incompatible.json()["detail"] == "strategy_dataset_incompatible"
    prefix = f"/api/v1/research/strategy-performance/{dataset}"
    assert client.get(f"{prefix}/sma_cross/0.1.0").status_code == 404
    refs = [{"strategy_id": key, "version": "0.1.0"} for key in ("sma_cross", "ts_momentum")]
    body = {"dataset_version": dataset, "strategies": refs}
    post = "/api/v1/research/strategy-backtests"
    assert client.post(post, json={**body, "path": "dataset.json"}).status_code == 422
    assert client.post(post, json={**body, "strategies": [refs[0], refs[0]]}).status_code == 422
    assert client.post(post, json={**body, "dataset_version": "unknown"}).status_code == 404
    assert client.post(post, content=b"x" * 8193).status_code == 413
    reply = client.post(post, json=body)
    assert reply.status_code == 200
    result = reply.json()
    assert result["research_only"] is True and result["deployment_eligible"] is False
    assert result["dataset"] == data
    left, right = result["replays"]
    assert (left["strategy_id"], right["strategy_id"]) == ("sma_cross", "ts_momentum")
    assert all(row["engine"] == "nautilus_trader" for row in (left, right))
    assert [
        (window["phase"], window["start_ms"], window["end_ms"], window["samples"]) for window in left["windows"]
    ] == [(window["phase"], window["start_ms"], window["end_ms"], window["samples"]) for window in right["windows"]]
    assert left["windows"][-1]["trace_sha256"] != right["windows"][-1]["trace_sha256"]
    assert any(row["name"] == "funding_cost_usdt" for row in left["windows"][-1]["metrics"])
    assert client.post(post, json=body).json() == result
    assert client.get(f"{prefix}/sma_cross/0.1.0").json()["replays"] == [left]
    assert client.get(f"{prefix}/ts_momentum/0.1.0").json()["replays"] == [right]


@pytest.mark.skipif(os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1", reason="requires built DSH Host")
def test_strategy_research_through_built_host(tmp_path: Path, market_socket: Path) -> None:
    archive = tmp_path / "dataset.json"
    archive.write_text(json.dumps(_input()), encoding="utf-8")
    recorded, assumptions = tmp_path / "recorded.json", tmp_path / "assumptions.json"
    events = venue_archive()
    write_venue_archive(events, recorded)
    assumptions.write_text(json.dumps(venue_spec()), encoding="utf-8")
    port = free_port()
    authority = f"127.0.0.1:{port}"
    broker = LocalCapabilityBroker(market_socket, MARKET_CAPABILITY, f"http://{authority}", environment="market")

    async def offline_connector(_url: str) -> Socket:
        return Socket()

    app = create_test_app(
        ("BTCUSDT",),
        authority=authority,
        broker=broker,
        strategy_datasets=load_strategy_datasets([archive]),
        venue_datasets=load_venue_datasets([(recorded, assumptions)]),
        service=EngineService(("BTCUSDT",), connector=offline_connector),
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    process = threading.Thread(target=server.run, daemon=True)
    process.start()
    try:
        for _ in range(200):
            if server.started:
                break
            threading.Event().wait(0.01)
        assert server.started
        result = subprocess.run(
            [
                "node",
                "apps/dsh-plugin/test/strategy-research-process.ts",
                f"http://127.0.0.1:{port}",
                "mock-hourly-replay",
                str(market_socket),
                events.dataset_version,
            ],
            env={"PATH": os.environ["PATH"]},
            cwd=Path(__file__).resolve().parents[4],
            capture_output=True,
            timeout=30,
            check=False,
        )
        assert result.returncode == 0, result.stderr.decode()
        assert b"strategy_host_research_ok" in result.stdout
    finally:
        server.should_exit = True
        process.join(timeout=4)
    assert not process.is_alive()
    assert not market_socket.exists()
