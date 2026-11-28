"""HTTP projections of connection-local public derivative event streams."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field

from .bybit_liquidations import LIQUIDATION_WINDOW_LIMIT
from .bybit_order_book import ORDER_BOOK_DEPTH
from .bybit_public_trades import TRADE_ID_PATTERN, TRADE_WINDOW_LIMIT, TRADE_WINDOW_SECONDS
from .market_venue_api import VenueEvidenceResponse, capture_venue_evidence
from .market_wire import MAX_EVENT_TIME_MS, MAX_SEQUENCE
from .monitoring import ContractModel, HealthMonitor
from .service import EngineService


class ErrorResponse(ContractModel):
    detail: str


PositiveDecimalText = Annotated[
    str, Field(pattern=r"^(?:[1-9][0-9]*(?:\.[0-9]+)?|0\.[0-9]*[1-9][0-9]*)$", max_length=170)
]


class OrderBookLevel(ContractModel):
    price: PositiveDecimalText
    size: PositiveDecimalText


class OrderBookResponse(ContractModel):
    environment: Literal["testnet"]
    symbol: str
    bids: tuple[OrderBookLevel, ...] = Field(min_length=1, max_length=ORDER_BOOK_DEPTH)
    asks: tuple[OrderBookLevel, ...] = Field(min_length=1, max_length=ORDER_BOOK_DEPTH)
    update_id: int = Field(gt=0, le=MAX_SEQUENCE)
    sequence: int = Field(gt=0, le=MAX_SEQUENCE)
    event_time_ms: int = Field(gt=0, le=MAX_EVENT_TIME_MS)
    received_at: str
    exchange_lag_seconds: float
    age_seconds: float = Field(ge=0)


EpochMilliseconds = Annotated[int, Field(gt=0, le=MAX_EVENT_TIME_MS)]


class LiquidationEventResponse(ContractModel):
    event_time_ms: EpochMilliseconds
    received_at_ms: EpochMilliseconds
    position_side: Literal["Buy", "Sell"]
    bankruptcy_price: PositiveDecimalText
    executed_size: PositiveDecimalText


class LiquidationsResponse(ContractModel):
    environment: Literal["testnet"]
    symbol: str
    observing_since_ms: EpochMilliseconds
    truncated: bool
    events: tuple[LiquidationEventResponse, ...] = Field(max_length=LIQUIDATION_WINDOW_LIMIT)


class PublicTradeResponse(ContractModel):
    trade_id: str = Field(pattern=TRADE_ID_PATTERN, max_length=64)
    event_time_ms: EpochMilliseconds
    received_at_ms: EpochMilliseconds
    sequence: int = Field(gt=0, le=MAX_SEQUENCE)
    taker_side: Literal["Buy", "Sell"]
    price: PositiveDecimalText
    size: PositiveDecimalText
    block_trade: bool
    rpi_trade: bool | None


class RecentTradesResponse(ContractModel):
    environment: Literal["testnet"]
    symbol: str
    observing_since_ms: EpochMilliseconds
    window_seconds: Literal[60]
    truncated: bool
    trades: tuple[PublicTradeResponse, ...] = Field(max_length=TRADE_WINDOW_LIMIT)


def market_stream_router(engine: EngineService, monitor: HealthMonitor) -> APIRouter:
    router = APIRouter()

    def connected() -> bool:
        snapshot = engine.supervisor.snapshot()
        return (
            snapshot.state == "running"
            and snapshot.market_data is not None
            and snapshot.market_data.state == "connected"
        )

    @router.get(
        "/api/v1/market/{symbol}/orderbook",
        response_model=OrderBookResponse,
        responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    )
    async def order_book(symbol: str) -> OrderBookResponse:
        normalized = symbol.upper()
        if normalized not in engine.symbols:
            raise HTTPException(404, "symbol is not configured")
        book = engine.order_book(normalized)
        if book is None or not book.bids or not book.asks or not connected() or not monitor.is_fresh(book):
            raise HTTPException(503, "order book is unavailable")
        return OrderBookResponse(
            environment="testnet",
            symbol=book.symbol,
            bids=tuple(OrderBookLevel(price=format(price, "f"), size=format(size, "f")) for price, size in book.bids),
            asks=tuple(OrderBookLevel(price=format(price, "f"), size=format(size, "f")) for price, size in book.asks),
            update_id=book.update_id,
            sequence=book.sequence,
            event_time_ms=book.event_time_ms,
            received_at=book.received_at,
            age_seconds=monitor.age(book.received_at),
            exchange_lag_seconds=monitor.exchange_lag(book.event_time_ms),
        )

    @router.get(
        "/api/v1/market/{symbol}/liquidations",
        response_model=LiquidationsResponse,
        responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    )
    async def liquidations(symbol: str) -> LiquidationsResponse:
        normalized = symbol.upper()
        if normalized not in engine.symbols:
            raise HTTPException(404, "symbol is not configured")
        window = engine.liquidations(normalized)
        if window is None or not connected():
            raise HTTPException(503, "liquidation feed is unavailable")
        return LiquidationsResponse(
            environment="testnet",
            symbol=normalized,
            observing_since_ms=window.observing_since_ms,
            truncated=window.truncated,
            events=tuple(
                LiquidationEventResponse(
                    event_time_ms=event.event_time_ms,
                    received_at_ms=event.received_at_ms,
                    position_side=event.position_side,
                    bankruptcy_price=format(event.bankruptcy_price, "f"),
                    executed_size=format(event.executed_size, "f"),
                )
                for event in window.events
            ),
        )

    @router.get(
        "/api/v1/market/{symbol}/trades",
        response_model=RecentTradesResponse,
        responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    )
    async def trades(symbol: str) -> RecentTradesResponse:
        normalized = symbol.upper()
        if normalized not in engine.symbols:
            raise HTTPException(404, "symbol is not configured")
        window = engine.trades(normalized)
        if window is None or not connected():
            raise HTTPException(503, "public trades are unavailable")
        return RecentTradesResponse(
            environment="testnet",
            symbol=normalized,
            observing_since_ms=window.observing_since_ms,
            window_seconds=TRADE_WINDOW_SECONDS,
            truncated=window.truncated,
            trades=tuple(
                PublicTradeResponse(
                    trade_id=trade.trade_id,
                    event_time_ms=trade.event_time_ms,
                    received_at_ms=trade.received_at_ms,
                    sequence=trade.sequence,
                    taker_side=trade.taker_side,
                    price=format(trade.price, "f"),
                    size=format(trade.size, "f"),
                    block_trade=trade.block_trade,
                    rpi_trade=trade.rpi_trade,
                )
                for trade in window.trades
            ),
        )

    @router.get(
        "/api/v1/market/{symbol}/venue-evidence",
        responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    )
    async def venue_evidence(symbol: str) -> VenueEvidenceResponse:
        """Read public derivative strategy inputs and research signals from the current connection."""
        normalized = symbol.upper()
        if normalized not in engine.symbols:
            raise HTTPException(404, "symbol is not configured")
        if not connected():
            raise HTTPException(503, "venue evidence is unavailable")
        return capture_venue_evidence(engine, monitor, normalized)

    return router
