"""Parse scoped, expiring commands supplied by the trusted launcher."""

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from time import time_ns
from typing import Literal, cast

from quant_data.ledger import CommandLedger

_MS = 1_000_000
_APPROVAL_LIFETIME_MS = 300_000
_DECIMAL = re.compile(r"[0-9]{1,19}(?:\.[0-9]{1,18})?\Z")


@dataclass(frozen=True)
class OperatorReceipt:
    outcome: str
    reasons: tuple[str, ...] = ()
    command_id: str | None = None

    def facts(self, ledger: CommandLedger) -> dict[str, object]:
        record = None if self.command_id is None else ledger.get(self.command_id)
        return {
            "outcome": self.outcome,
            "reasons": self.reasons,
            "command_id": self.command_id,
            "client_order_id": None if record is None else record.native_client_order_id,
            "command_state": None if record is None else record.state.value,
            "cumulative_filled": None if record is None else str(record.cumulative_filled),
        }


def parse_operator_frame(
    frame: bytes,
    fields: set[str],
    *,
    session_id: str,
    account_ref: str,
    profile_ref: str,
    optional: frozenset[str] = frozenset(),
    environment: Literal["demo", "testnet"] = "testnet",
) -> tuple[dict[str, object], int]:
    data = _parse_scoped_frame(
        frame,
        fields | {"expires_at_ms"},
        session_id=session_id,
        account_ref=account_ref,
        profile_ref=profile_ref,
        optional=optional,
        environment=environment,
    )
    expires = data["expires_at_ms"]
    if type(expires) is not int or not 0 < expires - time_ns() // _MS <= _APPROVAL_LIFETIME_MS:
        raise ValueError("operator_frame_expiry_invalid")
    request_id = data.get("request_id")
    if isinstance(request_id, str) and request_id.startswith("strategy-"):
        raise ValueError("operator_frame_reserved_request_id")
    return data, expires * _MS


def parse_testnet_frame(
    frame: bytes,
    fields: set[str],
    *,
    session_id: str,
    account_ref: str,
    profile_ref: str,
    optional: frozenset[str] = frozenset(),
) -> dict[str, object]:
    return _parse_scoped_frame(
        frame,
        fields,
        session_id=session_id,
        account_ref=account_ref,
        profile_ref=profile_ref,
        optional=optional,
        environment="testnet",
    )


def _parse_scoped_frame(
    frame: bytes,
    fields: set[str],
    *,
    session_id: str,
    account_ref: str,
    profile_ref: str,
    optional: frozenset[str],
    environment: Literal["demo", "testnet"],
) -> dict[str, object]:
    if environment not in ("demo", "testnet"):
        raise ValueError("operator_frame_scope_invalid")
    scope = {
        "environment": environment,
        "session_id": session_id,
        "account_ref": account_ref,
        "profile_ref": profile_ref,
    }
    data = parse_json_object(frame)
    required = scope.keys() | fields
    if not required <= data.keys() <= required | optional or any(data[name] != value for name, value in scope.items()):
        raise ValueError("operator_frame_scope_invalid")
    return {key: value for key, value in data.items() if key not in scope}


def parse_json_object(frame: bytes) -> dict[str, object]:
    return require_object(json.loads(frame, object_pairs_hook=_unique_object))


def require_object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise TypeError("operator_frame_object_required")
    return cast(dict[str, object], value)


def decimal_string(value: object) -> Decimal:
    if not isinstance(value, str) or _DECIMAL.fullmatch(value) is None:
        raise ValueError("operator_frame_decimal_required")
    return Decimal(value)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("operator_frame_duplicate_field")
    return data
