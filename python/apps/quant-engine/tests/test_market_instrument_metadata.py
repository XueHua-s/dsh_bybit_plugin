"""Observe versioned market metadata through the authenticated engine surface."""

import json
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from alembic import command
from fastapi.testclient import TestClient
from market_http_fixture import create_test_app, market_client
from quant_data.market_instrument_store import INSTRUMENT_METADATA_REVISION
from quant_data.market_store import MarketSnapshotStore
from quant_data.migrations import migration_config, upgrade_sqlite
from quant_data.sqlite_recovery import restore_sqlite
from quant_engine.bybit_public_instrument import BybitPublicInstrumentReader
from quant_engine.market_instrument_api import InstrumentMetadata
from quant_execution.bybit_preflight import ProviderUnavailable
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

_PATH = "/api/v1/market/BTCUSDT/instrument"
_PRIOR = "0027_strategy_backtest_results"
_TABLE = "market_instrument_versions"
_NOW = 1_800_000_000_000


class PublicFixture:
    calls: list[str]

    def __init__(self) -> None:
        self.calls = []
        self.show_tick = "0.10"
        self.malformed = False
        self.failed = False

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert url == "https://api-testnet.bybit.com/v5/market/instruments-info"
        assert headers == {} and timeout_seconds == 2.5
        params = parse_qs(query)
        assert params["symbol"] == ["BTCUSDT"]
        category = params["category"][0]
        self.calls.append(category)
        if self.failed:
            raise ProviderUnavailable("fixture_transport_failure")
        item: dict[str, object] = {
            "symbol": "BTCUSDT",
            "status": "Trading",
            "baseCoin": "BTC",
            "quoteCoin": "USDT",
            "priceFilter": {"tickSize": self.show_tick},
        }
        if category == "spot":
            item["lotSizeFilter"] = {
                "basePrecision": "0.000001",
                "quotePrecision": "0.0000001",
                "minOrderAmt": "5.00",
                "maxLimitOrderQty": "83",
                "maxMarketOrderQty": "41.5",
            }
        else:
            item.update(
                {
                    "settleCoin": "USDC" if self.malformed else "USDT",
                    "contractType": "LinearPerpetual",
                    "fundingInterval": 480,
                }
            )
            item["lotSizeFilter"] = {
                "qtyStep": "0.001",
                "minOrderQty": "0.001",
                "minNotionalValue": "5",
                "maxOrderQty": "1190.000",
                "maxMktOrderQty": "500.000",
            }
        return json.dumps({"retCode": 0, "result": {"category": category, "list": [item]}}).encode()


def _open(target: Path | str) -> MarketSnapshotStore:
    return MarketSnapshotStore.sqlite(target) if isinstance(target, Path) else MarketSnapshotStore.postgres(target)


def test_instrument_metadata_versions_survive_restart_and_reject_rewrites(
    venue_storage: tuple[Path | str, Engine],
) -> None:
    target, database = venue_storage
    clock = [_NOW]
    wire = PublicFixture()

    def api(store: MarketSnapshotStore) -> TestClient:
        assert store.instruments is not None
        reader = InstrumentMetadata(store.instruments, BybitPublicInstrumentReader(wire), lambda: clock[0])
        return market_client(create_test_app(("BTCUSDT",), instrument_metadata=reader))

    first = _open(target)
    try:
        client = api(first)
        assert client.get(_PATH + "?category=spot", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert client.get(_PATH.replace("BTCUSDT", "ETHUSDT") + "?category=spot").status_code == 404
        assert client.get(_PATH + "?category=inverse").status_code == 422
        assert wire.calls == []
        spot = client.get(_PATH + "?category=spot").json()
        linear = client.get(_PATH + "?category=linear").json()
        assert spot["instrument"]["quantity_step"] == "0.000001" and spot["instrument"]["minimum_quantity"] is None
        assert spot["instrument"]["quote_step"] == "0.0000001"
        assert (
            linear["instrument"]["maximum_limit_quantity"] == "1190"
            and linear["instrument"]["funding_interval_minutes"] == 480
        )
        assert spot["metadata_sha256"] != linear["metadata_sha256"]
        assert linear["execution_ready"] is False and linear["freshness"] == "fresh"
        assert client.get(_PATH + "?category=linear").json() == linear
        assert wire.calls == ["spot", "linear"]

        clock[0] += 300_001
        wire.show_tick = "0.100"
        renewed = client.get(_PATH + "?category=linear").json()
        assert renewed["metadata_sha256"] == linear["metadata_sha256"]
        assert renewed["first_observed_ms"] == _NOW and renewed["observed_at_ms"] == clock[0]
        clock[0] += 300_001
        wire.show_tick = "0.2"
        changed = client.get(_PATH + "?category=linear").json()
        assert changed["first_observed_ms"] == clock[0] and changed["metadata_sha256"] != linear["metadata_sha256"]
        clock[0] += 300_001
        wire.show_tick = "0.1"
        restored_version = client.get(_PATH + "?category=linear").json()
        assert restored_version["first_observed_ms"] == clock[0]
        assert restored_version["metadata_sha256"] == linear["metadata_sha256"]
        assert first.instruments is not None
        current = first.instruments.latest("linear", "BTCUSDT")
        assert current is not None
        assert first.instruments.observe("linear", "BTCUSDT", clock[0] - 1, "{}") == current
        with pytest.raises(ValueError, match="observation_conflict"):
            first.instruments.observe("linear", "BTCUSDT", clock[0], "{}")
    finally:
        first.close()

    second = _open(target)
    try:
        clock[0] += 300_001
        wire.malformed = True
        restarted = api(second)
        stale = restarted.get(_PATH + "?category=linear").json()
        assert stale == restored_version | {"freshness": "stale"}
        attempts = len(wire.calls)
        assert restarted.get(_PATH + "?category=linear").json() == stale
        assert len(wire.calls) == attempts
        clock[0] += 30_001
        wire.malformed, wire.failed = False, True
        assert restarted.get(_PATH + "?category=linear").json() == stale
        assert len(wire.calls) == attempts + 1
    finally:
        second.close()

    with database.connect() as connection:
        rows = (
            connection.execute(
                text(f"SELECT metadata_sha256 FROM {_TABLE} WHERE category='linear' ORDER BY first_observed_ms")
            )
            .scalars()
            .all()
        )
    assert rows == [linear["metadata_sha256"], changed["metadata_sha256"], linear["metadata_sha256"]]
    rejected = [f"UPDATE {_TABLE} SET document_json='{{}}'", f"DELETE FROM {_TABLE}"]
    rejected.append(
        f"TRUNCATE {_TABLE}"
        if database.dialect.name == "postgresql"
        else f"INSERT OR REPLACE INTO {_TABLE} SELECT * FROM {_TABLE}"
    )
    for statement in rejected:
        with pytest.raises(IntegrityError, match="market instrument versions are retained"), database.begin() as conn:
            conn.execute(text(statement))
    with database.connect() as connection:
        config = migration_config()
        config.attributes["connection"] = connection
        with pytest.raises(RuntimeError, match="instrument metadata contains user data"):
            command.downgrade(config, _PRIOR)


def test_pre_metadata_sqlite_migrates_and_restores_prior_history(tmp_path: Path) -> None:
    original = tmp_path / "market.sqlite"
    with closing(sqlite3.connect(original)) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(original, _PRIOR)
    previous = MarketSnapshotStore.sqlite(original)
    assert previous.instruments is None
    previous.close()
    backup = upgrade_sqlite(original, INSTRUMENT_METADATA_REVISION)
    restored = restore_sqlite(backup.backup, tmp_path / "restored.sqlite", backup.backup_sha256)
    before, after = MarketSnapshotStore.sqlite(restored), MarketSnapshotStore.sqlite(original)
    try:
        assert before.instruments is None and after.instruments is not None
        assert after.instruments.latest("spot", "BTCUSDT") is None
    finally:
        before.close()
        after.close()
