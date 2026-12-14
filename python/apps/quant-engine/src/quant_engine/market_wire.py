"""Validate scalar values from the public Bybit V5 JSON wire format."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import cast

MAX_EVENT_TIME_MS = 253402300799999
MAX_SEQUENCE = (1 << 53) - 1
MAX_CLOCK_SKEW_SECONDS = 5


def decode_frame(raw: str | bytes) -> Mapping[str, object]:
    try:
        decoded: object = json.loads(raw, parse_float=Decimal)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return {}
    return cast(Mapping[str, object], decoded) if isinstance(decoded, dict) else {}


def timestamp_ms(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        return None
    if isinstance(value, Decimal) and (not value.is_finite() or value != value.to_integral_value()):
        return None
    return int(value) if 0 < value <= MAX_EVENT_TIME_MS else None


def sequence(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and 0 < value <= MAX_SEQUENCE:
        return value
    return None


def market_number(value: object, *, allow_zero: bool = False, allow_negative: bool = False) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, Decimal, str)):
        return None
    text = str(value)
    if len(text) > 64:
        return None
    try:
        parsed = Decimal(text)
    except InvalidOperation:
        return None
    if (
        not parsed.is_finite()
        or (not allow_negative and parsed < 0)
        or (not allow_zero and parsed == 0)
        or abs(parsed.adjusted()) > 100
    ):
        return None
    return parsed


def plausible_event_time(event_time_ms: int, now: datetime) -> bool:
    return event_time_ms / 1000 <= now.timestamp() + MAX_CLOCK_SKEW_SECONDS
