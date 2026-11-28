"""Bound operator ledgers for the native execution process tests."""

from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from alembic import command
from quant_data.migrations import migration_config
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine
from test_bybit_owner_process import _database


@pytest.fixture
def market_socket() -> Iterator[Path]:
    temporary = Path("/private/tmp") if Path("/private/tmp").is_dir() else Path("/tmp")
    with TemporaryDirectory(prefix="bqm-", dir=temporary) as directory:
        yield Path(directory) / "private" / "market.sock"


@pytest.fixture(params=("sqlite", "postgres"))
def venue_storage(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[tuple[Path | str, Engine]]:
    if request.param == "sqlite":
        database = _database(tmp_path)
        engine = create_engine(URL.create("sqlite", database=str(database)))
        try:
            yield database, engine
        finally:
            engine.dispose()
        return
    engine: Engine = request.getfixturevalue("postgres_engine")
    service: str = request.getfixturevalue("postgres_service")
    with engine.connect() as db:
        config = migration_config()
        config.attributes["connection"] = db
        command.upgrade(config, "head")
    yield service, engine
