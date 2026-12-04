"""Native backtest reports survive an exact recipe restart on either research database."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest
from alembic import command
from fastapi.testclient import TestClient
from market_http_fixture import create_test_app, market_client
from quant_data.migrations import migration_config, upgrade_sqlite
from quant_data.research_artifacts import CANDIDATE_VALIDATION_REVISION, ResearchArtifactStore
from quant_data.sqlite_recovery import restore_sqlite
from quant_data.strategy_backtest_store import STRATEGY_BACKTEST_REVISION
from quant_engine.research_history import artifact_digest
from quant_engine.research_strategy_api import load_strategy_datasets
from quant_engine.research_venue_archive import write_venue_archive
from quant_engine.research_venue_datasets import load_venue_datasets
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from test_research_history import _input as candle_input
from test_research_venue_replay import _archive as observation_archive
from test_research_venue_replay import _spec as venue_settings

_RUN = "/api/v1/research/strategy-backtests"
_REPORT = "/api/v1/research/strategy-performance"
_TABLE = "strategy_backtest_results"


def _request(dataset: str, *names: str) -> dict[str, object]:
    return {"dataset_version": dataset, "strategies": [{"strategy_id": name, "version": "0.1.0"} for name in names]}


def test_native_reports_survive_restart_and_scope_changed_costs(
    venue_storage: tuple[Path | str, Engine], tmp_path: Path
) -> None:
    target, engine = venue_storage
    candles, capture, settings = (tmp_path / name for name in ("candles.json", "capture.json", "assumptions.json"))
    candles.write_text(json.dumps(candle_input()))
    archive = observation_archive()
    write_venue_archive(archive, capture)
    spec = venue_settings()
    settings.write_text(json.dumps(spec))
    candle_datasets = load_strategy_datasets([candles])
    candle_version = candle_datasets[0][1].dataset_version
    event_version = archive.dataset_version

    def open_client(store: ResearchArtifactStore) -> TestClient:
        return market_client(
            create_test_app(
                ("BTCUSDT",),
                strategy_datasets=candle_datasets,
                venue_datasets=load_venue_datasets([(capture, settings)]),
                research_artifacts=store,
            )
        )

    requests = (
        (_request(candle_version, "sma_cross"), candle_version, "sma_cross"),
        (_request(event_version, "funding_basis", "order_book_imbalance"), event_version, "funding_basis"),
    )
    store = ResearchArtifactStore(target)
    observed = []
    try:
        api = open_client(store)
        for body, dataset, strategy in requests:
            url = f"{_REPORT}/{dataset}/{strategy}/0.1.0"
            assert api.get(url).status_code == 404
            response = api.post(_RUN, json=body)
            assert response.status_code == 200, response.text
            observed.append((body, response.json(), url, api.get(url).content))
    finally:
        store.close()

    with engine.connect() as connection:
        records = [json.loads(blob) for blob in connection.scalars(text(f"SELECT document_json FROM {_TABLE}"))]
    assert len(records) == 3
    for row in records:
        trace = row["native_trace"]
        assert trace["orders"] and trace["fills"] and trace["marks"]
        assert artifact_digest(trace) == row["replay"]["windows"][-1]["trace_sha256"]
        assert row["assumptions"]["costs"]["taker_fee_bps"] == "6"
        assert ("decisions" in trace) == (row["dataset"].get("kind") == "market_events")

    restarted = ResearchArtifactStore(target)
    try:
        api = open_client(restarted)
        for body, study, url, retained in observed:
            assert api.get(url).status_code == 200
            assert api.get(url).content == retained
            assert api.post(_RUN, json=body).json() == study

        revised = spec["costs"]
        assert isinstance(revised, dict)
        revised["slippage_bps"] = "5"
        settings.write_text(json.dumps(spec))
        changed = open_client(restarted)
        event_url = observed[-1][2]
        assert changed.get(event_url).status_code == 404
        rereplayed = changed.post(_RUN, json=_request(event_version, "funding_basis"))
        assert rereplayed.status_code == 200
        assert rereplayed.json()["dataset"]["assumptions_sha256"] != observed[-1][1]["dataset"]["assumptions_sha256"]
        assert api.get(event_url).content == observed[-1][3]
    finally:
        restarted.close()
    with engine.connect() as connection:
        assert connection.scalar(text(f"SELECT COUNT(*) FROM {_TABLE}")) == 4


def test_recorded_comparison_replays_by_id_without_the_original_configuration(
    venue_storage: tuple[Path | str, Engine], tmp_path: Path
) -> None:
    target, _ = venue_storage
    candles = tmp_path / "comparison.json"
    candles.write_text(json.dumps(candle_input()))
    datasets = load_strategy_datasets([candles])
    version = datasets[0][1].dataset_version
    request = _request(version, "sma_cross", "ts_momentum")
    path = "/api/v1/backtests"
    with closing(market_client(create_test_app(("BTCUSDT",), strategy_datasets=datasets))) as no_store:
        assert no_store.post(path, json=request).status_code == 503

    original = ResearchArtifactStore(target)
    try:
        app = create_test_app(("BTCUSDT",), strategy_datasets=datasets, research_artifacts=original)
        with closing(market_client(app)) as client:
            assert client.post(path, json=request, headers={"Authorization": ""}).status_code == 401
            assert client.post(path, content=b"x" * 8193).status_code == 413
            first = client.post(path, json=request)
            assert first.status_code == 200
            receipt = first.json()
            lookup = f"{path}/{receipt['id']}"
            assert client.post(path, json=request).json() == receipt
            assert client.get(lookup).json() == receipt
            assert client.get(f"{path}/" + "a" * 64).status_code == 404
            assert client.get(f"{path}/untrusted-input").json() == {"detail": "invalid_request"}
            performance = client.get(
                "/api/v1/performance",
                params={"dataset_version": version, "strategy_id": "sma_cross", "version": "0.1.0"},
            )
            assert performance.status_code == 200
            assert performance.json()["replays"] == receipt["study"]["replays"][:1]
    finally:
        original.close()

    restarted = ResearchArtifactStore(target)
    try:
        with closing(market_client(create_test_app(("BTCUSDT",), research_artifacts=restarted))) as client:
            assert client.get(lookup).json() == receipt
    finally:
        restarted.close()


def test_result_store_fences_duplicate_and_conflicting_comparisons(venue_storage: tuple[Path | str, Engine]) -> None:
    target, engine = venue_storage
    first, second = ResearchArtifactStore(target), ResearchArtifactStore(target)
    key, new_key = "a" * 64, "b" * 64
    document = '{"test_receipt":1}'
    rendezvous = Barrier(2, timeout=10)

    def retain(store: ResearchArtifactStore) -> None:
        assert store.backtests is not None
        rendezvous.wait()
        store.backtests.retain({key: document})

    try:
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(retain, (first, second)))
        assert first.backtests is not None
        with pytest.raises(ValueError, match="strategy_backtest_result_conflict"):
            first.backtests.retain({new_key: document, key: '{"test_receipt":2}'})
        assert first.backtests.find((key, new_key)) == {key: document}

        rejected = [f"UPDATE {_TABLE} SET result_sha256=result_sha256", f"DELETE FROM {_TABLE}"]
        if engine.dialect.name == "sqlite":
            rejected.append(f"INSERT OR REPLACE INTO {_TABLE} SELECT * FROM {_TABLE}")
        else:
            rejected.append(f"TRUNCATE TABLE {_TABLE}")
        for statement in rejected:
            with pytest.raises(IntegrityError, match="strategy backtest results are retained"), engine.begin() as db:
                db.execute(text(statement))
        with engine.connect() as db:
            config = migration_config()
            config.attributes["connection"] = db
            with pytest.raises(RuntimeError, match="backtest results contain user data"):
                command.downgrade(config, CANDIDATE_VALIDATION_REVISION)
        assert first.backtests.find((key, new_key)) == {key: document}
        # Simulate a damaged database after bypassing its normal write guard.
        with engine.begin() as db:
            trigger = f"DROP TRIGGER {_TABLE}_no_update"
            db.execute(text(trigger if engine.dialect.name == "sqlite" else f"{trigger} ON {_TABLE}"))
            db.execute(text(f"UPDATE {_TABLE} SET result_sha256 = :incorrect"), {"incorrect": "d" * 64})
        with pytest.raises(ValueError, match="strategy_backtest_result_invalid"):
            first.backtests.find((key,))
    finally:
        first.close()
        second.close()


def test_existing_research_store_upgrades_with_a_restorable_backup(tmp_path: Path) -> None:
    database = tmp_path / "results.sqlite"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(database, CANDIDATE_VALIDATION_REVISION)
    candle = tmp_path / "candles.json"
    candle.write_text(json.dumps(candle_input()))
    datasets = load_strategy_datasets([candle])
    dataset = datasets[0][1].dataset_version
    old = ResearchArtifactStore(database)
    try:
        preserved = old.retain("factor", {"fixture": "pre-upgrade"})
        client = market_client(create_test_app(("BTCUSDT",), strategy_datasets=datasets, research_artifacts=old))
        assert (
            client.get(f"{_REPORT}/{dataset}/sma_cross/0.1.0").json()["detail"]
            == "strategy_backtest_store_requires_migration"
        )
        response = client.post(_RUN, json=_request(dataset, "sma_cross"))
        assert response.status_code == 503 and response.json()["detail"] == "strategy_backtest_store_requires_migration"
    finally:
        old.close()

    migration = upgrade_sqlite(database, STRATEGY_BACKTEST_REVISION)
    assert migration.revision == STRATEGY_BACKTEST_REVISION
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (STRATEGY_BACKTEST_REVISION,)
    restored = restore_sqlite(migration.backup, tmp_path / "restored.sqlite", migration.backup_sha256)
    opened, backup = ResearchArtifactStore(database), ResearchArtifactStore(restored)
    try:
        assert opened.backtests is not None and backup.backtests is None
        assert opened.get("factor", preserved.digest) == backup.get("factor", preserved.digest) == preserved
    finally:
        opened.close()
        backup.close()
