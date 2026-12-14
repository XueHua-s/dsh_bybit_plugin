"""Serialize durable checks and writes before reading a decision snapshot."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

# Database-wide paper and research writer key. PostgreSQL releases it on transaction end.
_POSTGRES_WRITE_LOCK = 0x42595154


@contextmanager
def serialized_write(sessions: sessionmaker[Session]) -> Iterator[Session]:
    """Obtain the write fence before reading context or allocating identities."""
    with sessions.begin() as session:
        dialect = session.get_bind().dialect.name
        if dialect == "sqlite":
            session.execute(text("BEGIN IMMEDIATE"))
        elif dialect == "postgresql":
            # After waiting for the lock, this transaction must see the prior writer's commit.
            session.execute(text("SET TRANSACTION ISOLATION LEVEL READ COMMITTED"))
            session.execute(text("SET LOCAL lock_timeout = '5s'"))
            session.execute(text("SELECT pg_advisory_xact_lock(:namespace, 0)"), {"namespace": _POSTGRES_WRITE_LOCK})
        else:
            raise ValueError("serialized writes require SQLite or PostgreSQL")
        yield session
