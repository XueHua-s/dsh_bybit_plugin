"""Inputs for public linear-market research derived from one observation."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class PerpetualTick:
    event_time_ms: int
    mark_price: Decimal | None
    index_price: Decimal | None
    funding_rate: Decimal | None
    open_interest: Decimal | None


@dataclass(frozen=True, slots=True)
class BookObservation:
    event_time_ms: int
    best_bid: Decimal
    best_ask: Decimal
    bid_sizes: tuple[Decimal, ...]
    ask_sizes: tuple[Decimal, ...]


@dataclass(frozen=True, slots=True)
class LiquidationObservation:
    long_size: Decimal
    short_size: Decimal
    event_count: int


@dataclass(frozen=True, slots=True)
class MatchedTrade:
    event_time_ms: int
    price: Decimal
    size: Decimal


@dataclass(frozen=True, slots=True)
class LinearMarketObservation:
    """Optional inputs independently attest to coverage of each public stream."""

    captured_at_ms: int
    ticker: PerpetualTick | None
    interest_reference: PerpetualTick | None
    book: BookObservation | None
    liquidations: LiquidationObservation | None
    trades: tuple[MatchedTrade, ...] | None
