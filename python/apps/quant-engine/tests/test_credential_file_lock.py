"""Deterministic filesystem races: real protect retains originals and never abandons the locked inode."""

import base64
import errno
import json
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from quant_engine import bybit_operator_launcher as launcher
from quant_engine import credential_files as files
from quant_engine.credential_key_store import KEY_FILE_ENV


@pytest.fixture
def record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    mount = tmp_path / "external-key"
    mount.mkdir(mode=0o700)
    key = mount / "master"
    key.write_bytes(base64.b64encode(bytes(range(32))))
    key.chmod(0o600)
    monkeypatch.setenv(KEY_FILE_ENV, str(key))
    parent = tmp_path / "records"
    parent.mkdir(mode=0o700)
    path = parent / "owner.json"
    path.write_text(
        json.dumps(
            {
                "environment": "testnet",
                "profile_ref": "race-profile",
                "expected_uid": "81234567",
                "expected_parent_uid": None,
                "api_key": "synthetic-owner-key",
                "api_secret": "synthetic-owner-pair",
            }
        )
    )
    path.chmod(0o600)
    return path


def test_concurrent_protect_avoids_nonexclusive_openat_creation(record: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = os.open
    barrier = Barrier(4, timeout=5)

    def kernel(path: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if str(path) == ".owner.json.lock" and flags & os.O_CREAT and not flags & os.O_EXCL:
            # The real Darwin control experiment reproduces this ENOENT with an installed, valid name.
            raise FileNotFoundError(errno.ENOENT, "simulated concurrent nonexclusive create", str(path))
        return real(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(files.os, "open", kernel)

    def protect(_: int) -> None:
        barrier.wait()
        launcher._protect_credentials(record, "testnet", "race-profile")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(protect, range(4)))
    encrypted = record.read_bytes()
    assert b"synthetic-owner-pair" not in encrypted
    assert launcher._read_credentials(record, "testnet", "race-profile").api_secret == "synthetic-owner-pair"
    original_inode = (record.parent / ".owner.json.lock").stat().st_ino
    launcher._protect_credentials(record, "testnet", "race-profile")
    assert record.read_bytes() == encrypted
    assert (record.parent / ".owner.json.lock").stat().st_ino == original_inode


@pytest.mark.parametrize("missing_after_exists", [False, True])
def test_missing_lock_is_not_recreated_or_blindly_retried(
    record: Path, monkeypatch: pytest.MonkeyPatch, missing_after_exists: bool
) -> None:
    original, real, calls = record.read_bytes(), os.open, []

    def missing(path: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if str(path) == ".owner.json.lock":
            calls.append(flags)
            if missing_after_exists and flags & os.O_CREAT:
                raise FileExistsError(errno.EEXIST, "simulated installed name", str(path))
            raise FileNotFoundError(errno.ENOENT, "persistent missing name", str(path))
        return real(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(files.os, "open", missing)
    with pytest.raises(FileNotFoundError):
        launcher._protect_credentials(record, "testnet", "race-profile")
    assert len(calls) == (2 if missing_after_exists else 1)
    assert record.read_bytes() == original
    assert not list(record.parent.glob(".bybit-protected-*"))


@pytest.mark.parametrize("attack", ["symlink", "hardlink", "permissions", "fifo", "foreign-owner"])
def test_invalid_lock_preserves_original(record: Path, monkeypatch: pytest.MonkeyPatch, attack: str) -> None:
    original = record.read_bytes()
    lock = record.parent / ".owner.json.lock"
    if attack == "symlink":
        lock.symlink_to(record)
    elif attack == "fifo":
        os.mkfifo(lock, 0o600)
    else:
        lock.touch(mode=0o600)
        if attack == "hardlink":
            os.link(lock, lock.with_name("other-lock-name"))
        elif attack == "permissions":
            lock.chmod(0o640)
        elif attack == "foreign-owner":
            real, inode = os.fstat, lock.stat().st_ino

            def changed(fd: int) -> os.stat_result:
                result = real(fd)
                if result.st_ino == inode and stat.S_ISREG(result.st_mode):
                    values = list(result)
                    values[4] = os.getuid() + 1
                    return os.stat_result(values)
                return result

            monkeypatch.setattr(files.os, "fstat", changed)
    with pytest.raises((OSError, ValueError)):
        launcher._protect_credentials(record, "testnet", "race-profile")
    assert record.read_bytes() == original


def test_replaced_lock_inode_after_open_fails_before_protect(record: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = record.read_bytes()
    lock = record.parent / ".owner.json.lock"
    real = files.fcntl.flock
    attacked = False

    def replaced(fd: int, operation: int) -> None:
        nonlocal attacked
        if not attacked:
            attacked = True
            lock.rename(lock.with_name("retained-old-lock"))
            lock.touch(mode=0o600)
        real(fd, operation)

    monkeypatch.setattr(files.fcntl, "flock", replaced)
    with pytest.raises(ValueError, match="lock changed"):
        launcher._protect_credentials(record, "testnet", "race-profile")
    assert attacked and record.read_bytes() == original
    assert not list(record.parent.glob(".bybit-protected-*"))


def test_parent_replacement_rejected_and_original_retained(record: Path) -> None:
    original = record.read_bytes()
    parent = record.parent
    retained = parent.with_name("retained-original-directory")
    with pytest.raises(ValueError, match="directory changed"), files.record_lock(record):
        snapshot = files.read_document(record)
        parent.rename(retained)
        parent.mkdir(mode=0o700)
        files.publish_document(record, b"encrypted-placeholder", expected=snapshot)
    assert (retained / record.name).read_bytes() == original
    assert not record.exists()
    assert not list(retained.glob(".bybit-protected-*"))
    assert not list(parent.glob(".bybit-protected-*"))


def test_hardlinked_record_rejected_without_leaving_plaintext_alias(record: Path) -> None:
    original = record.read_bytes()
    alias = record.with_name("original-alias")
    os.link(record, alias)
    with pytest.raises(ValueError):
        launcher._protect_credentials(record, "testnet", "race-profile")
    assert record.read_bytes() == alias.read_bytes() == original


def test_unlinked_held_lock_is_not_recreated(record: Path) -> None:
    original = record.read_bytes()
    lock = record.parent / ".owner.json.lock"
    with pytest.raises(FileNotFoundError), files.record_lock(record):
        lock.unlink()
        files.read_document(record)
    assert not lock.exists()
    assert record.read_bytes() == original
