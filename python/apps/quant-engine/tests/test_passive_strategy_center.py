"""Expose independent tape windows and recover complete comparisons from SQLite."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from market_http_fixture import create_test_app, market_client
from quant_data.migrations import upgrade_sqlite
from quant_data.research_artifacts import ResearchArtifactStore
from quant_engine.research_history import HistoricalInput, HistoricalReplay
from quant_engine.research_passive_archive import write_passive_archive
from quant_engine.research_passive_datasets import PassiveDataset, load_passive_datasets
from test_passive_tape import _RECEIVED, _archive, _archive_depth, _archive_trade
from test_research_history import _input


def _files(tmp_path: Path) -> tuple[Path, Path]:
    tape = _archive(
        [
            _archive_depth(0, 30, snapshot=True),
            _archive_trade(50, "Sell", "100.0", "0.325"),
            _archive_depth(100, 31, snapshot=False),
            _archive_depth(200, 32, snapshot=False),
            _archive_trade(250, "Buy", "100.5", "0.050"),
            _archive_depth(300, 33, snapshot=False),
            _archive_depth(400, 34, snapshot=False),
            _archive_depth(500, 35, snapshot=False),
            _archive_depth(600, 36, snapshot=False),
            _archive_depth(700, 37, snapshot=False),
        ]
    )
    archive, settings = tmp_path / "tape.json", tmp_path / "spec.json"
    write_passive_archive(tape, archive)
    settings.write_text(
        json.dumps(
            {
                "instrument": {
                    "price_increment": "0.1",
                    "size_increment": "0.001",
                    "min_quantity": "0.001",
                    "max_quantity": "10",
                    "min_notional": "1",
                },
                "initial_cash": "1000",
                "exposure_fraction": "0.5",
                "maker_fee_bps": "2",
                "quote_budget_usdt": "5",
                "spread_ticks": 5,
                "grid_levels": 1,
                "refresh_ms": 50,
                "funding_interval_hours": 8,
                "settled_funding": [],
                "splits": {
                    "development_depth_records": 2,
                    "holdout_depth_records": 2,
                    "fold_depth_records": 2,
                    "folds": 2,
                },
            }
        )
    )
    return archive, settings


def test_strategy_center_compares_passive_windows_and_recovers_after_reopen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = _files(tmp_path)
    datasets = load_passive_datasets([files])
    db = tmp_path / "research.sqlite"
    with closing(sqlite3.connect(db)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(db)
    post = "/api/v1/research/strategy-backtests"
    refs = [{"strategy_id": identifier, "version": "0.1.0"} for identifier in ("grid", "market_making")]
    request = {"dataset_version": "fixture", "strategies": refs}
    with closing(ResearchArtifactStore(db)) as artifacts:
        client = market_client(create_test_app(("BTCUSDT",), venue_datasets=datasets, research_artifacts=artifacts))
        catalog = client.get("/api/v1/research/strategies").json()
        assert catalog["datasets"][0]["kind"] == "passive_tape"
        registered = {row["strategy_id"]: row for row in catalog["strategies"]}
        for ref in refs:
            row = registered[ref["strategy_id"]]
            assert row["version"] == ref["version"] and row["current_status"] == "research"
        mismatched = client.post(post, json=request | {"strategies": [{"strategy_id": "dca", "version": "0.1.0"}]})
        assert mismatched.status_code == 422
        comparison = client.post(post, json=request)
        assert comparison.status_code == 200, comparison.text
        report = comparison.json()
    assert report["research_only"] and not report["deployment_eligible"]
    assert report["dataset"]["depth_records"] == 8 and report["dataset"]["trades"] == 2
    grid, maker = report["replays"]
    assert [item["strategy_id"] for item in (grid, maker)] == ["grid", "market_making"]
    for replay in (grid, maker):
        windows = replay["windows"]
        assert [window["phase"] for window in windows] == [
            "backtest",
            "out_of_sample",
            "walk_forward",
            "walk_forward",
            "native",
        ]
        assert [window["samples"] for window in windows] == [2, 2, 2, 2, 8]
        assert [window["start_ms"] - _RECEIVED // 1_000_000 for window in windows] == [0, 200, 400, 600, 0]
        assert [window["end_ms"] - _RECEIVED // 1_000_000 for window in windows] == [200, 400, 600, 2000, 2000]
    grid_metrics = [{row["name"]: row["value"] for row in window["metrics"]} for window in grid["windows"]]
    assert [row["filled_orders"] for row in grid_metrics] == [1, 0, 0, 0, 2]

    def no_new_run(*_: object) -> None:
        pytest.fail("Persisted report lookup launched Nautilus")

    monkeypatch.setattr(PassiveDataset, "compare", no_new_run)
    with closing(ResearchArtifactStore(db)) as reopened:
        client = market_client(
            create_test_app(("BTCUSDT",), venue_datasets=load_passive_datasets([files]), research_artifacts=reopened)
        )
        assert client.post(post, json=request).json() == report
        for ref, replay in zip(refs, report["replays"], strict=True):
            recovered = client.get(f"/api/v1/research/strategy-performance/fixture/{ref['strategy_id']}/0.1.0")
            assert recovered.status_code == 200 and recovered.json() == report | {"replays": [replay]}
    with closing(sqlite3.connect(db)) as connection:
        raw = connection.execute("SELECT document_json FROM strategy_backtest_results").fetchall()
    assert len(raw) == 2
    traces = {
        json.loads(document)["replay"]["strategy_id"]: json.loads(document)["native_trace"] for (document,) in raw
    }
    assert {fill["side"] for fill in traces["grid"]["fills"]} == {"BUY", "SELL"}


def test_passive_tape_rejects_incomplete_splits_and_hourly_replay(tmp_path: Path) -> None:
    archive, settings = _files(tmp_path)
    bad_spec = json.loads(settings.read_text())
    bad_spec["splits"]["folds"] = 3
    settings.write_text(json.dumps(bad_spec))
    with pytest.raises(ValueError, match="invalid_passive_dataset"):
        load_passive_datasets([(archive, settings)])
    with pytest.raises(ValueError, match="passive_strategy_requires_order_tape"):
        HistoricalReplay(HistoricalInput.model_validate(_input()), "grid")
