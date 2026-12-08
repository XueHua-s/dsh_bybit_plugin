"""Bounded private operator frames and profile-local credentials."""

import fcntl
import json
import os
import select
import stat
import sys
import time
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Never

from quant_execution.bybit_read_transport import BybitCredential

_MAX_CREDENTIAL_BYTES = 1024
_PIPE_TIMEOUT = 5


@dataclass(frozen=True, repr=False)
class ProfileCredential:
    """Resolve the one pair from the validated launcher frame."""

    profile_ref: str
    _credential: BybitCredential
    approved_oauth_uid: str | None = None

    def resolve(self, profile_ref: str) -> BybitCredential | None:
        return self._credential if profile_ref == self.profile_ref else None


def read_private_file(path: Path, maximum: int) -> bytes:
    """Read a bounded frame from an existing owner-only regular file."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        status = os.fstat(fd)
        if not stat.S_ISREG(status.st_mode) or status.st_uid != os.getuid() or status.st_mode & 0o077:
            raise ValueError("owner-only regular file required")
        with os.fdopen(fd, "rb", closefd=False) as file:
            payload = file.read(maximum + 1)
        if not payload or len(payload) > maximum:
            raise ValueError("invalid private file size")
        return payload
    finally:
        os.close(fd)


def _pipe(payload: bytes, stack: ExitStack) -> int:
    reader, writer = os.pipe()
    stack.callback(os.close, reader)
    try:
        if reader < 3:
            reader = fcntl.fcntl(reader, fcntl.F_DUPFD_CLOEXEC, 3)
            stack.callback(os.close, reader)
        os.set_blocking(writer, False)
        remaining = memoryview(payload)
        while remaining:
            remaining = remaining[os.write(writer, remaining) :]
    finally:
        os.close(writer)
    return reader


def exec_with_private_frames(module: str, arguments: Sequence[str], frames: Sequence[tuple[str, bytes]]) -> Never:
    """Replace the launcher and pass each private frame through a separate inherited FIFO."""
    command = [sys.executable, "-I", "-m", module, *arguments]
    with ExitStack() as descriptors:
        for flag, payload in frames:
            fd = _pipe(payload, descriptors)
            command.extend([flag, str(fd)])
            os.set_inheritable(fd, True)
        owner_env = {
            name: value
            for name, value in os.environ.items()
            if not (name.startswith("BYBIT_") and name.endswith(("_KEY", "_SECRET", "_TOKEN")))
        }
        os.execve(sys.executable, command, owner_env)


def read_private_frame(fd: int, maximum: int) -> bytes:
    """Read exactly one bounded JSON message from an inherited pipe, then close it."""
    if type(fd) is not int or fd < 3:
        raise ValueError("private pipe descriptor required")
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise ValueError("private inherited pipe required")
        os.set_blocking(fd, False)
        deadline = time.monotonic() + _PIPE_TIMEOUT
        payload = bytearray()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                raise ValueError("private pipe timed out")
            chunk = os.read(fd, maximum + 1 - len(payload))
            if not chunk:
                break
            payload.extend(chunk)
            if len(payload) > maximum:
                raise ValueError("private frame too large")
        return bytes(payload)
    finally:
        os.close(fd)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("invalid private credential frame")
    return result


def parse_private_object(message: bytes) -> dict[str, object]:
    """Parse an operator-supplied JSON object with unambiguous field names."""
    result: object = json.loads(message, object_pairs_hook=_unique_object)
    if not isinstance(result, dict):
        raise TypeError("private JSON object required")
    return result


def parse_profile_credential(
    frame: bytes, profile_ref: str, *, environment: Literal["demo", "testnet", "mainnet"]
) -> ProfileCredential:
    try:
        if len(frame) > _MAX_CREDENTIAL_BYTES:
            raise ValueError
        document = parse_private_object(frame)
        fields = {"api_key", "api_secret"}
        oauth_approval = environment == "testnet" and "approved_oauth_uid" in document
        approved_uid: str | None = None
        if oauth_approval:
            fields.add("approved_oauth_uid")
            uid = document["approved_oauth_uid"]
            if not isinstance(uid, str) or not uid.isascii() or not uid.isdigit() or not 1 <= len(uid) <= 32:
                raise ValueError
            approved_uid = uid
        if environment in ("demo", "mainnet") or oauth_approval:
            fields |= {"environment", "profile_ref"}
            if document.get("environment") != environment or document.get("profile_ref") != profile_ref:
                raise ValueError
        elif environment != "testnet":
            raise ValueError
        if (
            set(document) != fields
            or not isinstance(document["api_key"], str)
            or not isinstance(document["api_secret"], str)
            or profile_ref in (document["api_key"], document["api_secret"])
        ):
            raise ValueError
        credential = BybitCredential(document["api_key"], document["api_secret"].encode("ascii"))
        return ProfileCredential(profile_ref, credential, approved_uid)
    except (TypeError, ValueError, OSError, RecursionError):
        raise ValueError("invalid private credential frame") from None


def read_profile_credential(
    fd: int, profile_ref: str, *, environment: Literal["demo", "testnet", "mainnet"]
) -> ProfileCredential:
    try:
        frame = read_private_frame(fd, _MAX_CREDENTIAL_BYTES)
    except (ValueError, OSError):
        raise ValueError("invalid private credential frame") from None
    return parse_profile_credential(frame, profile_ref, environment=environment)
