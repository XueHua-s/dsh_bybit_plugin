"""Run forward Alembic upgrades on explicitly identified databases.

SQLite is upgraded on a verified snapshot. PostgreSQL is upgraded in a
transaction on the confirmed target after an operator prepares its backup.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, Connection

from alembic import command

from .postgres_runtime import postgres_service_engine
from .sqlite_snapshot import assert_integrity, reject_sidecars, sha256

PROJECT_ROOT = Path(__file__).resolve().parents[2]
_POSTGRES_MIGRATION_NAMESPACE = 0x4259514D


def migration_config() -> Config:
    """Resolve checked-in or wheel-packaged migrations without a default DB target."""
    packaged = Path(__file__).resolve().parent
    if (packaged / "_alembic.ini").is_file():
        config = Config(str(packaged / "_alembic.ini"))
        config.set_main_option("script_location", str(packaged / "_alembic").replace("%", "%%"))
    else:
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
    return config


def revision_is_at_least(connection: Connection, minimum_revision: str) -> bool:
    """Return whether one known Alembic revision descends from a required schema.

    Runtime stores use this instead of pinning themselves to today's exact head;
    additive migrations can then keep existing consumers compatible.
    """
    try:
        if not inspect(connection).has_table("alembic_version"):
            return False
        revisions = connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
        if len(revisions) != 1 or not isinstance(revisions[0], str):
            return False
        scripts = ScriptDirectory.from_config(migration_config())
        required = scripts.get_revision(minimum_revision)
        pending = [scripts.get_revision(revisions[0])]
    except Exception:  # noqa: BLE001 - unknown schema revisions fail closed
        return False
    if required is None or pending[0] is None:
        return False

    visited: set[str] = set()
    while pending:
        current = pending.pop()
        if current is None or current.revision in visited:
            continue
        if current.revision == required.revision:
            return True
        visited.add(current.revision)
        parents = current.down_revision
        if isinstance(parents, str):
            pending.append(scripts.get_revision(parents))
        elif parents is not None:
            pending.extend(scripts.get_revision(parent) for parent in parents)
    return False


@dataclass(frozen=True)
class UpgradeResult:
    """Evidence returned after a protected upgrade completes."""

    database: Path
    backup: Path
    revision: str
    backup_sha256: str


def upgrade_sqlite(database: Path, revision: str = "head") -> UpgradeResult:
    """Back up and upgrade SQLite during a maintenance window with clients stopped.

    A unique, verified backup is retained beside the database. Alembic runs on
    a candidate copy; the candidate replaces the database only after success.
    The exclusive source lock refuses active SQLite readers/writers and remains
    held through the atomic replacement. All service processes must still be
    stopped: non-SQLite writers and raw file edits do not honor SQLite locks.
    """

    target = database.expanduser().resolve(strict=True)
    if not target.is_file():
        raise ValueError("SQLite migration target must be a regular file")
    if not revision or revision.startswith("-"):
        raise ValueError("protected upgrade requires a forward Alembic revision")
    reject_sidecars(target)

    backup_fd, backup_name = tempfile.mkstemp(
        prefix=f"{target.name}.pre-migration-", suffix=".sqlite", dir=target.parent
    )
    os.close(backup_fd)
    backup = Path(backup_name)
    candidate_fd, candidate_name = tempfile.mkstemp(
        prefix=f".{target.name}.candidate-", suffix=".sqlite", dir=target.parent
    )
    os.close(candidate_fd)
    candidate = Path(candidate_name)
    try:
        with _exclusive_source_lock(target):
            original_hash = sha256(target)
            target_mode = stat.S_IMODE(target.stat().st_mode)
            shutil.copyfile(target, backup)
            backup_hash = sha256(backup)
            assert_integrity(backup)
            shutil.copyfile(backup, candidate)

            config = migration_config()
            config.set_main_option("sqlalchemy.url", _sqlite_url(candidate))
            _assert_forward_revision(candidate, config, revision)
            command.upgrade(config, revision)
            assert_integrity(candidate)
            candidate.chmod(target_mode)

            reject_sidecars(target)
            if sha256(target) != original_hash:
                raise RuntimeError("database changed during migration; refusing to replace concurrent data")
            os.replace(candidate, target)
        return UpgradeResult(target, backup, revision, backup_hash)
    except BaseException:
        candidate.unlink(missing_ok=True)
        raise
    finally:
        candidate.unlink(missing_ok=True)


@contextmanager
def _exclusive_source_lock(database: Path) -> Iterator[None]:
    """Hold SQLite's exclusive rollback-journal lock through the file swap."""

    connection = sqlite3.connect(database, timeout=0, isolation_level=None)
    try:
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        if journal_mode.lower() != "delete":
            raise RuntimeError("protected migration requires SQLite DELETE journal mode; checkpoint and retry")
        connection.execute("BEGIN EXCLUSIVE")
    except RuntimeError:
        connection.close()
        raise
    except sqlite3.OperationalError as error:
        connection.close()
        raise RuntimeError("active SQLite client prevents migration; stop database users and retry") from error
    try:
        yield
    finally:
        connection.rollback()
        connection.close()


def _assert_forward_revision(database: Path, config: Config, revision: str) -> None:
    """Reject an Alembic target that is not a descendant of the current revision."""

    engine = create_engine(URL.create("sqlite", database=str(database)))
    try:
        with engine.connect() as connection:
            has_version_table = connection.execute(
                text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='alembic_version'")
            ).first()
            if has_version_table is None:
                current_revision = None
            else:
                current_rows = connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
                if len(current_rows) > 1:
                    raise ValueError("protected upgrade does not support multiple Alembic heads")
                current_revision = current_rows[0] if current_rows else None
    finally:
        engine.dispose()

    _forward_revision(config, current_revision, revision)


def _forward_revision(config: Config, current: str | None, revision: str) -> str:
    scripts = ScriptDirectory.from_config(config)
    target_revision = scripts.get_revision(revision)
    if target_revision is None:
        raise ValueError(f"unknown forward Alembic revision: {revision}")
    target = target_revision.revision
    while target_revision is not None:
        if target_revision.revision == current:
            return target
        parents = target_revision.down_revision
        if parents is None:
            break
        if isinstance(parents, (tuple, list)):
            raise TypeError("protected upgrade does not support branched Alembic histories")
        target_revision = scripts.get_revision(parents)
    if current is not None:
        raise ValueError(f"refusing non-forward Alembic target: {revision}")
    return target


def upgrade_postgres(service: str, *, database: str, schema: str, from_revision: str, revision: str = "head") -> str:
    """Upgrade a confirmed PostgreSQL candidate under a transactional schema lock."""
    config = migration_config()
    engine = postgres_service_engine(service)
    try:
        with engine.begin() as connection:
            actual = connection.execute(text("SELECT pg_catalog.current_database(), pg_catalog.current_schema()")).one()
            if actual != (database, schema):
                raise ValueError("PostgreSQL migration target differs from confirmation")
            connection.exec_driver_sql("SET LOCAL lock_timeout = '4s'")
            # Restrict the effective search path even when the service lists other schemas after the first.
            search_path = engine.dialect.identifier_preparer.quote_identifier(schema)
            connection.execute(text("SELECT pg_catalog.set_config('search_path', :path, true)"), {"path": search_path})
            locked = connection.scalar(
                text("SELECT pg_catalog.pg_try_advisory_xact_lock(:namespace, 1)"),
                {"namespace": _POSTGRES_MIGRATION_NAMESPACE},
            )
            if locked is not True:
                raise RuntimeError("another PostgreSQL migration is running")

            context = MigrationContext.configure(connection)
            current = context.get_current_heads()
            expected = () if from_revision == "base" else (from_revision,)
            if current != expected:
                raise ValueError("PostgreSQL starting revision differs from confirmation")
            target = _forward_revision(config, current[0] if current else None, revision)
            config.attributes["connection"] = connection
            command.upgrade(config, target)
            if context.get_current_heads() != (target,):
                raise RuntimeError("PostgreSQL revision verification failed")
        return target
    finally:
        engine.dispose()


def _sqlite_url(database: Path) -> str:
    """Render a path-safe URL and escape ConfigParser interpolation markers."""

    return URL.create("sqlite", database=str(database)).render_as_string(hide_password=False).replace("%", "%%")


def main() -> None:
    """Upgrade a named SQLite file or an explicitly confirmed PostgreSQL target."""

    parser = argparse.ArgumentParser(description="Safely upgrade an explicit database")
    storage = parser.add_mutually_exclusive_group(required=True)
    storage.add_argument("database", nargs="?", type=Path, help="existing SQLite database file")
    storage.add_argument("--postgres-service", help="trusted libpq service for the PostgreSQL migration target")
    parser.add_argument("--confirm-database", help="expected PostgreSQL database name")
    parser.add_argument("--confirm-schema", help="expected PostgreSQL schema in the service's search path")
    parser.add_argument("--from-revision", help="expected exact PostgreSQL starting revision, or base")
    parser.add_argument("--revision", default="head", help="Alembic forward revision (default: head)")
    args = parser.parse_args()
    confirmations = (args.confirm_database, args.confirm_schema, args.from_revision)
    if args.postgres_service is not None:
        if not all(confirmations):
            parser.error("PostgreSQL requires database, schema and starting revision confirmation")
        try:
            revision = upgrade_postgres(
                args.postgres_service,
                database=args.confirm_database,
                schema=args.confirm_schema,
                from_revision=args.from_revision,
                revision=args.revision,
            )
        except Exception:  # noqa: BLE001 - diagnostics can carry database parameters and data
            print(
                "PostgreSQL migration failed. Verify the connection, target, starting revision and maintenance window.",
                file=sys.stderr,
            )
            raise SystemExit(1) from None
        print(f"Verified PostgreSQL revision {revision}")
        return
    if any(value is not None for value in confirmations):
        parser.error("PostgreSQL confirmation requires --postgres-service")
    result = upgrade_sqlite(args.database, args.revision)
    print(f"Upgraded {result.database} to {result.revision}; backup: {result.backup} sha256={result.backup_sha256}")


if __name__ == "__main__":
    main()
