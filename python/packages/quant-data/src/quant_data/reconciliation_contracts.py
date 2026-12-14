"""Typed, redacted reconciliation facts shared by native account owners."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum

from quant_data.commands import identifier
from quant_data.reconciliation_events import NativeEventEvidence

_MAX_JSON_BYTES = 1024 * 1024
_FORBIDDEN_KEY_PARTS = (
    "apikey",
    "apisecret",
    "secret",
    "token",
    "password",
    "authorization",
    "signature",
    "privatekey",
)


class ReconciliationEnvironment(StrEnum):
    DEMO = "demo"
    TESTNET = "testnet"
    MAINNET = "mainnet"


def encode_reconciliation_json(value: object, name: str) -> str:
    """Serialize bounded JSON while rejecting credentials and non-JSON values."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    if len(encoded.encode("utf-8")) > _MAX_JSON_BYTES:
        raise ValueError(f"{name} evidence exceeds bounded size")
    return encoded


def _reject_secret_keys(value: object) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = "".join(char for char in key.lower() if char.isalnum()) if isinstance(key, str) else ""
            if not normalized or any(part in normalized for part in _FORBIDDEN_KEY_PARTS):
                raise ValueError("credential-like reconciliation field is not allowed")
            _reject_secret_keys(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _reject_secret_keys(child)


@dataclass(frozen=True)
class ReconciliationEvidence:
    """One complete or protected join of private account reports."""

    session_id: str
    revision: int
    wallet: object
    positions: object
    orders: object
    executions: object
    complete: bool
    observed_at_ns: int
    generation: int = 0
    protected_reason: str | None = None
    native_events: tuple[NativeEventEvidence, ...] = ()
    environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET

    def __post_init__(self) -> None:
        identifier(self.session_id, "session_id")
        if not isinstance(self.environment, ReconciliationEnvironment):
            raise TypeError("typed reconciliation environment required")
        if type(self.revision) is not int or self.revision <= 0:
            raise ValueError("reconciliation revision must be positive")
        if type(self.complete) is not bool or type(self.observed_at_ns) is not int or self.observed_at_ns < 0:
            raise ValueError("invalid reconciliation metadata")
        if type(self.generation) is not int or self.generation < 0:
            raise ValueError("invalid reconciliation generation")
        if self.complete and self.protected_reason is not None:
            raise ValueError("complete evidence cannot carry a protected reason")
        if self.protected_reason is not None:
            identifier(self.protected_reason, "protected_reason")
        if not isinstance(self.native_events, tuple) or any(
            not isinstance(event, NativeEventEvidence) for event in self.native_events
        ):
            raise TypeError("native event evidence must be a typed tuple")
        if not isinstance(self.wallet, dict) or not isinstance(self.positions, (list, tuple)):
            raise TypeError("wallet and position evidence must be structured reports")
        if "performance_checkpoint" in self.wallet:
            raise ValueError("equity checkpoint must be derived during reconciliation")
        if not isinstance(self.orders, (list, tuple)) or not isinstance(self.executions, (list, tuple)):
            raise TypeError("order and execution evidence must be report arrays")
        for name, value in (
            ("wallet", self.wallet),
            ("positions", self.positions),
            ("orders", self.orders),
            ("executions", self.executions),
        ):
            _reject_secret_keys(value)
            encode_reconciliation_json(value, name)

    def encoded(self) -> tuple[str, str, str, str, str]:
        payloads: tuple[str, str, str, str] = (
            encode_reconciliation_json(self.wallet, "wallet"),
            encode_reconciliation_json(self.positions, "positions"),
            encode_reconciliation_json(self.orders, "orders"),
            encode_reconciliation_json(self.executions, "executions"),
        )
        metadata = encode_reconciliation_json(
            {
                # Historical Testnet revisions retain their original digest.
                **(
                    {"environment": self.environment.value}
                    if self.environment is not ReconciliationEnvironment.TESTNET
                    else {}
                ),
                "complete": self.complete,
                "generation": self.generation,
                "native_events": [
                    event.canonical() for event in sorted(self.native_events, key=_native_event_sort_key)
                ],
                "observed_at_ns": self.observed_at_ns,
                "protected_reason": self.protected_reason,
            },
            "reconciliation metadata",
        )
        digest = hashlib.sha256("|".join((*payloads, metadata)).encode("utf-8")).hexdigest()
        return payloads[0], payloads[1], payloads[2], payloads[3], digest


@dataclass(frozen=True)
class ReconciliationRecord:
    session_id: str
    generation: int
    revision: int
    evidence_digest: str
    wallet: object
    positions: object
    orders: object
    executions: object
    complete: bool
    protected_reason: str | None
    observed_at_ns: int
    environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET


@dataclass(frozen=True)
class AccountSessionRecord:
    """Credential-free account session projection; never exposes an ORM entity."""

    session_id: str
    environment: str
    account_ref: str
    expected_uid: str
    category: str
    generation: int
    status: str
    protected: bool
    protection_reason: str | None
    reconciliation_revision: int
    config_fingerprint: str


def _native_event_sort_key(event: NativeEventEvidence) -> tuple[str, str]:
    return event.event_id, event.event_type
