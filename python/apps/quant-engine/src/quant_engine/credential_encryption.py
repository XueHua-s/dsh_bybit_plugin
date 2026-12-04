"""Versioned authenticated secret envelopes interoperable with the standalone JS owner tools."""

import base64
import binascii
import json
import secrets
from pathlib import Path
from typing import Literal, cast

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .bybit_private_frame import parse_private_object
from .credential_key_store import master_key

FORMAT = "bybit-quant-secret-v1"
KEY_ID = "local-master-v1"
type SecretEnvironment = Literal["demo", "testnet", "live"]
type SecretPurpose = Literal[
    "bybit-credentials", "bybit-oauth-token", "bybit-oauth-init", "bybit-oauth-callback", "native-owner"
]
_FIELDS = {"format", "purpose", "environment", "context", "key_id", "nonce", "ciphertext", "tag"}
_RESERVED = {"format", "nonce", "ciphertext", "tag", "key_id"}
_ERROR = "Protected credential document invalid or unavailable"
_LIMIT = 16_384


def _aad(purpose: SecretPurpose, environment: SecretEnvironment, context: str) -> bytes:
    if (
        purpose
        not in {"bybit-credentials", "bybit-oauth-token", "bybit-oauth-init", "bybit-oauth-callback", "native-owner"}
        or environment not in {"demo", "testnet", "live"}
        or not isinstance(context, str)
        or len(context) > 256
        or (purpose == "native-owner") != bool(context)
    ):
        raise ValueError(_ERROR)
    return json.dumps(
        [FORMAT, purpose, environment, context, KEY_ID], ensure_ascii=False, separators=(",", ":")
    ).encode()


def _base64(value: object, *, exact: int | None = None) -> bytes:
    if not isinstance(value, str) or len(value) > _LIMIT * 2:
        raise ValueError(_ERROR)
    try:
        result = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError(_ERROR) from None
    if base64.b64encode(result).decode("ascii") != value or (exact is not None and len(result) != exact):
        raise ValueError(_ERROR)
    return result


def is_protected(document: dict[str, object]) -> bool:
    return bool(_RESERVED & document.keys())


def seal_document(
    document: dict[str, object],
    *,
    purpose: SecretPurpose,
    environment: SecretEnvironment,
    storage_path: Path,
    context: str = "",
) -> bytes:
    """Encrypt the complete document in memory before any filesystem publication."""
    try:
        aad = _aad(purpose, environment, context)
        plaintext = json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        if len(plaintext) > _LIMIT:
            raise ValueError(_ERROR)
        key = master_key(create=True, storage_path=storage_path)
        nonce = secrets.token_bytes(12)
        encrypted = AESGCM(key).encrypt(nonce, plaintext, aad)
        result = {
            "format": FORMAT,
            "purpose": purpose,
            "environment": environment,
            "context": context,
            "key_id": KEY_ID,
        }
        result.update(
            nonce=base64.b64encode(nonce).decode(),
            ciphertext=base64.b64encode(encrypted[:-16]).decode(),
            tag=base64.b64encode(encrypted[-16:]).decode(),
        )
        return json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
    except (TypeError, ValueError, OverflowError, RecursionError):
        raise ValueError(_ERROR) from None


def open_document(
    payload: bytes,
    *,
    purpose: SecretPurpose,
    environment: SecretEnvironment,
    storage_path: Path,
    context: str = "",
) -> dict[str, object]:
    """Read old plaintext without migration; protected records must authenticate the caller's exact scope."""
    try:
        aad = _aad(purpose, environment, context)
        document = parse_private_object(payload)
        if not is_protected(document):
            return document
        if set(document) != _FIELDS or any(
            document.get(field) != value
            for field, value in (
                ("format", FORMAT),
                ("purpose", purpose),
                ("environment", environment),
                ("context", context),
                ("key_id", KEY_ID),
            )
        ):
            raise ValueError(_ERROR)
        nonce = _base64(document["nonce"], exact=12)
        ciphertext = _base64(document["ciphertext"])
        tag = _base64(document["tag"], exact=16)
        if len(ciphertext) > _LIMIT:
            raise ValueError(_ERROR)
        key = master_key(create=False, storage_path=storage_path)
        plaintext = AESGCM(key).decrypt(nonce, ciphertext + tag, aad)
        return cast("dict[str, object]", parse_private_object(plaintext))
    except (InvalidTag, TypeError, ValueError, KeyError, OverflowError, RecursionError):
        raise ValueError(_ERROR) from None
