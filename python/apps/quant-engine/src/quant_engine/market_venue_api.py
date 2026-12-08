"""Project one current-connection Linear Testnet sample into research signals."""

from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from functools import cache
from typing import Literal

from pydantic import Field
from quant_strategies.venue_observation import (
    BookObservation,
    LinearMarketObservation,
    LiquidationObservation,
    MatchedTrade,
)

from .bybit_liquidations import LiquidationWindow
from .bybit_public_trades import TRADE_WINDOW_SECONDS, PublicTradeWindow
from .monitoring import ContractModel, HealthMonitor
from .research_evaluation import Digest, implementation_digest
from .research_history import artifact_digest
from .service import EngineService
from .strategy_evidence import evaluate_venue_families

_Status = Literal["ready", "unavailable", "incomplete", "stale", "warming_up", "truncated", "quiet"]
_WINDOW_MS = TRADE_WINDOW_SECONDS * 1000
_ZERO = Decimal(0)


class VenueCoverage(ContractModel):
    ticker: _Status
    open_interest: _Status
    order_book: _Status
    liquidations: _Status
    trades: _Status


class VenueFeature(ContractModel):
    name: str
    value: float = Field(allow_inf_nan=False)


class VenueSignal(ContractModel):
    strategy_id: str
    version: str
    ready: bool
    research_target_exposure: float | None = Field(ge=-1, le=1)
    reason: str
    features: tuple[VenueFeature, ...] = Field(max_length=21)
    research_only: Literal[True] = True
    deployment_eligible: Literal[False] = False


class VenueEvidenceResponse(ContractModel):
    environment: Literal["testnet"] = "testnet"
    category: Literal["linear"] = "linear"
    symbol: str
    window_seconds: Literal[60] = 60
    research_only: Literal[True] = True
    deployment_eligible: Literal[False] = False
    observation_started_ms: int | None = Field(default=None, gt=0)
    implementation_sha256: Digest
    inputs_sha256: Digest
    coverage: VenueCoverage
    inputs: LinearMarketObservation
    strategies: tuple[VenueSignal, ...] = Field(min_length=5, max_length=5)


def _window_status(window: LiquidationWindow | PublicTradeWindow | None, now: int) -> _Status:
    if window is None:
        return "unavailable"
    if now - window.observing_since_ms < _WINDOW_MS:
        return "warming_up"
    return "truncated" if window.truncated else "ready"


def _liquidations(window: LiquidationWindow | None, now: int) -> tuple[_Status, LiquidationObservation | None]:
    status = _window_status(window, now)
    if status != "ready" or window is None:
        return status, None
    long_size, short_size = _ZERO, _ZERO
    count = 0
    for event in window.events:
        if not now - _WINDOW_MS <= event.event_time_ms <= now:
            continue
        count += 1
        if event.position_side == "Buy":
            long_size += event.executed_size
        else:
            short_size += event.executed_size
    return ("ready" if count else "quiet"), LiquidationObservation(long_size, short_size, count)


def _trades(window: PublicTradeWindow | None, now: int) -> tuple[_Status, tuple[MatchedTrade, ...] | None]:
    status = _window_status(window, now)
    if status != "ready" or window is None:
        return status, None
    rows = tuple(
        MatchedTrade(trade.event_time_ms, trade.price, trade.size)
        for trade in window.trades
        if now - _WINDOW_MS <= trade.event_time_ms <= now
    )
    return ("ready" if rows else "quiet"), rows


@cache
def _installed_rule_digest() -> str:
    return implementation_digest()


def capture_venue_evidence(engine: EngineService, monitor: HealthMonitor, symbol: str) -> VenueEvidenceResponse:
    now = int(datetime.now(UTC).timestamp() * 1000)
    event = engine.latest(symbol)
    ticker_status: _Status = "unavailable"
    interest_status: _Status = "unavailable"
    tick = reference = None
    if event is not None:
        if event.event_time_ms <= now and monitor.is_fresh(event):
            tick = event.derivatives.tick(event.event_time_ms)
            ticker_status = (
                "ready"
                if tick.mark_price is not None and tick.index_price is not None and tick.funding_rate is not None
                else "incomplete"
            )
            if tick.mark_price is not None and tick.open_interest is not None:
                reference = engine.interest_reference(event)
                interest_status = (
                    "warming_up" if reference is None else "ready" if reference.open_interest else "incomplete"
                )
        else:
            ticker_status = interest_status = "stale"

    quote = engine.order_book(symbol)
    book_status: _Status = "unavailable"
    book = None
    if quote is not None:
        if quote.event_time_ms > now or not monitor.is_fresh(quote):
            book_status = "stale"
        elif quote.bids and quote.asks:
            book = BookObservation(
                quote.event_time_ms,
                quote.bids[0][0],
                quote.asks[0][0],
                tuple(size for _, size in quote.bids[:20]),
                tuple(size for _, size in quote.asks[:20]),
            )
            book_status = "ready" if min(len(book.bid_sizes), len(book.ask_sizes)) >= 5 else "incomplete"
        else:
            book_status = "incomplete"

    liquidation_status, liquidations = _liquidations(engine.liquidations(symbol), now)
    trade_window = engine.trades(symbol)
    trade_status, trades = _trades(trade_window, now)
    inputs = LinearMarketObservation(now, tick, reference, book, liquidations, trades)
    return VenueEvidenceResponse(
        symbol=symbol,
        observation_started_ms=None if trade_window is None else trade_window.observing_since_ms,
        implementation_sha256=_installed_rule_digest(),
        inputs_sha256=artifact_digest(asdict(inputs)),
        coverage=VenueCoverage(
            ticker=ticker_status,
            open_interest=interest_status,
            order_book=book_status,
            liquidations=liquidation_status,
            trades=trade_status,
        ),
        inputs=inputs,
        strategies=tuple(
            VenueSignal(
                strategy_id=item.strategy_id,
                version=item.version,
                ready=item.ready,
                research_target_exposure=item.research_target_exposure,
                reason=item.reason,
                features=tuple(VenueFeature(name=name, value=value) for name, value in item.features),
            )
            for item in evaluate_venue_families(inputs)
        ),
    )
