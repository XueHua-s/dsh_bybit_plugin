"""Open pinned Bybit sockets and share observed upgrade cooldowns by origin."""

import logging
from collections.abc import Collection
from dataclasses import dataclass
from threading import Lock
from time import monotonic, time
from typing import Literal
from urllib.parse import urlsplit

from quant_execution.bybit_proxy import mainnet_proxy_url
from quant_execution.bybit_read_limits import http_cooldown_seconds
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import InvalidStatus

PRIVATE_MESSAGE_LIMIT = 256 * 1024
_ORIGIN_DEADLINES: dict[str, float] = {}
_LOCK = Lock()


@dataclass(frozen=True, slots=True)
class _ConnectionSettings:
    open_timeout: float
    close_timeout: float
    max_size: int
    ping_interval: float | None


_SETTINGS = {
    "public": _ConnectionSettings(10, 10, 1024**2, 20),
    "private": _ConnectionSettings(5, 2, PRIVATE_MESSAGE_LIMIT, None),
    "capture": _ConnectionSettings(8, 3, 2 * 1024**2, 20),
}


class BybitWebSocketRateLimited(ConnectionError):
    def __init__(self, delay_seconds: float) -> None:
        super().__init__("bybit_websocket_rate_limited")
        self.delay_seconds = delay_seconds


class _NoRedirectConnect(connect):
    def process_redirect(self, exc: Exception) -> Exception:
        if isinstance(exc, InvalidStatus) and 300 <= exc.response.status_code < 400:
            return ConnectionError("bybit_websocket_redirect_denied")
        return exc


def _remaining_seconds(origin: str) -> float:
    with _LOCK:
        remaining = _ORIGIN_DEADLINES.get(origin, 0) - monotonic()
        if remaining <= 0:
            _ORIGIN_DEADLINES.pop(origin, None)
        return max(0, remaining)


def _defer(origin: str, delay: float) -> float:
    with _LOCK:
        now = monotonic()
        until = max(_ORIGIN_DEADLINES.get(origin, 0), now + delay)
        _ORIGIN_DEADLINES[origin] = until
        return max(delay, until - now)


async def connect_bybit_websocket(
    url: str,
    allowed_urls: Collection[str],
    *,
    mode: Literal["public", "private", "capture"],
    proxy_url: str | None = None,
) -> ClientConnection:
    if url not in allowed_urls:
        raise ConnectionError("bybit_websocket_endpoint_denied")
    origin = urlsplit(url).netloc
    remaining = _remaining_seconds(origin)
    if remaining > 0:
        raise BybitWebSocketRateLimited(remaining)

    settings = _SETTINGS[mode]
    # Wire logging can include private authentication frames and upstream response text.
    silent = logging.Logger("bybit.websocket.wire")  # noqa: LOG001 - isolate the transport logger
    silent.disabled = True
    try:
        return await _NoRedirectConnect(
            url,
            proxy=mainnet_proxy_url(proxy_url) if proxy_url is not None else None,
            open_timeout=settings.open_timeout,
            close_timeout=settings.close_timeout,
            max_size=settings.max_size,
            max_queue=16,
            ping_interval=settings.ping_interval,
            logger=silent,
        )
    except InvalidStatus as exc:
        response = exc.response
        hints = response.headers.get_all("Retry-After")
        delay = http_cooldown_seconds(
            response.status_code,
            retry_after=hints[0] if len(hints) == 1 else None,
            observed_at=time(),
            body=response.body,
        )
        if delay is not None:
            raise BybitWebSocketRateLimited(_defer(origin, delay)) from None
        raise ConnectionError("bybit_websocket_handshake_refused") from None
