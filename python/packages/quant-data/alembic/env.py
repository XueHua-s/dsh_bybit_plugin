"""Alembic environment for the durable trading/audit schema."""

from __future__ import annotations

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import Connection

from alembic import context
from quant_data import (
    admission_models,  # noqa: F401 -- registers separated admission metadata
    mainnet_authorization_models,  # noqa: F401 -- registers Mainnet audit metadata
    native_protection,  # noqa: F401 -- registers independent native protection metadata
    native_strategy_activation,  # noqa: F401 -- registers strategy activation metadata
    native_strategy_selection,  # noqa: F401 -- registers the strategy selection projection
    runtime_order_metrics,  # noqa: F401 -- registers durable metrics metadata
)
from quant_data.models import Base
from quant_data.postgres_approval_fence import APPROVAL_CLAIMS

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def include_name(name: str | None, type_: str, _parents: object) -> bool:
    # This PostgreSQL-only table is maintained by migration triggers, outside ORM metadata.
    return type_ != "table" or name != APPROVAL_CLAIMS


def migrate_connection(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, include_name=include_name)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        migrate_connection(connection)
        return
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    try:
        with connectable.connect() as connection:
            migrate_connection(connection)
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
