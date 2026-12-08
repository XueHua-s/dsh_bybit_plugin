"""Integrity checks for complete offline SQLite images."""

import hashlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path


def reject_sidecars(database: Path) -> None:
    """A rollback journal or WAL may contain state outside the database file."""
    if any(os.path.lexists(f"{database}{suffix}") for suffix in ("-journal", "-wal", "-shm")):
        raise RuntimeError("SQLite journal/WAL/SHM sidecars exist; stop database users before proceeding")


def assert_integrity(database: Path) -> None:
    """Check an offline copy without opening it for writes or trusting its schema."""
    if database.stat().st_size == 0:
        raise RuntimeError("SQLite snapshot is not initialized")
    try:
        with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
            connection.execute("PRAGMA trusted_schema=OFF")
            journal = connection.execute("PRAGMA journal_mode").fetchone()
            if journal is None or journal[0] != "delete":
                raise RuntimeError("SQLite snapshot must use DELETE journal mode")
            result = connection.execute("PRAGMA integrity_check").fetchone()
    except sqlite3.DatabaseError:
        raise RuntimeError("SQLite snapshot could not be read or validated") from None
    if result is None or result[0] != "ok":
        raise RuntimeError("SQLite snapshot failed integrity validation")


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
