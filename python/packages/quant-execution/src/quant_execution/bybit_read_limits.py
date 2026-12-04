"""Honor observed venue delays without retrying or storing credentials."""

import json
from email.message import Message
from email.utils import parsedate_to_datetime
from threading import Lock
from time import monotonic, time
from typing import Literal, Never
from urllib.error import HTTPError

from .bybit_preflight import BybitRestEndpoint, ProviderUnavailable

_MIN_BACKOFF_SECONDS = 1.0
_IP_BACKOFF_SECONDS = 600.0
_FORBIDDEN_PREFIX_BYTES = 4_096
_LOCK = Lock()
_ORIGIN_UNTIL: dict[BybitRestEndpoint, float] = {}


class BybitReadRateLimited(ProviderUnavailable):
    def __init__(self, outcome: Literal["rate_limited", "cooldown"]) -> None:
        self.outcome: Literal["rate_limited", "cooldown"] = outcome
        super().__init__("exchange_read_rate_limited" if outcome == "rate_limited" else "exchange_read_cooldown")


def _digits(value: str) -> int | None:
    return int(value) if len(value) <= 16 and value.isascii() and value.isdecimal() else None


def _retry_after(value: str | None, observed_at: float) -> float:
    value = (value or "").strip()
    if not value or len(value) > 64:
        return 0.0
    seconds = _digits(value)
    if seconds is not None:
        return float(seconds)
    try:
        date = parsedate_to_datetime(value)
        return 0.0 if date.tzinfo is None else date.timestamp() - observed_at
    except (ValueError, TypeError, OverflowError, OSError):
        return 0.0


def http_cooldown_seconds(
    status: int,
    *,
    retry_after: str | None,
    observed_at: float,
    body: bytes = b"",
) -> float | None:
    """Classify a Bybit HTTP rate limit at a REST request or WebSocket upgrade."""
    if status == 429:
        minimum = _MIN_BACKOFF_SECONDS
    elif status == 403 and b"access too frequent" in body[:_FORBIDDEN_PREFIX_BYTES].lower():
        minimum = _IP_BACKOFF_SECONDS
    else:
        return None
    return max(minimum, _retry_after(retry_after, observed_at))


def _rate_code(body: bytes) -> int | None:
    # Ordinary reads already decode their response in the endpoint parser.
    if b"10006" not in body and b"429" not in body:
        return None
    try:
        document = json.loads(body)
    except (ValueError, RecursionError):
        return None
    code = document.get("retCode") if isinstance(document, dict) else None
    return code if type(code) is int and code in (429, 10006) else None


class BybitReadLimits:
    """Share origin-wide delays across readers in the process."""

    def __init__(self, endpoint: BybitRestEndpoint) -> None:
        self._endpoint = endpoint
        self._route_until: dict[str, float] = {}

    def check(self, path: str) -> None:
        with _LOCK:
            deadline = max(_ORIGIN_UNTIL.get(self._endpoint, 0), self._route_until.get(path, 0))
            if monotonic() < deadline:
                raise BybitReadRateLimited("cooldown")

    def _defer(self, path: str | None, delay: float) -> Never:
        with _LOCK:
            until = monotonic() + delay
            if path is None:
                _ORIGIN_UNTIL[self._endpoint] = max(_ORIGIN_UNTIL.get(self._endpoint, 0), until)
            else:
                self._route_until[path] = max(self._route_until.get(path, 0), until)
        raise BybitReadRateLimited("rate_limited")

    def observe_http_error(self, error: HTTPError) -> None:
        body = error.read(_FORBIDDEN_PREFIX_BYTES) if error.code == 403 else b""
        delay = http_cooldown_seconds(
            error.code,
            retry_after=error.headers.get("Retry-After") if error.headers is not None else None,
            observed_at=time(),
            body=body,
        )
        if delay is not None:
            self._defer(None, delay)

    def observe_v5(self, path: str, body: bytes, headers: Message | None) -> None:
        code = _rate_code(body)
        if code is None:
            return
        observed = time()
        retry_after = headers.get("Retry-After") if headers is not None else None
        delay = max(_MIN_BACKOFF_SECONDS, _retry_after(retry_after, observed))
        if code == 10006 and headers is not None:
            reset = _digits((headers.get("X-Bapi-Limit-Reset-Timestamp") or "").strip())
            if reset is not None:
                delay = max(delay, reset / 1_000 - observed)
        self._defer(path if code == 10006 else None, delay)
