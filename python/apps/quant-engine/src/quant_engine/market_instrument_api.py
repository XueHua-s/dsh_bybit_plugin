"""Bounded refresh and observation of durable Testnet instrument metadata."""

from collections.abc import Callable
from threading import Lock
from time import time_ns
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field
from quant_data.market_instrument_store import InstrumentObservation, MarketInstrumentStore
from quant_execution.bybit_preflight import ProviderUnavailable

from .bybit_public_instrument import BybitPublicInstrumentReader, InstrumentCategory, PublicInstrument
from .market_stream_api import EpochMilliseconds, ErrorResponse
from .monitoring import ContractModel

_FRESH_MS = 300_000
_RETRY_MS = 30_000


class InstrumentMetadataResponse(ContractModel):
    environment: Literal["testnet"] = "testnet"
    source: Literal["bybit_v5_public_instruments"] = "bybit_v5_public_instruments"
    execution_ready: Literal[False] = False
    freshness: Literal["fresh", "stale"]
    first_observed_ms: EpochMilliseconds
    observed_at_ms: EpochMilliseconds
    metadata_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    instrument: PublicInstrument


def _clock() -> int:
    return time_ns() // 1_000_000


class InstrumentMetadata:
    """Refresh a due observation under one shared, bounded upstream request."""

    def __init__(
        self,
        store: MarketInstrumentStore,
        reader: BybitPublicInstrumentReader,
        clock: Callable[[], int] = _clock,
    ) -> None:
        self._store = store
        self._reader = reader
        self._clock = clock
        self._refresh = Lock()
        self._next_attempt: dict[tuple[InstrumentCategory, str], int] = {}

    def read(self, category: InstrumentCategory, symbol: str) -> InstrumentMetadataResponse | None:
        current = self._store.latest(category, symbol)
        if self._due(current) and self._refresh.acquire(blocking=False):
            try:
                current = self._read_due(category, symbol)
            finally:
                self._refresh.release()
        if current is None:
            return None
        instrument = PublicInstrument.model_validate_json(current.document_json)
        if (instrument.category, instrument.symbol) != (category, symbol):
            raise ValueError("stored_instrument_scope_invalid")
        return InstrumentMetadataResponse(
            freshness="stale" if self._due(current) else "fresh",
            first_observed_ms=current.first_observed_ms,
            observed_at_ms=current.observed_at_ms,
            metadata_sha256=current.metadata_sha256,
            instrument=instrument,
        )

    def _due(self, current: InstrumentObservation | None) -> bool:
        return current is None or not 0 <= self._clock() - current.observed_at_ms < _FRESH_MS

    def _read_due(self, category: InstrumentCategory, symbol: str) -> InstrumentObservation | None:
        current = self._store.latest(category, symbol)
        stamp = self._clock()
        key = (category, symbol)
        if not self._due(current) or stamp < self._next_attempt.get(key, 0):
            return current
        self._next_attempt[key] = stamp + _RETRY_MS
        try:
            instrument = self._reader.read(category, symbol)
        except (ProviderUnavailable, ValueError, ArithmeticError):
            return current
        return self._store.observe(category, symbol, stamp, instrument.model_dump_json())


def instrument_metadata_router(symbols: tuple[str, ...], service: InstrumentMetadata | None) -> APIRouter:
    router = APIRouter()

    @router.get(
        "/api/v1/market/{symbol}/instrument", responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}}
    )
    def instrument_metadata(symbol: str, category: InstrumentCategory) -> InstrumentMetadataResponse:
        symbol = symbol.upper()
        if symbol not in symbols:
            raise HTTPException(404, "symbol_not_configured")
        if service is None:
            raise HTTPException(503, "instrument_metadata_store_unavailable")
        try:
            result = service.read(category, symbol)
        except (ValueError, RuntimeError, ArithmeticError) as error:
            raise HTTPException(503, "instrument_metadata_unavailable") from error
        if result is None:
            raise HTTPException(503, "instrument_metadata_unavailable")
        return result

    return router
