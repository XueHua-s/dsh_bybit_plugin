"""Own a named Unix listener and recover its filesystem names after process death."""

import errno
import fcntl
import os
import socket
import stat
from pathlib import Path

_STAGED_SUFFIX = ".bq"
_LEASE_SUFFIX = ".bq-lock"
_MARKER = b"bybit-quant-local-socket-v1\n"
_UNAVAILABLE = "private_capability_unavailable"


def socket_path(path: str | Path) -> Path:
    raw = str(path)
    if (
        os.name != "posix"
        or not raw.startswith("/")
        or len(os.fsencode(raw)) > 100
        or raw != os.path.normpath(raw)
        or raw.startswith("//")
        or "\x00" in raw
        or raw.casefold().endswith(("/", _STAGED_SUFFIX, _LEASE_SUFFIX))
    ):
        raise ValueError(_UNAVAILABLE)
    return Path(raw)


def _identity(info: os.stat_result) -> tuple[int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_mode


def _private_socket(info: os.stat_result) -> bool:
    return stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid()


def _directories(path: Path, *, create: bool) -> tuple[tuple[int, int, int, int], ...]:
    chain = []
    for directory in reversed((path.parent, *path.parent.parents)):
        try:
            info = directory.lstat()
        except FileNotFoundError:
            if not create or directory != path.parent:
                raise ValueError(_UNAVAILABLE) from None
            directory.mkdir(mode=0o700, exist_ok=True)
            info = directory.lstat()
        mode = stat.S_IMODE(info.st_mode)
        temporary = str(directory) in {"/private/tmp", "/tmp"} and info.st_uid == 0 and bool(mode & stat.S_ISVTX)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in {0, os.getuid()}:
            raise ValueError(_UNAVAILABLE)
        if mode & 0o022 and not temporary:
            raise ValueError(_UNAVAILABLE)
        if directory == path.parent and (info.st_uid != os.getuid() or mode != 0o700):
            raise ValueError(_UNAVAILABLE)
        chain.append(_identity(info))
    return tuple(chain)


def socket_identity(path: Path) -> tuple[tuple[int, int, int, int], ...]:
    """Check a broker endpoint and its ancestry before trusting its peer."""
    chain = _directories(path, create=False)
    info = path.lstat()
    if not _private_socket(info) or stat.S_IMODE(info.st_mode) != 0o600:
        raise ValueError(_UNAVAILABLE)
    return (*chain, _identity(info))


class LocalSocketPublication:
    """A held lease stages a listener, publishes its inode, and closes only its own names."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._staged = path.with_name(path.name + _STAGED_SUFFIX)
        self._lock = path.name + _LEASE_SUFFIX
        self._directory = -1
        self._lease = -1
        self._chain: tuple[tuple[int, int, int, int], ...] = ()
        self._inode: tuple[int, int] | None = None

    def bind(self, listener: socket.socket) -> None:
        """Reserve this endpoint and bind its staging name before accepting connections."""
        try:
            self._chain = _directories(self._path, create=True)
            self._directory = os.open(self._path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            if self._chain[-1] != _identity(os.fstat(self._directory)):
                raise ValueError(_UNAVAILABLE)
            flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
            self._lease = os.open(self._lock, flags, 0o600, dir_fd=self._directory)
            self._verify_lease()
            fcntl.flock(self._lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._verify_lease()
            reserved = os.read(self._lease, len(_MARKER) + 1)
            if reserved == _MARKER:
                self._reclaim()
            elif reserved or self._stat(self._path.name) is not None or self._stat(self._staged.name) is not None:
                raise ValueError(_UNAVAILABLE)
            else:
                if os.write(self._lease, _MARKER) != len(_MARKER):
                    raise ValueError(_UNAVAILABLE)
                os.fsync(self._lease)
            listener.bind(str(self._staged))
            staged = self._stat(self._staged.name)
            if staged is None or not _private_socket(staged):
                raise ValueError(_UNAVAILABLE)
            self._inode = _identity(staged)[:2]
            self._staged.chmod(0o600, follow_symlinks=False)
        except OSError:
            raise ValueError(_UNAVAILABLE) from None

    def publish(self) -> None:
        """Expose the already-listening inode without overwriting an existing name."""
        self._verify_lease()
        if not self._owns_socket(self._stat(self._staged.name)):
            raise ValueError(_UNAVAILABLE)
        os.link(
            self._staged.name,
            self._path.name,
            src_dir_fd=self._directory,
            dst_dir_fd=self._directory,
            follow_symlinks=False,
        )
        self.verify()

    def verify(self) -> None:
        self._verify_lease()
        for name in (self._path.name, self._staged.name):
            info = self._stat(name)
            if info is None or not self._owns_socket(info) or stat.S_IMODE(info.st_mode) != 0o600:
                raise ValueError(_UNAVAILABLE)

    def close(self) -> None:
        try:
            if self._inode is not None:
                self._unlink(self._inode)
        finally:
            if self._lease >= 0:
                os.close(self._lease)
                self._lease = -1
            if self._directory >= 0:
                os.close(self._directory)
                self._directory = -1
            self._inode = None

    def _verify_lease(self) -> None:
        if _directories(self._path, create=False) != self._chain:
            raise ValueError(_UNAVAILABLE)
        info = os.fstat(self._lease)
        named = self._stat(self._lock)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
            or named is None
            or _identity(info) != _identity(named)
        ):
            raise ValueError(_UNAVAILABLE)

    def _stat(self, name: str) -> os.stat_result | None:
        try:
            return os.stat(name, dir_fd=self._directory, follow_symlinks=False)
        except FileNotFoundError:
            return None

    def _owns_socket(self, info: os.stat_result | None) -> bool:
        return info is not None and _private_socket(info) and _identity(info)[:2] == self._inode

    def _reclaim(self) -> None:
        existing, staged = self._stat(self._path.name), self._stat(self._staged.name)
        if existing is None and staged is None:
            return
        if staged is None or not _private_socket(staged):
            raise ValueError(_UNAVAILABLE)
        identity = _identity(staged)
        if existing is not None and (_identity(existing) != identity or stat.S_IMODE(existing.st_mode) != 0o600):
            raise ValueError(_UNAVAILABLE)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.settimeout(0.1)
            try:
                peer.connect(str(self._staged))
            except OSError as error:
                if error.errno != errno.ECONNREFUSED:
                    raise ValueError(_UNAVAILABLE) from None
            else:
                raise ValueError(_UNAVAILABLE)
        self._verify_lease()
        if self._stat(self._path.name) != existing or self._stat(self._staged.name) != staged:
            raise ValueError(_UNAVAILABLE)
        self._unlink(identity[:2])

    def _unlink(self, identity: tuple[int, int]) -> None:
        for name in (self._path.name, self._staged.name):
            pinned = self._stat(name)
            if pinned is not None and _private_socket(pinned) and _identity(pinned)[:2] == identity:
                try:
                    os.unlink(name, dir_fd=self._directory)
                except FileNotFoundError:
                    continue
