"""Process ownership tied to a single PostgreSQL backend for its entire lifetime."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from threading import RLock
from time import monotonic

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

PAPER_OWNER_LOCK = (0x42595154, 1)
VENUE_ENTRY_LOCK = (0x42595154, 2)
_CHECK = text("""
    SELECT EXISTS (
        SELECT 1 FROM pg_catalog.pg_locks
        WHERE locktype = 'advisory' AND pid = pg_catalog.pg_backend_pid()
          AND pid = :backend AND classid = CAST(:namespace AS oid)
          AND objid = CAST(:slot AS oid) AND objsubid = 2 AND granted AND mode = 'ExclusiveLock'
    )
""")


class OwnerUnavailable(RuntimeError):
    """Fixed ownership diagnostic safe at service boundaries."""


class PostgresOwner:
    """An exclusive advisory lock held and verified on a detached connection."""

    def __init__(self, connection: Connection, backend: int, key: dict[str, int]) -> None:
        self._connection = connection
        self._backend = backend
        self._key = key
        self._mutex = RLock()
        self._valid_until = 0.0
        self._lost = False

    @classmethod
    def acquire(cls, engine: Engine, key: tuple[int, int], *, wait_seconds: float = 0) -> PostgresOwner:
        parameters = {"namespace": key[0], "slot": key[1]}
        connection = engine.connect()
        try:
            connection.detach()
            with connection.begin():
                connection.exec_driver_sql("SET statement_timeout = '2s'")
                if wait_seconds > 0:
                    milliseconds = max(1, round(wait_seconds * 1000))
                    connection.execute(
                        text("""
                            SELECT pg_catalog.set_config('lock_timeout', :wait, true),
                                   pg_catalog.set_config('statement_timeout', :statement, true)
                        """),
                        {"wait": f"{milliseconds}ms", "statement": f"{milliseconds + 2000}ms"},
                    )
                    backend, _ = connection.execute(
                        text("SELECT pg_catalog.pg_backend_pid(), pg_catalog.pg_advisory_lock(:namespace, :slot)"),
                        parameters,
                    ).one()
                    acquired = True
                else:
                    backend, acquired = connection.execute(
                        text("SELECT pg_catalog.pg_backend_pid(), pg_catalog.pg_try_advisory_lock(:namespace, :slot)"),
                        parameters,
                    ).one()
            if type(backend) is not int or acquired is not True:
                raise OwnerUnavailable("database_ownership_busy")
            owner = cls(connection, backend, parameters)
            owner.require()
            return owner
        except DBAPIError as error:
            connection.close()
            if getattr(error.orig, "sqlstate", None) == "55P03":
                raise OwnerUnavailable("database_ownership_busy") from None
            raise
        except BaseException:
            connection.close()
            raise

    def require(self, *, periodic: bool = False) -> None:
        """Check immediately before a native handoff, or between handoffs on a timer."""
        with self._mutex:
            if not self._lost and not self._connection.closed and not self._connection.invalidated:
                if periodic and monotonic() < self._valid_until:
                    return
                try:
                    with self._connection.begin():
                        held = self._connection.scalar(_CHECK, dict(self._key, backend=self._backend))
                    if held is True:
                        self._valid_until = monotonic() + 0.25
                        return
                except SQLAlchemyError:
                    pass
            self._lost = True
            raise OwnerUnavailable("database_ownership_lost")

    @contextmanager
    def execution_window(self) -> Iterator[None]:
        """Acquire ownership before a synchronous execution transaction takes its row locks."""
        with self._mutex:
            self.require()
            yield

    @contextmanager
    def bound_sessions(self) -> Iterator[sessionmaker[Session]]:
        # Writes that require the lock to survive through commit use its physical connection.
        with self.execution_window():
            yield sessionmaker(self._connection, expire_on_commit=False)

    def close(self) -> None:
        with self._mutex:
            self._lost = True
            # Closing the detached connection closes the backend and releases the session lock.
            self._connection.close()
