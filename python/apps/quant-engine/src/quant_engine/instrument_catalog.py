"""A bounded, credential-free catalog of Testnet spot and USDT perpetual instruments."""

import hashlib
from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass
from threading import Lock
from time import monotonic, time_ns
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.bybit_read_transport import TESTNET_ENDPOINT, ReadTransport, UrllibReadTransport
from quant_execution.bybit_report_reader import parse_v5_result, report_rows

from .bybit_public_instrument import InstrumentCategory
from .market_stream_api import EpochMilliseconds, ErrorResponse
from .monitoring import ContractModel

_PATH = "/v5/market/instruments-info"
_LINEAR_LIMIT = 500
_CATALOG_LIMIT = 3000
_PAGE_LIMIT = 100
_REFRESH_SECONDS = 60
_RETRY_SECONDS = 5
_Cursor = Annotated[str, Field(pattern=r"^[0-9a-f]{64}\.[A-Z0-9]{2,32}$")]


class InstrumentCatalogEntry(ContractModel):
    symbol: Annotated[str, Field(pattern=r"^[A-Z0-9]{2,32}$")]
    base_asset: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,24}$")]
    quote_asset: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,24}$")]
    status: Literal["PreLaunch", "PendingOpen", "Trading", "Delivering", "Settling", "Closed"]


class InstrumentCatalogPage(ContractModel):
    environment: Literal["testnet"] = "testnet"
    source: Literal["bybit_v5_public_instruments"] = "bybit_v5_public_instruments"
    category: InstrumentCategory
    execution_ready: Literal[False] = False
    observed_at_ms: EpochMilliseconds
    instruments: Annotated[tuple[InstrumentCatalogEntry, ...], Field(max_length=_PAGE_LIMIT)]
    next_cursor: _Cursor | None


@dataclass(frozen=True, slots=True)
class _Snapshot:
    digest: str
    observed_at_ms: int
    refreshed_at: float
    instruments: tuple[InstrumentCatalogEntry, ...]
    symbols: tuple[str, ...]


class InstrumentCatalog:
    """Keep one read projection per category and pace upstream refresh attempts."""

    def __init__(self, transport: ReadTransport | None = None) -> None:
        self._transport = UrllibReadTransport(max_response_bytes=3_000_000) if transport is None else transport
        self._cache: dict[InstrumentCategory, _Snapshot] = {}
        self._retry_at: dict[InstrumentCategory, float] = {}
        self._locks = {"spot": Lock(), "linear": Lock()}

    def _refresh(self, category: InstrumentCategory) -> _Snapshot:
        def read(path: str, query: Mapping[str, str]) -> Mapping[str, object]:
            result = parse_v5_result(self._transport.get(TESTNET_ENDPOINT + path, urlencode(query), {}, 2.5))
            rows = result.get("list")
            linear = category == "linear"
            if (
                result.get("category") != category
                or not isinstance(rows, list)
                or len(rows) > (_LINEAR_LIMIT if linear else _CATALOG_LIMIT)
                or (not linear and result.get("nextPageCursor") not in (None, ""))
            ):
                raise ProviderUnavailable("catalog_page_invalid")
            return result

        query = {"category": category}
        if category == "linear":
            query["limit"] = str(_LINEAR_LIMIT)
        results: dict[str, InstrumentCatalogEntry] = {}
        for count, row in enumerate(report_rows(read, _PATH, query), 1):
            if count > _CATALOG_LIMIT:
                raise ProviderUnavailable("catalog_size_limit")
            if category == "linear":
                contract, settlement = row.get("contractType"), row.get("settleCoin")
                if contract not in ("LinearPerpetual", "LinearFutures") or not isinstance(settlement, str):
                    raise ProviderUnavailable("catalog_product_invalid")
                if contract != "LinearPerpetual" or settlement != "USDT":
                    continue
            entry = InstrumentCatalogEntry.model_validate(
                {
                    "symbol": row.get("symbol"),
                    "base_asset": row.get("baseCoin"),
                    "quote_asset": row.get("quoteCoin"),
                    "status": row.get("status"),
                }
            )
            if (
                entry.symbol in results
                or entry.symbol != entry.base_asset + entry.quote_asset
                or (category == "linear" and entry.quote_asset != "USDT")
            ):
                raise ProviderUnavailable("catalog_identity_invalid")
            results[entry.symbol] = entry
        if not results:
            raise ProviderUnavailable("catalog_empty")
        symbols = tuple(sorted(results))
        instruments = tuple(results[symbol] for symbol in symbols)
        digest = hashlib.sha256(category.encode())
        for entry in instruments:
            digest.update(b"\0")
            digest.update(entry.model_dump_json().encode())
        return _Snapshot(digest.hexdigest(), time_ns() // 1_000_000, monotonic(), instruments, symbols)

    def _snapshot(self, category: InstrumentCategory) -> _Snapshot:
        existing = self._cache.get(category)
        if existing is not None and monotonic() - existing.refreshed_at < _REFRESH_SECONDS:
            return existing
        lock = self._locks[category]
        if not lock.acquire(blocking=False):
            raise ProviderUnavailable("catalog_refresh_in_progress")
        try:
            existing = self._cache.get(category)
            if existing is not None and monotonic() - existing.refreshed_at < _REFRESH_SECONDS:
                return existing
            if monotonic() < self._retry_at.get(category, 0):
                raise ProviderUnavailable("catalog_refresh_delayed")
            try:
                snapshot = self._refresh(category)
            except (ValueError, ProviderUnavailable):
                self._retry_at[category] = monotonic() + _RETRY_SECONDS
                raise
            self._cache[category] = snapshot
            return snapshot
        finally:
            lock.release()

    def page(self, category: InstrumentCategory, limit: int, cursor: str | None) -> InstrumentCatalogPage:
        snapshot = self._snapshot(category)
        offset = 0
        if cursor is not None:
            digest, _, symbol = cursor.partition(".")
            if digest != snapshot.digest:
                raise HTTPException(409, "instrument_catalog_changed")
            offset = bisect_left(snapshot.symbols, symbol)
            if offset >= len(snapshot.symbols) or snapshot.symbols[offset] != symbol:
                raise HTTPException(422, "invalid_cursor")
            offset += 1
        entries = snapshot.instruments[offset : offset + limit]
        return InstrumentCatalogPage(
            category=category,
            observed_at_ms=snapshot.observed_at_ms,
            instruments=entries,
            next_cursor=(
                f"{snapshot.digest}.{entries[-1].symbol}" if offset + len(entries) < len(snapshot.symbols) else None
            ),
        )


def instrument_catalog_router(catalog: InstrumentCatalog | None) -> APIRouter:
    router = APIRouter()

    @router.get(
        "/api/v1/instruments",
        responses={code: {"model": ErrorResponse} for code in (409, 422, 503)},
    )
    def instruments(
        category: InstrumentCategory,
        limit: Annotated[int, Query(ge=1, le=_PAGE_LIMIT)] = 50,
        cursor: _Cursor | None = None,
    ) -> InstrumentCatalogPage:
        if catalog is None:
            raise HTTPException(503, "instrument_catalog_unavailable")
        try:
            return catalog.page(category, limit, cursor)
        except (ProviderUnavailable, ValueError):
            raise HTTPException(503, "instrument_catalog_unavailable") from None

    return router
