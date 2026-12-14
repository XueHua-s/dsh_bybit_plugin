"""Retained-inode locks for an operator database or Bybit account."""

import os
import stat
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO


def open_database_lock(database: Path, suffix: str) -> BinaryIO:
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    descriptor = os.open(f"{database}.{suffix}.lock", flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("invalid Testnet ownership lock")
        return os.fdopen(descriptor, "r+b")
    except BaseException:
        os.close(descriptor)
        raise


def open_bybit_account_lock(directory: Path, uid: str) -> BinaryIO:
    """Use an environment-specific owner directory and stable filenames across databases."""
    directory.mkdir(mode=0o700, exist_ok=True)
    root = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        metadata = os.fstat(root)
        if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) != 0o700:
            raise ValueError("invalid Bybit ownership directory")
        name = sha256(uid.encode("ascii")).hexdigest() + ".lock"
        flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
        descriptor = os.open(name, flags, 0o600, dir_fd=root)
        try:
            metadata = os.fstat(descriptor)
            if (
                not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid != os.getuid()
                or stat.S_IMODE(metadata.st_mode) != 0o600
                or metadata.st_nlink != 1
            ):
                raise ValueError("invalid Bybit account lock")
            return os.fdopen(descriptor, "r+b")
        except BaseException:
            os.close(descriptor)
            raise
    finally:
        os.close(root)
