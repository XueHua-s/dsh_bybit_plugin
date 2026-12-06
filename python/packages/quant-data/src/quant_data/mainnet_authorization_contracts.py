"""Credential-free, bounded material for a single operator authorization."""

import json
import re
from dataclasses import dataclass
from decimal import Decimal

from .commands import decimal_text, fingerprint, identifier
from .equity_history import equity_amount
from .reconciliation_contracts import encode_reconciliation_json

NANOSECONDS = 1_000_000_000
APPROVAL_WINDOW_NS = 120 * NANOSECONDS
_MAX_I64 = 2**63 - 1


def counter(value: object) -> int:
    if type(value) is not int or not 0 <= value <= _MAX_I64:
        raise ValueError("invalid Mainnet authority counter")
    return value


def digest_ref(value: object) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("invalid Mainnet authority digest")
    return value


@dataclass(frozen=True)
class MainnetActivationLimits:
    """Operator-owned policy bound to every approval through its versioned fingerprint."""

    symbols: tuple[str, ...]
    risk_policy_digest: str
    minimum_available_margin_usdt: Decimal
    max_order_notional_usdt: Decimal
    max_total_notional_usdt: Decimal
    max_duration_seconds: int
    strategy_roster: tuple[tuple[str, str, str, str], ...] = ()

    def __post_init__(self) -> None:
        digest_ref(self.risk_policy_digest)
        if (
            not isinstance(self.symbols, tuple)
            or not 1 <= len(self.symbols) <= 50
            or any(
                not isinstance(item, str) or re.fullmatch(r"[A-Z0-9]{1,20}USDT", item) is None for item in self.symbols
            )
            or len(set(self.symbols)) != len(self.symbols)
        ):
            raise ValueError("invalid Mainnet approval symbols")
        object.__setattr__(self, "symbols", tuple(sorted(self.symbols)))
        for amount in (
            self.minimum_available_margin_usdt,
            self.max_order_notional_usdt,
            self.max_total_notional_usdt,
        ):
            decimal_text(amount)
            if amount <= 0:
                raise ValueError("Mainnet approval limits must be positive")
        if self.max_total_notional_usdt < self.max_order_notional_usdt:
            raise ValueError("Mainnet order limit exceeds approved total exposure")
        if not 0 < counter(self.max_duration_seconds) <= _MAX_I64 // NANOSECONDS:
            raise ValueError("invalid Mainnet authorization duration")

    def fields(self) -> dict[str, object]:
        return {
            "symbols": self.symbols,
            "risk_policy_digest": self.risk_policy_digest,
            # Omit empty rosters to preserve pre-automation preview digests.
            **({"strategy_roster": self.strategy_roster} if self.strategy_roster else {}),
            "minimum_available_margin_usdt": decimal_text(self.minimum_available_margin_usdt),
            "max_order_notional_usdt": decimal_text(self.max_order_notional_usdt),
            "max_total_notional_usdt": decimal_text(self.max_total_notional_usdt),
            "max_duration_seconds": self.max_duration_seconds,
        }

    @classmethod
    def parse(cls, value: object) -> "MainnetActivationLimits":
        if not isinstance(value, dict) or not isinstance(symbols := value.get("symbols"), list):
            raise TypeError("invalid Mainnet approval limits")
        if not all(isinstance(symbol, str) for symbol in symbols):
            raise ValueError("invalid Mainnet approval symbols")
        roster = value.get("strategy_roster", [])
        if not isinstance(roster, list) or len(roster) > 128:
            raise ValueError("invalid Mainnet approval roster")
        rows: list[tuple[str, str, str, str]] = []
        for row in roster:
            if not isinstance(row, list) or len(row) != 4 or not all(isinstance(item, str) for item in row):
                raise ValueError("invalid Mainnet approval roster")
            rows.append((row[0], row[1], row[2], digest_ref(row[3])))
        return cls(
            tuple(symbols),
            digest_ref(value.get("risk_policy_digest")),
            equity_amount(value.get("minimum_available_margin_usdt")),
            equity_amount(value.get("max_order_notional_usdt")),
            equity_amount(value.get("max_total_notional_usdt")),
            counter(value.get("max_duration_seconds")),
            tuple(rows),
        )


@dataclass(frozen=True)
class MainnetActivationPreview:
    request_digest: str
    session_id: str
    generation: int
    reconciliation_revision: int
    account_config_digest: str
    facts_digest: str
    native_event_cursor: int
    limits: MainnetActivationLimits
    duration_seconds: int
    prepared_at_ns: int

    @property
    def approval_expires_at_ns(self) -> int:
        return self.prepared_at_ns + APPROVAL_WINDOW_NS

    @property
    def digest(self) -> str:
        return fingerprint(self.canonical())

    def canonical(self) -> str:
        return encode_reconciliation_json(
            {
                "schema": "bybit-mainnet-approval-v1",
                "request_digest": self.request_digest,
                "session_id": self.session_id,
                "generation": self.generation,
                "reconciliation_revision": self.reconciliation_revision,
                "account_config_digest": self.account_config_digest,
                "facts_digest": self.facts_digest,
                "native_event_cursor": self.native_event_cursor,
                "limits": self.limits.fields(),
                "duration_seconds": self.duration_seconds,
                "prepared_at_ns": self.prepared_at_ns,
            },
            "Mainnet activation preview",
        )

    @classmethod
    def parse(cls, document: str) -> "MainnetActivationPreview":
        value = json.loads(document)
        if not isinstance(value, dict) or not isinstance(session_id := value.get("session_id"), str):
            raise TypeError("invalid Mainnet activation preview")
        result = cls(
            digest_ref(value.get("request_digest")),
            identifier(session_id, "session"),
            counter(value.get("generation")),
            counter(value.get("reconciliation_revision")),
            digest_ref(value.get("account_config_digest")),
            digest_ref(value.get("facts_digest")),
            counter(value.get("native_event_cursor")),
            MainnetActivationLimits.parse(value.get("limits")),
            counter(value.get("duration_seconds")),
            counter(value.get("prepared_at_ns")),
        )
        if result.canonical() != document or not 0 < result.duration_seconds <= result.limits.max_duration_seconds:
            raise ValueError("invalid Mainnet activation preview")
        return result


@dataclass(frozen=True)
class MainnetActivationReceipt:
    sequence: int
    preview: MainnetActivationPreview
    confirmed_revision: int
    confirmed_at_ns: int

    @property
    def expires_at_ns(self) -> int:
        return self.confirmed_at_ns + self.preview.duration_seconds * NANOSECONDS
