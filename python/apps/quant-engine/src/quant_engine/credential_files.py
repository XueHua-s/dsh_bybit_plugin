"""Private credential files: bounded reads, cooperative fencing and atomic ciphertext publication."""

import fcntl
import os
import secrets
import stat
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

_LIMIT = 32_768


def absolute(path: Path) -> Path:
    path = path.expanduser()
    if ".." in path.parts:
        raise ValueError("Invalid secure storage path")
    path = path.absolute()
    if sys.platform == "darwin":
        for alias, target in ((Path("/var"), Path("/private/var")), (Path("/tmp"), Path("/private/tmp"))):
            if path.is_relative_to(alias):
                info = alias.lstat()
                if (
                    stat.S_ISLNK(info.st_mode)
                    and info.st_uid == 0
                    and os.readlink(alias) in (str(target), str(target)[1:])
                ):
                    return target / path.relative_to(alias)
    return path


def private_directory(path: Path, *, create: bool = False) -> Path:
    """Reject redirected or foreign-writable ancestors, allowing system sticky temporary roots."""
    path = absolute(path)
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current /= part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if not create:
                raise ValueError("Secure storage directory unavailable") from None
            try:
                current.mkdir(mode=0o700)
            except FileExistsError:
                pass
            info = current.lstat()
        sticky_root = info.st_uid == 0 and bool(info.st_mode & stat.S_ISVTX)
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid not in (0, os.getuid())
            or (info.st_mode & 0o022 and not sticky_root)
        ):
            raise ValueError("Secure storage directory unavailable")
    return path


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size


@dataclass(frozen=True, repr=False)
class PrivateDocument:
    payload: bytes
    identity: tuple[int, int, int, int, int]


def _regular(info: os.stat_result, *, lock: bool = False) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or info.st_nlink != 1
        or (lock and stat.S_IMODE(info.st_mode) != 0o600)
    ):
        raise ValueError("Private owner-only single-link regular file required")


def _verify_directory(path: Path, descriptor: int) -> None:
    private_directory(path)
    actual, named = os.fstat(descriptor), path.lstat()
    if not stat.S_ISDIR(actual.st_mode) or (actual.st_dev, actual.st_ino) != (named.st_dev, named.st_ino):
        raise ValueError("Secure storage directory changed")


@dataclass(frozen=True, repr=False)
class _LockedDirectory:
    path: Path
    directory: int
    lock_name: str
    lock_fd: int

    def verify(self) -> None:
        _verify_directory(self.path, self.directory)
        actual = os.fstat(self.lock_fd)
        named = os.stat(self.lock_name, dir_fd=self.directory, follow_symlinks=False)
        _regular(actual, lock=True)
        _regular(named, lock=True)
        if (actual.st_dev, actual.st_ino) != (named.st_dev, named.st_ino):
            raise ValueError("Private credential lock changed")


_ACTIVE: ContextVar[_LockedDirectory | None] = ContextVar("native_credential_directory", default=None)


@contextmanager
def _directory_fd(path: Path, *, create: bool = False) -> Iterator[int]:
    """Keep a validated physical directory through each operation; reuse the native writer's pinned fd."""
    path = absolute(path)
    active = _ACTIVE.get()
    if active is not None:
        active.verify()
        if active.path == path:
            yield active.directory
            active.verify()
            return
    parent = private_directory(path, create=create)
    descriptor = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _verify_directory(parent, descriptor)
        yield descriptor
        _verify_directory(parent, descriptor)
        if active is not None:
            active.verify()
    finally:
        os.close(descriptor)


def read_document(path: Path, maximum: int = _LIMIT) -> PrivateDocument:
    path = absolute(path)
    with _directory_fd(path.parent) as directory:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            info = os.fstat(fd)
            _regular(info)
            with os.fdopen(fd, "rb", closefd=False) as file:
                payload = file.read(maximum + 1)
            if not payload or len(payload) > maximum or _identity(os.fstat(fd)) != _identity(info):
                raise ValueError("Private file changed or exceeded its bound")
            return PrivateDocument(payload, _identity(info))
        finally:
            os.close(fd)


def _open_lock(directory: int, name: str) -> int:
    # Split creation from existing-inode open. Concurrent nonexclusive openat(O_CREAT)
    # returns ENOENT on this Darwin filesystem even after another creator installed the name.
    # An absent name after EEXIST is a changed/missing lock, never an excuse for an unbounded retry.
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        return os.open(name, flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
    except FileExistsError:
        return os.open(name, flags, dir_fd=directory)


@contextmanager
def record_lock(path: Path) -> Iterator[None]:
    """Retain and verify the same lock inode and physical directory until the native transaction ends."""
    path = absolute(path)
    with _directory_fd(path.parent, create=True) as directory:
        fd = _open_lock(directory, f".{path.name}.lock")
        try:
            lease = _LockedDirectory(path.parent, directory, f".{path.name}.lock", fd)
            lease.verify()
            deadline = time.monotonic() + 5
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise ValueError("Private credential lock unavailable") from None
                    time.sleep(0.02)
            lease.verify()
            token = _ACTIVE.set(lease)
            try:
                yield
                lease.verify()
            finally:
                _ACTIVE.reset(token)
        finally:
            os.close(fd)


def publish_document(path: Path, ciphertext: bytes, *, expected: PrivateDocument | None = None) -> None:
    """Publish complete ciphertext in the pinned directory after rechecking the unchanged locked source."""
    if not ciphertext or len(ciphertext) > _LIMIT:
        raise ValueError("Invalid protected document size")
    path = absolute(path)
    with _directory_fd(path.parent, create=True) as directory:
        temporary = f".bybit-protected-{secrets.token_hex(16)}"
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
            with os.fdopen(fd, "wb") as file:
                file.write(ciphertext)
                file.flush()
                os.fsync(file.fileno())
            active = _ACTIVE.get()
            if active is not None:
                active.verify()
            if expected is None:
                os.link(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
            else:
                current = read_document(path)
                if current.identity != expected.identity or current.payload != expected.payload:
                    raise ValueError("Credential source changed; original retained")
                if active is not None:
                    active.verify()
                os.replace(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory)
            os.fsync(directory)
        finally:
            try:
                os.unlink(temporary, dir_fd=directory)
            except FileNotFoundError:
                pass
