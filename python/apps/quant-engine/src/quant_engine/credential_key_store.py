"""Synchronous master-key access; no plaintext-file fallback or secret command arguments."""

import base64
import binascii
import os
import secrets
import subprocess
import sys
from pathlib import Path

from .credential_files import absolute, read_document

KEY_FILE_ENV = "BYBIT_QUANT_VAULT_KEY_FILE"
SERVICE = "bybit-quant.local-vault"
ACCOUNT = "local-master-v1"
_ERROR = "Secure credential key unavailable"


def decode_master_key(value: bytes) -> bytes:
    """One canonical base64-encoded 256-bit key, optionally followed by one LF."""
    encoded = value[:-1] if value.endswith(b"\n") else value
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError(_ERROR) from None
    if len(decoded) != 32 or base64.b64encode(decoded) != encoded:
        raise ValueError(_ERROR)
    return decoded


def _run(arguments: list[str], payload: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C"}
    for name in ("HOME", "USER", "LOGNAME"):
        if name in os.environ:
            environment[name] = os.environ[name]
    try:
        return subprocess.run(
            ["/usr/bin/security", *arguments],
            input=payload,
            capture_output=True,
            env=environment,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise ValueError(_ERROR) from None


def _lookup() -> bytes | None:
    result = _run(["find-generic-password", "-s", SERVICE, "-a", ACCOUNT, "-w"])
    if result.returncode != 0:
        return None
    return decode_master_key(result.stdout)


def master_key(*, create: bool, storage_path: Path) -> bytes:
    """Explicit external mounts win. Decryption never creates a key; Keychain adds never replace one."""
    try:
        configured = os.environ.get(KEY_FILE_ENV)
        if configured is not None:
            if not configured:
                raise ValueError(_ERROR)
            key_path = absolute(Path(configured))
            record = absolute(storage_path)
            if key_path == record or key_path.is_relative_to(record.parent):
                raise ValueError(_ERROR)
            return decode_master_key(read_document(key_path, 45).payload)
        if sys.platform != "darwin":
            raise ValueError(_ERROR)
        existing = _lookup()
        if existing is not None:
            return existing
        if not create:
            raise ValueError(_ERROR)
        candidate = base64.b64encode(secrets.token_bytes(32))
        # security's documented interactive protocol reads commands on stdin.
        # No -U: Keychain's uniqueness constraint resolves concurrent creators without replacing a winner.
        command = (
            b"add-generic-password -s " + SERVICE.encode() + b" -a " + ACCOUNT.encode() + b" -w " + candidate + b"\n"
        )
        _run(["-i"], command)
        winner = _lookup()
        if winner is None:
            raise ValueError(_ERROR)
        return winner
    except (OSError, ValueError):
        raise ValueError(_ERROR) from None
