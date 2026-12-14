"""Failure cases must leave existing databases and backups intact."""

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from quant_data.sqlite_recovery import restore_sqlite
from quant_data.sqlite_snapshot import assert_integrity


@pytest.fixture
def snapshot(tmp_path: Path) -> tuple[Path, str]:
    source = tmp_path / "backup.sqlite"
    with closing(sqlite3.connect(source)) as database, database:
        database.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
        database.execute("INSERT INTO sample VALUES (1)")
    return source, hashlib.sha256(source.read_bytes()).hexdigest()


def test_restore_rejects_wrong_checksum_without_publishing(snapshot: tuple[Path, str], tmp_path: Path) -> None:
    backup, digest = snapshot
    target = tmp_path / "recovered.sqlite"
    with pytest.raises(ValueError, match="checksum mismatch"):
        restore_sqlite(backup, target, "0" * 64)
    assert hashlib.sha256(backup.read_bytes()).hexdigest() == digest
    assert set(tmp_path.iterdir()) == {backup}


@pytest.mark.parametrize("data", [b"not a SQLite database", b""])
def test_restore_rejects_invalid_sqlite_even_with_matching_checksum(tmp_path: Path, data: bytes) -> None:
    source = tmp_path / "corrupt.sqlite"
    source.write_bytes(data)
    with pytest.raises(RuntimeError, match="SQLite snapshot"):
        restore_sqlite(source, tmp_path / "recovered.sqlite", hashlib.sha256(data).hexdigest())
    assert set(tmp_path.iterdir()) == {source}


def test_restore_refuses_wal_header_and_cleans_staging(tmp_path: Path) -> None:
    source = tmp_path / "wal.sqlite"
    with closing(sqlite3.connect(source)) as database:
        database.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
        assert database.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    with pytest.raises(RuntimeError, match="SQLite snapshot"):
        restore_sqlite(source, tmp_path / "restored.sqlite", digest)
    assert set(tmp_path.iterdir()) == {source}


def test_restore_refuses_existing_destination_and_alias(snapshot: tuple[Path, str], tmp_path: Path) -> None:
    backup, digest = snapshot
    existing = tmp_path / "existing.sqlite"
    existing.write_bytes(b"existing user data")
    alias = tmp_path / "alias.sqlite"
    alias.symlink_to(tmp_path / "missing.sqlite")
    for target in (backup, existing, alias):
        with pytest.raises(FileExistsError):
            restore_sqlite(backup, target, digest)
    assert existing.read_bytes() == b"existing user data"
    assert alias.is_symlink()
    assert hashlib.sha256(backup.read_bytes()).hexdigest() == digest


def test_restore_never_replaces_destination_created_during_validation(
    snapshot: tuple[Path, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backup, digest = snapshot
    target = tmp_path / "recovered.sqlite"

    def validate_then_create_destination(staged: Path) -> None:
        assert_integrity(staged)
        target.write_bytes(b"concurrent user file")

    monkeypatch.setattr("quant_data.sqlite_recovery.assert_integrity", validate_then_create_destination)
    with pytest.raises(FileExistsError):
        restore_sqlite(backup, target, digest)
    assert target.read_bytes() == b"concurrent user file"
    assert set(tmp_path.iterdir()) == {backup, target}


@pytest.mark.parametrize("source_sidecar", [True, False])
def test_restore_refuses_sqlite_sidecars(snapshot: tuple[Path, str], tmp_path: Path, source_sidecar: bool) -> None:
    backup, digest = snapshot
    target = tmp_path / "recovered.sqlite"
    Path(f"{backup if source_sidecar else target}-wal").touch()
    with pytest.raises(RuntimeError, match="journal/WAL/SHM"):
        restore_sqlite(backup, target, digest)
    assert not target.exists()
