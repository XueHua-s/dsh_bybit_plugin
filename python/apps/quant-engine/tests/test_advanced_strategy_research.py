"""Verify advanced research strategies from native fills through persisted reports."""

import json
import sqlite3
from contextlib import closing
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import pytest
from market_http_fixture import create_test_app, market_client
from quant_data.migrations import upgrade_sqlite
from quant_data.research_artifacts import ResearchArtifactStore
from quant_engine.research_history import HistoricalInput, HistoricalReplay, ResearchDraft, run_historical_experiment
from quant_engine.research_strategy_api import load_strategy_datasets
from quant_execution.bybit_klines import HOUR_MS
from test_research_history import _input as candle_fixture


def test_dca_buys_an_equal_budget_at_causal_slots_with_native_partial_fills() -> None:
    source = candle_fixture()
    baseline = HistoricalInput.model_validate(source)
    candles, costs = source["candles"], source["costs"]
    assert isinstance(candles, list) and isinstance(costs, dict)
    first = baseline.first_replay_index
    candles[first + 11]["volume"] = "0"
    costs.update(depth_fraction="0.00025", max_depth_quantity="0.1")
    job = HistoricalInput.model_validate(source)
    method = HistoricalReplay(job, "dca")
    schedule = method.assumptions()["contribution_schedule"]
    assert isinstance(schedule, dict)
    budget = Decimal(schedule["installment_budget_usdt"])
    assert budget * 6 <= job.costs.initial_cash * job.costs.exposure_fraction
    assert job.costs.initial_cash * job.costs.exposure_fraction - budget * 6 < Decimal("0.00000006")
    windows = tuple(method.measure_partitions())
    assert [window.signal_ready_samples for window, _ in windows] == [3, 3, 3, 3, 6]
    terminal, native = windows[-1]
    expected = [job.candles[first + offset].start_ms for offset in (0, 24, 36, 48, 60)]
    assert [order.timestamp_ns // 1_000_000 for order in native.orders] == expected
    assert all(order.side == "BUY" and 0 < order.filled < order.requested for order in native.orders)
    assert all(fill.quantity * fill.price + fill.commission <= budget for fill in native.fills)
    assert all(mark.position >= 0 for mark in native.marks)
    assert any(mark.funding_cost != 0 for mark in native.marks)
    assert native.marks[-1].position == sum(fill.quantity for fill in native.fills)
    assert native.marks[-1].timestamp_ns == terminal.end_ms * 1_000_000
    assert [right - left for left, right in pairwise(expected)] == [24 * HOUR_MS, *([12 * HOUR_MS] * 3)]


def test_dca_maximum_orders_follow_quote_budget_without_drifting_with_price() -> None:
    job = HistoricalInput.model_validate(candle_fixture())
    method = HistoricalReplay(job, "dca", {"installments": 2, "interval_hours": 12, "max_exposure": 0.1})
    _, run = tuple(method.measure_partitions())[-1]
    budget = job.costs.initial_cash * job.costs.exposure_fraction * Decimal("0.1") / 2
    assert len(run.orders) == len(run.fills) == 2
    assert run.fills[0].price < run.fills[1].price and run.orders[0].requested > run.orders[1].requested
    for order, fill in zip(run.orders, run.fills, strict=True):
        assert order.requested == order.filled
        cost = fill.quantity * fill.price + fill.commission
        assert 0 <= budget - cost < fill.price * job.instrument.size_increment * Decimal("1.01")
    with pytest.raises(ValueError, match="dca_requires_offline_research"):
        run_historical_experiment(job, "dca", draft=ResearchDraft("fixture", {}, 0.9, []))


def test_strategy_center_compares_dca_and_ensemble_and_recovers_reports(tmp_path: Path) -> None:
    data = tmp_path / "advanced.json"
    data.write_text(json.dumps(candle_fixture()))
    datasets = load_strategy_datasets([data])
    version = datasets[0][1].dataset_version
    database = tmp_path / "research.sqlite"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(database)
    refs = [{"strategy_id": strategy, "version": "0.1.0"} for strategy in ("dca", "ensemble")]
    body = {"dataset_version": version, "strategies": refs}
    saved = ResearchArtifactStore(database)
    try:
        api = market_client(create_test_app(("BTCUSDT",), strategy_datasets=datasets, research_artifacts=saved))
        response = api.post("/api/v1/research/strategy-backtests", json=body)
        assert response.status_code == 200, response.text
        record = response.json()
        assert record["research_only"] is True and record["deployment_eligible"] is False
        for replay, ref in zip(record["replays"], refs, strict=True):
            assert replay["strategy_id"] == ref["strategy_id"]
            assert replay["windows"][-1]["phase"] == "native"
            assert any(row["name"] == "filled_orders" and row["value"] > 0 for row in replay["windows"][-1]["metrics"])
    finally:
        saved.close()
    reopened = ResearchArtifactStore(database)
    try:
        api = market_client(create_test_app(("BTCUSDT",), strategy_datasets=datasets, research_artifacts=reopened))
        for row in record["replays"]:
            loaded = api.get(f"/api/v1/research/strategy-performance/{version}/{row['strategy_id']}/0.1.0")
            assert loaded.status_code == 200
            assert loaded.json()["replays"] == [row]
    finally:
        reopened.close()
