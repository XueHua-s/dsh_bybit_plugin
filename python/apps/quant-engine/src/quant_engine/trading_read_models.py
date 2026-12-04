"""Versioned read models built from the existing owner book and journal."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_data.trading_event_read import TRADING_EVENT_PAGE_SIZE

from .paper_api_models import DecimalText, Opaque
from .trading_observation import (
    DemoTradingBook,
    MainnetTradingBook,
    TradingBalances,
    TradingBook,
    TradingOrder,
    TradingPosition,
)

type TradingEnvironment = Literal["internal_paper", "demo", "testnet", "mainnet"]
type OwnerBook = TradingBook | DemoTradingBook | MainnetTradingBook
type BookSource = Literal[
    "paper_native", "paper_durable", "demo_reconciliation", "testnet_reconciliation", "mainnet_reconciliation"
]
Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
Cursor = Annotated[str, Field(pattern=r"^(?:0|[0-9a-f]{32}\.[1-9][0-9]{0,15})$", max_length=49)]


class _ReadModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class TradingReadStatus(_ReadModel):
    environment: TradingEnvironment
    session_id: Opaque
    generation: Counter
    ready: bool
    protected: bool
    private_stream_healthy: bool | None
    reconciliation_revision: Counter | None
    reconciliation_complete: bool | None


class TradingReadScope(_ReadModel):
    environment: TradingEnvironment
    session_id: Opaque
    generation: Counter
    source: BookSource
    capture_time_ms: Counter
    valuation_time_ms: Counter | None
    reconciliation_revision: Counter | None
    reconciliation_complete: bool | None
    protected: bool

    @classmethod
    def from_book(cls, book: OwnerBook) -> "TradingReadScope":
        return cls(
            environment=book.environment,
            session_id=book.session_id,
            generation=book.generation,
            source=book.source,
            capture_time_ms=book.capture_time_ms,
            valuation_time_ms=book.valuation_time_ms,
            reconciliation_revision=book.reconciliation_revision,
            reconciliation_complete=(
                book.reconciliation_complete
                if isinstance(book, MainnetTradingBook)
                else True
                if book.environment in ("demo", "testnet")
                else None
            ),
            protected=book.protected,
        )


class TradingAccount(_ReadModel):
    scope: TradingReadScope
    balances: TradingBalances


class TradingPositions(_ReadModel):
    scope: TradingReadScope
    positions: Annotated[list[TradingPosition], Field(max_length=128)]


class TradingOrders(_ReadModel):
    scope: TradingReadScope
    orders: Annotated[list[TradingOrder], Field(max_length=128)]


class TradingEvent(_ReadModel):
    cursor: Cursor
    kind: Literal["command", "order", "execution"]
    state: Opaque
    occurred_at_ms: Counter
    command_id: Opaque | None
    client_order_id: Opaque | None
    venue_order_id: Opaque | None
    cumulative_filled: DecimalText | None


class TradingEventPage(_ReadModel):
    status: TradingReadStatus
    events: Annotated[list[TradingEvent], Field(max_length=TRADING_EVENT_PAGE_SIZE)]
    next_cursor: Cursor
    has_more: bool


class TradingReadError(_ReadModel):
    detail: str
