"""Exercise pair discovery, exact report lookup, and durable two-leg traces."""

import json
from contextlib import closing
from pathlib import Path

import pytest
from market_http_fixture import create_test_app, market_client
from quant_data.research_artifacts import ResearchArtifactStore
from quant_engine.bybit_operator_frame import require_object
from quant_engine.research_history import artifact_digest
from quant_engine.research_pair_datasets import PairDataset, load_pair_datasets
from quant_engine.research_strategy_api import load_strategy_datasets
from quant_execution.bybit_klines import HOUR_MS
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_research_history import _input
from test_research_pair import _pair


def test_pair_center_keeps_ordered_legs_and_reopens_native_evidence(
    venue_storage: tuple[Path | str, Engine], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target, engine = venue_storage
    archive = tmp_path / "pair.json"
    document = _pair()
    archive.write_text(json.dumps(document))
    pair_datasets = load_pair_datasets([archive])
    single = tmp_path / "single.json"
    single.write_text(json.dumps(_input()))
    single_datasets = load_strategy_datasets([single])
    post = "/api/v1/research/strategy-backtests"
    ref = {"strategy_id": "statistical_arbitrage", "version": "0.1.0"}
    request = {"dataset_version": "pair-native-fixture", "strategies": [ref]}
    detail = "/api/v1/research/strategies/statistical_arbitrage/0.1.0"
    get = "/api/v1/research/strategy-performance/pair-native-fixture/statistical_arbitrage/0.1.0"
    with closing(ResearchArtifactStore(target)) as artifacts:
        client = market_client(
            create_test_app(
                ("BTCUSDT",),
                pair_datasets=pair_datasets,
                strategy_datasets=single_datasets,
                research_artifacts=artifacts,
            )
        )
        catalog = client.get("/api/v1/research/strategies").json()
        assert catalog["strategies"][-1]["strategy_id"] == ref["strategy_id"]
        assert client.get(detail).json()["current_status"] == "research"
        assert client.get(get).status_code == 404
        single_pair = client.post(post, json=request | {"dataset_version": single_datasets[0][1].dataset_version})
        assert single_pair.status_code == 422
        unpaired = client.post(post, json=request | {"strategies": [ref | {"strategy_id": "sma_cross"}]})
        assert unpaired.status_code == 422
        result = client.post(post, json=request)
        assert result.status_code == 200, result.text
        report = result.json()

    manifest, windows = report["dataset"], report["replays"][0]["windows"]
    assert manifest == catalog["datasets"][-1]
    assert manifest["kind"] == "paired_candles"
    assert (manifest["symbol"], manifest["hedge_symbol"]) == ("BTCUSDT", "ETHUSDT")
    assert manifest["dependent_data_sha256"] != manifest["hedge_data_sha256"]
    assert report["research_only"] and not report["deployment_eligible"]
    assert [row["samples"] for row in windows] == [30, 30, 30, 30, 120]
    assert windows[-1]["train_end_ms"] == windows[0]["train_end_ms"] == windows[1]["train_end_ms"]
    assert all(row["train_end_ms"] == row["start_ms"] - HOUR_MS for row in windows[2:4])
    metrics = {row["name"]: row["value"] for row in windows[-1]["metrics"]}
    assert metrics["pair_qualified"] is True and metrics["cointegration_p_value"] < 0.05
    assert metrics["filled_orders"] == 28 and metrics["terminal_imbalance"] is False
    assert metrics["terminal_dependent_quantity"] == metrics["terminal_hedge_quantity"] == 0

    def no_new_run(*_: object) -> None:
        pytest.fail("Retained report lookup relaunched the pair replay")

    monkeypatch.setattr(PairDataset, "compare", no_new_run)
    with closing(ResearchArtifactStore(target)) as artifacts:
        resumed = market_client(
            create_test_app(("BTCUSDT",), pair_datasets=load_pair_datasets([archive]), research_artifacts=artifacts)
        )
        assert resumed.get(get).json() == resumed.post(post, json=request).json() == report
        require_object(document["parameters"])["entry_z"] = 1.9
        archive.write_text(json.dumps(document))
        changed = market_client(
            create_test_app(("BTCUSDT",), pair_datasets=load_pair_datasets([archive]), research_artifacts=artifacts)
        )
        assert changed.get(get).status_code == 404
    with engine.connect() as connection:
        raw = connection.scalars(text("SELECT document_json FROM strategy_backtest_results")).one()
    saved = json.loads(raw)
    trace = saved["native_trace"]
    assert artifact_digest(trace) == windows[-1]["trace_sha256"]
    assert [leg["symbol"] for leg in saved["assumptions"]["legs"]] == ["BTCUSDT", "ETHUSDT"]
    assert {fill["symbol"] for fill in trace["fills"]} == {"BTCUSDT", "ETHUSDT"}
