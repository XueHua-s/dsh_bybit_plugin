"""Connect to an explicitly configured libpq service without accepting a DSN."""

import re

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine


def postgres_service_engine(service: str) -> Engine:
    """Resolve credentials through libpq, outside application configuration."""
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", service) is None:
        raise ValueError("invalid PostgreSQL service name")
    try:
        return create_engine(
            URL.create("postgresql+psycopg", query={"service": service}),
            hide_parameters=True,
            pool_pre_ping=True,
            pool_timeout=4,
            connect_args={"connect_timeout": 4},
        )
    except ImportError:
        raise RuntimeError("PostgreSQL requires the postgres extra and libpq") from None
