"""Receive one environment-bound DSH credential through a private local listener."""

import hmac
import re
import secrets
import socket
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from .bybit_private_frame import parse_private_object
from .local_socket_publication import LocalSocketPublication, socket_path

_LINK_SECONDS = 180
_PEER_SECONDS = 4
_LIMIT = 4096
_UID = re.compile(r"[0-9]{1,24}")
_CHALLENGE = re.compile(rb"[a-f0-9]{64}\n")
_OFFER_ID = re.compile(r"[a-z0-9_]{6,16}")
type OwnerEnvironment = Literal["testnet", "live"]
_DOMAINS = {"testnet": b"bybit-quant-owner-v1", "live": b"bybit-quant-mainnet-owner-v1"}


def _proof(
    domain: bytes, key: bytes, tag: bytes, challenge: bytes, nonce: bytes, uid: bytes, body: bytes = b""
) -> bytes:
    transcript = b"\n".join((domain, tag, challenge, nonce, uid, body))
    return hmac.digest(key, transcript, "sha256").hex().encode("ascii")


def _read(peer: socket.socket, limit: int, deadline: float, *, line: bool = False) -> bytes:
    data = bytearray()
    while len(data) <= limit:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        peer.settimeout(remaining)
        chunk = peer.recv(limit + 1 - len(data))
        if not chunk:
            return bytes(data)
        data.extend(chunk)
        if line and len(data) <= limit and b"\n" in data:
            return bytes(data)
    raise ValueError("Invalid native OAuth handoff frame")


def _receive(
    peer: socket.socket, key: bytes, expected_uid: str, deadline: float, environment: OwnerEnvironment
) -> tuple[str, str, bytes]:
    challenge_line = _read(peer, 65, deadline, line=True)
    if _CHALLENGE.fullmatch(challenge_line) is None:
        raise ValueError("Invalid native OAuth handoff challenge")
    challenge = challenge_line[:-1]
    nonce = secrets.token_hex(32).encode("ascii")
    uid = expected_uid.encode("ascii")
    domain = _DOMAINS[environment]
    peer.sendall(b"\n".join((nonce, uid, _proof(domain, key, b"receiver", challenge, nonce, uid), b"")))

    signature, separator, body = _read(peer, _LIMIT, deadline).partition(b"\n")
    if (
        not separator
        or not body.endswith(b"\n")
        or not hmac.compare_digest(signature, _proof(domain, key, b"transfer", challenge, nonce, uid, body))
    ):
        raise ValueError("Invalid native OAuth handoff proof")
    record = parse_private_object(body)
    key_value, secret_value = record.get("api_key"), record.get("api_secret")
    if (
        set(record) != {"version", "environment", "uid", "api_key", "api_secret"}
        or type(record["version"]) is not int
        or record["version"] != 1
        or record["environment"] != environment
        or record["uid"] != expected_uid
        or not isinstance(key_value, str)
        or not isinstance(secret_value, str)
    ):
        raise ValueError("Invalid native OAuth handoff account")
    return key_value, secret_value, _proof(domain, key, b"linked", challenge, nonce, uid) + b"\n"


def receive_bybit_owner_grant(
    expected_uid: str,
    show_code: Callable[[str], None],
    commit: Callable[[str, str], None],
    *,
    environment: OwnerEnvironment,
) -> None:
    """Publish a one-use offer, commit a verified pair, and confirm it on the same socket."""
    if sys.platform not in {"darwin", "linux"} or environment not in _DOMAINS or _UID.fullmatch(expected_uid) is None:
        raise ValueError("Native OAuth handoff requires a supported system and a Bybit UID")
    root = "/private/tmp" if sys.platform == "darwin" else "/tmp"
    prefix = "bq-oauth-"
    key = secrets.token_bytes(24)
    with tempfile.TemporaryDirectory(prefix=prefix, dir=root) as directory:
        folder = Path(directory)
        offer = folder.name.removeprefix(prefix)
        if _OFFER_ID.fullmatch(offer) is None:
            raise ValueError("Native OAuth handoff endpoint is unavailable")
        publication = LocalSocketPublication(socket_path(folder / "owner.sock"))
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                publication.bind(listener)
                listener.listen(2)
                publication.publish()
                show_code(f"{offer}.{key.hex()}")
                deadline = time.monotonic() + _LINK_SECONDS
                while (remaining := deadline - time.monotonic()) > 0:
                    listener.settimeout(remaining)
                    peer, _ = listener.accept()
                    with peer:
                        try:
                            api_key, api_secret, acknowledgment = _receive(
                                peer, key, expected_uid, min(deadline, time.monotonic() + _PEER_SECONDS), environment
                            )
                            publication.verify()
                        except (OSError, TypeError, ValueError, RecursionError):
                            continue
                        commit(api_key, api_secret)
                        try:
                            peer.sendall(acknowledgment)
                        except OSError:
                            # The durable record controls the terminal result if the browser has already closed.
                            pass
                        return
                raise TimeoutError
        finally:
            publication.close()
