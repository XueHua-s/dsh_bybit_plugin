"""Open a venue ledger and optionally retain exclusive venue ownership."""

import fcntl
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from quant_data.postgres_owner import PostgresOwner
from quant_data.postgres_runtime import postgres_service_engine
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine

from .local_database_lock import open_database_lock

POSTGRES_TESTNET_REVISION = "0025_testnet_account_scope"
type OwnerScope = Literal["demo", "testnet", "mainnet"]
_OWNER_LOCKS: dict[OwnerScope, tuple[int, int]] = {
    "demo": (0x4259444F, 1),
    "testnet": (0x4259544F, 1),
    "mainnet": (0x42594D4F, 1),
}


@dataclass(frozen=True)
class BybitDatabase:
    engine: Engine
    gate: Path | Engine
    ownership: PostgresOwner | None


@contextmanager
def open_bybit_database(target: Path | str, *, exclusive: OwnerScope | None = None) -> Iterator[BybitDatabase]:
    with ExitStack() as resources:
        owner = None
        if isinstance(target, Path):
            path = target.resolve(strict=True)
            if not path.is_file():
                raise ValueError("existing SQLite database required")
            if exclusive is not None:
                lock = resources.enter_context(open_database_lock(path, "bybit-owner"))
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            engine = create_engine(URL.create("sqlite", database=str(path)))
            resources.callback(engine.dispose)
            yield BybitDatabase(engine, path, None)
        else:
            engine = postgres_service_engine(target)
            resources.callback(engine.dispose)
            if exclusive is not None:
                owner = PostgresOwner.acquire(engine, _OWNER_LOCKS[exclusive])
                resources.callback(owner.close)
            yield BybitDatabase(engine, engine, owner)


@contextmanager
def open_read_only_research(target: Path | str | None) -> Iterator[Engine | None]:
    """Read research receipts without taking ownership or opening a writer."""
    if target is None:
        yield None
        return
    if isinstance(target, Path):
        path = target.resolve(strict=True)
        if not path.is_file():
            raise ValueError("existing research SQLite database required")
        engine = create_engine(
            URL.create("sqlite", database=path.as_uri(), query={"mode": "ro", "uri": "true"}),
            hide_parameters=True,
        )
    else:
        engine = postgres_service_engine(target)
        engine.update_execution_options(postgresql_readonly=True)
    try:
        yield engine
    finally:
        engine.dispose()
