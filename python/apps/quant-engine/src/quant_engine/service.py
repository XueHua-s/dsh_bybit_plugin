"""Compose ingestion and bounded latest state behind a supervised worker."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import replace

from quant_data.market_store import MarketSnapshotRecord, MarketSnapshotRepository
from quant_strategies.venue_observation import PerpetualTick

from .bybit_liquidations import LiquidationWindow
from .bybit_order_book import OrderBookSnapshot
from .bybit_public_trades import PublicTradeWindow
from .market_data import BybitMarketDataAdapter, Connector, MarketDataHealth, TickerEvent
from .runtime import EngineRuntime
from .supervisor import EngineSupervisor


class MarketWorker:
    """Drain one adapter into one latest event per subscribed symbol.

    Consumer termination invalidates the whole worker so supervision restarts
    both ingestion and consumption rather than silently filling the queue.
    """

    def __init__(self, adapter: BybitMarketDataAdapter, market_store: MarketSnapshotRepository | None = None) -> None:
        self._adapter = adapter
        self._market_store = market_store
        self._consumer: asyncio.Task[None] | None = None
        self._symbols: frozenset[str] = frozenset()
        self._latest: dict[str, TickerEvent] = {}
        self._closing = False

    async def start(self, symbols: Sequence[str]) -> None:
        self._symbols = frozenset(symbols)
        self._closing = False
        await self._adapter.start(symbols)
        self._consumer = asyncio.create_task(self._consume(), name="quant-engine-market-consumer")

    async def close(self) -> None:
        self._closing = True
        consumer = self._consumer
        try:
            if consumer is not None:
                consumer.cancel()
                await asyncio.gather(consumer, return_exceptions=True)
        finally:
            await self._adapter.close()
            self._latest.clear()

    def health(self) -> MarketDataHealth:
        health = self._adapter.health()
        consumer = self._consumer
        if not self._closing and (
            (consumer is not None and consumer.done()) or health.state in {"closed", "stopped", "failed"}
        ):
            return replace(health, state="failed")
        return health

    def latest(self, symbol: str) -> TickerEvent | None:
        event = self._latest.get(symbol)
        return event if event is not None and self._adapter.is_current(event) else None

    def order_book(self, symbol: str) -> OrderBookSnapshot | None:
        return self._adapter.order_book(symbol)

    def liquidations(self, symbol: str) -> LiquidationWindow | None:
        return self._adapter.liquidations(symbol)

    def trades(self, symbol: str) -> PublicTradeWindow | None:
        return self._adapter.trades(symbol)

    def interest_reference(self, event: TickerEvent) -> PerpetualTick | None:
        return self._adapter.interest_reference(event)

    async def _consume(self) -> None:
        while True:
            event = await self._adapter.next_event()
            if event.symbol not in self._symbols or not self._adapter.is_current(event):
                continue
            if self._market_store is not None:
                await self._persist(event)
            self._latest[event.symbol] = event

    async def _persist(self, event: TickerEvent) -> None:
        assert self._market_store is not None
        record = MarketSnapshotRecord(
            environment="testnet",
            symbol=event.symbol,
            last_price=event.last_price,
            bid_price=event.bid_price,
            ask_price=event.ask_price,
            event_time_ms=event.event_time_ms,
            received_at=event.received_at,
            source="bybit-v5-public-linear-tickers",
        )
        write = asyncio.create_task(asyncio.to_thread(self._market_store.upsert, record))
        cancelled = False
        while not write.done():
            try:
                await asyncio.shield(write)
            except asyncio.CancelledError:
                cancelled = True
        write.result()
        if cancelled:
            raise asyncio.CancelledError


class EngineService:
    """Own supervised ingestion generations; HTTP only observes current facts."""

    def __init__(
        self,
        symbols: Sequence[str],
        *,
        connector: Connector | None = None,
        market_store: MarketSnapshotRepository | None = None,
        max_restarts: int = 3,
        poll_interval: float = 0.1,
    ) -> None:
        self.symbols = tuple(sorted({symbol.strip().upper() for symbol in symbols}))
        self.worker: MarketWorker | None = None
        self._connector = connector
        self.market_store = market_store
        self.supervisor = EngineSupervisor(
            symbols=self.symbols,
            factory=self._new_worker,
            max_restarts=max_restarts,
            poll_interval=poll_interval,
        )

    def _new_worker(self) -> tuple[MarketWorker, EngineRuntime]:
        adapter = (
            BybitMarketDataAdapter(subscribe_order_book=True, subscribe_liquidations=True, subscribe_trades=True)
            if self._connector is None
            else BybitMarketDataAdapter(
                connector=self._connector, subscribe_order_book=True, subscribe_liquidations=True, subscribe_trades=True
            )
        )
        self.worker = MarketWorker(adapter, self.market_store)
        return self.worker, EngineRuntime()

    async def start(self) -> None:
        await self.supervisor.start()

    async def close(self) -> None:
        try:
            await self.supervisor.close()
        finally:
            if self.market_store is not None:
                self.market_store.close()

    def latest(self, symbol: str) -> TickerEvent | None:
        return self.worker.latest(symbol) if self.worker is not None else None

    def order_book(self, symbol: str) -> OrderBookSnapshot | None:
        return self.worker.order_book(symbol) if self.worker is not None else None

    def liquidations(self, symbol: str) -> LiquidationWindow | None:
        return self.worker.liquidations(symbol) if self.worker is not None else None

    def trades(self, symbol: str) -> PublicTradeWindow | None:
        return self.worker.trades(symbol) if self.worker is not None else None

    def interest_reference(self, event: TickerEvent) -> PerpetualTick | None:
        return self.worker.interest_reference(event) if self.worker is not None else None

    async def persisted_latest(self, symbol: str) -> MarketSnapshotRecord | None:
        if self.market_store is None:
            raise RuntimeError("market provenance store is not configured")
        return await asyncio.to_thread(self.market_store.latest, "testnet", symbol)
