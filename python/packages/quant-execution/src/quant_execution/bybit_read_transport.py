"""Sign and send bounded GET requests to one pinned Bybit origin."""

import hashlib
import hmac
import time
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from email.message import Message
from typing import Protocol
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .bybit_klines import KLINE_PATH
from .bybit_preflight import BybitRestEndpoint, ProfileBinding, ProviderUnavailable
from .bybit_proxy import MainnetProxyHttpsHandler
from .bybit_read_limits import BybitReadLimits
from .bybit_report_reader import parse_v5_result
from .bybit_risk_reference import (
    ACCOUNT_INFO_PATH,
    FEE_RATE_PATH,
    MARK_HISTORY_PATH,
    PUBLIC_FUNDING_HISTORY_PATH,
    RISK_LIMIT_PATH,
)
from .bybit_transaction_log import TRANSACTION_LOG_PATH

TESTNET_ENDPOINT = BybitRestEndpoint.TESTNET.value
PUBLIC_PAPER_ORDERBOOK_PATH = "/v5/market/orderbook"
PUBLIC_PAPER_TICKERS_PATH = "/v5/market/tickers"
_PUBLIC_PATHS = frozenset(
    {KLINE_PATH, PUBLIC_PAPER_ORDERBOOK_PATH, PUBLIC_PAPER_TICKERS_PATH, PUBLIC_FUNDING_HISTORY_PATH}
)
_RECV_WINDOW_MS = 5_000
_MAX_RESPONSE_BYTES = 1_000_000
_READ_PATHS = frozenset(
    {
        "/v5/user/query-api",
        "/v5/account/wallet-balance",
        ACCOUNT_INFO_PATH,
        FEE_RATE_PATH,
        MARK_HISTORY_PATH,
        RISK_LIMIT_PATH,
        TRANSACTION_LOG_PATH,
        "/v5/market/instruments-info",
        "/v5/order/realtime",
        "/v5/order/history",
        "/v5/position/list",
        "/v5/execution/list",
    }
)


@dataclass(frozen=True, repr=False)
class BybitCredential:
    """Short-lived secret material delivered only by a trusted host resolver."""

    api_key: str
    api_secret: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if (
            not isinstance(self.api_key, str)
            or not 8 <= len(self.api_key) <= 128
            or any(char.isspace() for char in self.api_key)
        ):
            raise ValueError("invalid api key")
        if not isinstance(self.api_secret, bytes) or not 16 <= len(self.api_secret) <= 256:
            raise ValueError("invalid api secret")
        if any(byte < 33 or byte > 126 for byte in self.api_secret):
            raise ValueError("invalid api secret")


class CredentialResolver(Protocol):
    """Host-owned credential lookup; implementations must not use model input."""

    def resolve(self, profile_ref: str) -> BybitCredential | None: ...


class ReadTransport(Protocol):
    """Only the fixed GET primitive needed by this provider."""

    def get(
        self,
        url: str,
        query: str,
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> bytes: ...


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req: Request, fp: object, code: int, msg: str, headers: Message, newurl: str) -> None:
        raise ProviderUnavailable("redirect_denied")


class UrllibReadTransport:
    """Bounded HTTPS GET transport with exact host and redirect denial."""

    def __init__(
        self,
        max_response_bytes: int = _MAX_RESPONSE_BYTES,
        *,
        endpoint: BybitRestEndpoint = BybitRestEndpoint.TESTNET,
        proxy_url: str | None = None,
    ) -> None:
        if not 1_024 <= max_response_bytes <= 10_000_000:
            raise ValueError("invalid response cap")
        if not isinstance(endpoint, BybitRestEndpoint):
            raise TypeError("invalid Bybit REST endpoint")
        self._origin = urlsplit(endpoint.value).netloc
        self._max_response_bytes = max_response_bytes
        self._limits = BybitReadLimits(endpoint)
        if proxy_url is not None:
            if endpoint is not BybitRestEndpoint.MAINNET:
                raise ValueError("Explicit Bybit proxy requires Mainnet")
            self._opener = build_opener(ProxyHandler({}), MainnetProxyHttpsHandler(proxy_url), _NoRedirect)
        elif endpoint is BybitRestEndpoint.DEMO:
            self._opener = build_opener(ProxyHandler({}), _NoRedirect)
        else:
            self._opener = build_opener(_NoRedirect)

    def get(
        self,
        url: str,
        query: str,
        headers: Mapping[str, str],
        timeout_seconds: float,
    ) -> bytes:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != self._origin or parsed.query or parsed.fragment:
            raise ProviderUnavailable("endpoint_denied")
        if parsed.path not in _READ_PATHS and parsed.path not in _PUBLIC_PATHS:
            raise ProviderUnavailable("path_denied")
        self._limits.check(parsed.path)
        target = f"{url}?{query}" if query else url
        request = Request(target, method="GET", headers=dict(headers))
        try:
            with self._opener.open(request, timeout=timeout_seconds) as response:
                payload = response.read(self._max_response_bytes + 1)
                if len(payload) > self._max_response_bytes:
                    raise ProviderUnavailable("response_too_large")
                self._limits.observe_v5(parsed.path, payload, getattr(response, "headers", None))
        except HTTPError as failure:
            try:
                self._limits.observe_http_error(failure)
            except ProviderUnavailable as limited:
                raise limited from None
            except Exception:  # noqa: BLE001 - HTTP error contents are untrusted
                raise ProviderUnavailable("transport_failed") from None
            finally:
                with suppress(OSError, ValueError):
                    failure.close()
            raise ProviderUnavailable("transport_failed") from None
        except ProviderUnavailable:
            raise
        except Exception:  # noqa: BLE001 - transport is a secret-bearing boundary; sanitize all failures
            raise ProviderUnavailable("transport_failed") from None
        return payload


def _canonical_query(params: Mapping[str, str | int]) -> str:
    return urlencode(sorted((key, str(value)) for key, value in params.items()), doseq=False)


def bybit_signature_headers(credential: BybitCredential, timestamp_ms: int, content: bytes) -> dict[str, str]:
    timestamp, recv_window = str(timestamp_ms), str(_RECV_WINDOW_MS)
    prefix = (timestamp + credential.api_key + recv_window).encode("utf-8")
    return {
        "X-BAPI-API-KEY": credential.api_key,
        "X-BAPI-SIGN": hmac.new(credential.api_secret, prefix + content, hashlib.sha256).hexdigest(),
        "X-BAPI-SIGN-TYPE": "2",
        "X-BAPI-TIMESTAMP": timestamp,
        "X-BAPI-RECV-WINDOW": recv_window,
    }


class BybitSignedReader:
    """Bind credentials, clock, allowed paths and signing to one explicit Bybit environment."""

    def __init__(
        self,
        endpoint: BybitRestEndpoint,
        resolver: CredentialResolver,
        transport: ReadTransport,
        clock_ms: Callable[[], int] | None,
        timeout_seconds: float,
    ) -> None:
        if not isinstance(endpoint, BybitRestEndpoint):
            raise TypeError("invalid Bybit REST endpoint")
        if not 0.1 <= timeout_seconds <= 10:
            raise ValueError("invalid Bybit read boundary")
        self._endpoint = endpoint
        self._resolver = resolver
        self._transport = transport
        self._clock_ms = clock_ms or (lambda: time.time_ns() // 1_000_000)
        self._timeout_seconds = timeout_seconds

    def _require_profile(self, profile: ProfileBinding) -> None:
        if not self._endpoint.matches(profile):
            raise ProviderUnavailable("profile_denied")

    def resolve(self, profile: ProfileBinding) -> BybitCredential:
        self._require_profile(profile)
        credential = self._resolver.resolve(profile.profile_ref)
        if credential is None:
            raise ProviderUnavailable("credential_unavailable")
        return credential

    def read(
        self,
        profile: ProfileBinding,
        path: str,
        params: Mapping[str, str],
        *,
        credential: BybitCredential | None = None,
        timeout_seconds: float | None = None,
    ) -> Mapping[str, object]:
        self._require_profile(profile)
        if path not in _READ_PATHS:
            raise ProviderUnavailable("path_denied")
        if credential is None:
            credential = self.resolve(profile)
        query = _canonical_query(params)
        headers = bybit_signature_headers(credential, self.now(), query.encode("utf-8"))
        timeout = self._timeout_seconds if timeout_seconds is None else min(self._timeout_seconds, timeout_seconds)
        body = self._transport.get(self._endpoint.value + path, query, headers, timeout)
        return parse_v5_result(body)

    def public(self, path: str, params: Mapping[str, str]) -> Mapping[str, object]:
        if path not in _PUBLIC_PATHS:
            raise ProviderUnavailable("path_denied")
        body = self._transport.get(
            self._endpoint.value + path, _canonical_query(params), {}, min(self._timeout_seconds, 3.0)
        )
        return parse_v5_result(body)

    def now(self) -> int:
        value = self._clock_ms()
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ProviderUnavailable("clock_invalid")
        return value
