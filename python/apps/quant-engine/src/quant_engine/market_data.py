"""Typed, public Bybit Testnet market-data transport.

The adapter owns Bybit's wire format and reconnect policy.  Consumers receive
validated ticker events and a small health snapshot, so exchange protocol
details do not leak into strategy or risk code.
"""

from __future__ import annotations

import asyncio
import json
import random
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, Protocol, cast

from quant_strategies.venue_observation import PerpetualTick
from websockets.exceptions import WebSocketException

from .bybit_liquidations import BybitLiquidations, LiquidationWindow
from .bybit_order_book import ORDER_BOOK_DEPTH, BybitOrderBook, OrderBookSnapshot
from .bybit_public_trades import BybitPublicTrades, PublicTradeWindow
from .bybit_websocket import BybitWebSocketRateLimited, connect_bybit_websocket
from .market_derivatives import DerivativeFields, InterestHistory
from .market_wire import decode_frame, market_number, plausible_event_time, sequence, timestamp_ms


class WebSocketConnection(Protocol):
    async def send(self, data: str, /) -> None: ...

    async def recv(self) -> str | bytes: ...

    async def close(self) -> None: ...


Connector = Callable[[str], Awaitable[WebSocketConnection]]
Sleeper = Callable[[float], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class TickerEvent:
    """A validated linear ticker update from the public V5 stream."""

    symbol: str
    last_price: Decimal | None
    bid_price: Decimal | None
    ask_price: Decimal | None
    event_time_ms: int
    received_at: str
    kind: Literal["snapshot", "delta"] = "snapshot"
    generation: int = 0
    sequence: int | None = None
    derivatives: DerivativeFields = field(default_factory=DerivativeFields)


@dataclass(frozen=True, slots=True)
class MarketDataHealth:
    state: str
    queue_depth: int
    received: int
    parsed: int
    discarded: int
    reconnects: int
    last_event_at: str | None


async def _connect(url: str) -> WebSocketConnection:
    return await connect_bybit_websocket(url, (BybitMarketDataAdapter.TESTNET_URL,), mode="public")


class BybitMarketDataAdapter:
    """Subscribe to public Testnet market data with bounded recovery and shutdown."""

    TESTNET_URL = "wss://stream-testnet.bybit.com/v5/public/linear"

    def __init__(
        self,
        *,
        connector: Connector = _connect,
        queue_size: int = 256,
        max_backoff: float = 30.0,
        jitter: Callable[[], float] = random.random,
        sleeper: Sleeper = asyncio.sleep,
        subscribe_order_book: bool = False,
        subscribe_liquidations: bool = False,
        subscribe_trades: bool = False,
        heartbeat_interval: float = 20.0,
        idle_timeout: float = 45.0,
    ) -> None:
        if queue_size < 1:
            raise ValueError("queue_size must be positive")
        if max_backoff <= 0:
            raise ValueError("max_backoff must be positive")
        if not 0 < heartbeat_interval < idle_timeout:
            raise ValueError("heartbeat must fit inside the stream idle timeout")
        self._connector = connector
        self._subscribe_order_book = subscribe_order_book
        self._subscribe_liquidations = subscribe_liquidations
        self._subscribe_trades = subscribe_trades
        self._heartbeat_interval = heartbeat_interval
        self._idle_timeout = idle_timeout
        self._generation = 0
        self._books: dict[str, BybitOrderBook] = {}
        self._liquidations: BybitLiquidations | None = None
        self._trades: BybitPublicTrades | None = None
        self._interest = InterestHistory()
        self._events: asyncio.Queue[TickerEvent] = asyncio.Queue(maxsize=queue_size)
        self._max_backoff = max_backoff
        self._jitter = jitter
        self._sleep = sleeper
        self._task: asyncio.Task[None] | None = None
        self._close_task: asyncio.Task[None] | None = None
        self._closed = False
        self._state = "idle"
        self._received = 0
        self._parsed = 0
        self._discarded = 0
        self._reconnects = 0
        self._last_event_at: str | None = None

    async def start(self, symbols: Sequence[str]) -> None:
        """Start the background subscription; symbols must be non-empty."""
        if not symbols:
            raise ValueError("at least one symbol is required")
        if self._close_task is not None and not self._close_task.done():
            raise RuntimeError("adapter is closing")
        if self._task is not None and not self._task.done():
            raise RuntimeError("adapter is already running")
        normalized = tuple(sorted({symbol.strip().upper() for symbol in symbols if symbol.strip()}))
        if not normalized:
            raise ValueError("symbols must contain non-empty values")
        self._closed = False
        self._task = asyncio.create_task(self._run(normalized), name="bybit-market-data")

    async def next_event(self) -> TickerEvent:
        """Wait for the next validated ticker event."""
        return await self._events.get()

    async def close(self) -> None:
        """Share an idempotent shutdown and wait for worker-owned cleanup.

        Cancelling a caller leaves cleanup running. Start is rejected until
        cleanup finishes; concurrent callers wait for the same shutdown.
        """
        if self._close_task is None or self._close_task.done():
            self._closed = True
            self._state = "closing"
            self._close_task = asyncio.create_task(self._finish_close(), name="bybit-market-data-close")
        # A cancelled caller must not interrupt worker-owned socket cleanup.
        await asyncio.shield(self._close_task)

    async def _finish_close(self) -> None:
        task = self._task
        if task is not None:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self._task = None
        self._state = "closed"

    def health(self) -> MarketDataHealth:
        return MarketDataHealth(
            state=self._state,
            queue_depth=self._events.qsize(),
            received=self._received,
            parsed=self._parsed,
            discarded=self._discarded,
            reconnects=self._reconnects,
            last_event_at=self._last_event_at,
        )

    def is_current(self, event: TickerEvent) -> bool:
        return self._state == "connected" and event.generation == self._generation

    def order_book(self, symbol: str) -> OrderBookSnapshot | None:
        book = self._books.get(f"orderbook.{ORDER_BOOK_DEPTH}.{symbol}")
        if self._state == "connected" and book is not None:
            return book.snapshot
        return None

    def liquidations(self, symbol: str) -> LiquidationWindow | None:
        feed = self._liquidations
        return feed.window(symbol) if self._state == "connected" and feed is not None else None

    def trades(self, symbol: str) -> PublicTradeWindow | None:
        feed = self._trades
        return feed.window(symbol) if self._state == "connected" and feed is not None else None

    def interest_reference(self, event: TickerEvent) -> PerpetualTick | None:
        return self._interest.reference(event.symbol, event.event_time_ms) if self.is_current(event) else None

    async def _run(self, symbols: tuple[str, ...]) -> None:
        clock = asyncio.get_running_loop().time
        latest: dict[str, TickerEvent] = {}
        backoff = 0.5
        try:
            while not self._closed:
                socket: WebSocketConnection | None = None
                parsed_before = self._parsed
                connected_at = None
                cooldown = 0.0
                try:
                    self._state = "connecting"
                    self._generation += 1
                    self._books = (
                        {f"orderbook.{ORDER_BOOK_DEPTH}.{symbol}": BybitOrderBook(symbol) for symbol in symbols}
                        if self._subscribe_order_book
                        else {}
                    )
                    self._liquidations = BybitLiquidations(symbols) if self._subscribe_liquidations else None
                    self._trades = BybitPublicTrades(symbols) if self._subscribe_trades else None
                    self._interest = InterestHistory()
                    # Obsolete events cannot delay a replacement snapshot.
                    while not self._events.empty():
                        self._events.get_nowait()
                    socket = await self._connector(self.TESTNET_URL)
                    topics = [*(f"tickers.{symbol}" for symbol in symbols), *self._books]
                    for feed in (self._liquidations, self._trades):
                        if feed is not None:
                            topics.extend(feed.topics)
                    async with asyncio.timeout(self._heartbeat_interval):
                        await socket.send(json.dumps({"op": "subscribe", "args": topics}))
                    self._state = "connected"
                    connected_at = clock()
                    await self._pump(socket, symbols, latest)
                except (OSError, RuntimeError, WebSocketException) as error:
                    if self._closed:
                        break
                    if isinstance(error, BybitWebSocketRateLimited):
                        self._state = "rate_limited"
                        cooldown = error.delay_seconds
                    else:
                        self._state = "reconnecting"
                    self._reconnects += 1
                    if (
                        self._parsed > parsed_before
                        and connected_at is not None
                        and clock() - connected_at >= self._heartbeat_interval
                    ):
                        backoff = 0.5
                finally:
                    # Only this worker owns sockets, including during cancellation.
                    if socket is not None:
                        cleanup = asyncio.create_task(self._close_socket(socket), name="bybit-market-data-socket-close")
                        cancelled = False
                        while not cleanup.done():
                            try:
                                await asyncio.shield(cleanup)
                            except asyncio.CancelledError:
                                # Repeated cancellation must not interrupt socket cleanup.
                                cancelled = True
                        await cleanup
                        if cancelled:
                            raise asyncio.CancelledError
                if not self._closed:
                    delay = min(self._max_backoff, backoff * (0.5 + self._jitter()))
                    await self._sleep(max(cooldown, delay))
                    backoff = min(backoff * 2, self._max_backoff)
        except asyncio.CancelledError:
            self._state = "closed" if self._closed else "stopped"
            raise
        except Exception:  # noqa: BLE001 - terminal boundary must redact every transport failure
            # Transport and parser errors are untrusted; expose only safe state.
            self._state = "failed"
            return
        self._state = "closed" if self._closed else "stopped"

    async def _pump(
        self, socket: WebSocketConnection, symbols: tuple[str, ...], latest: dict[str, TickerEvent]
    ) -> None:
        loop = asyncio.get_running_loop()
        started_at = loop.time()
        next_ping = started_at + self._heartbeat_interval
        bootstrap_deadline = started_at + self._idle_timeout
        feeds = tuple(feed for feed in (self._liquidations, self._trades) if feed is not None)
        ticker_topics = {f"tickers.{symbol}": symbol for symbol in symbols}
        deadlines = dict.fromkeys((*ticker_topics, *self._books), bootstrap_deadline)
        while not self._closed:
            now = loop.time()
            idle_deadline = min(deadlines.values())
            if any(not feed.ready for feed in feeds):
                idle_deadline = min(idle_deadline, bootstrap_deadline)
            if now >= idle_deadline:
                raise ConnectionError("public market stream timed out")
            if now >= next_ping:
                async with asyncio.timeout_at(idle_deadline):
                    await socket.send('{"op":"ping"}')
                next_ping = loop.time() + self._heartbeat_interval
            wait = asyncio.timeout_at(min(next_ping, idle_deadline))
            try:
                async with wait:
                    raw = await socket.recv()
            except TimeoutError:
                if not wait.expired():
                    raise
                continue
            frame = decode_frame(raw)
            if frame.get("op") == "subscribe":
                if frame.get("success") is False:
                    raise ConnectionError("public subscription rejected")
                if frame.get("success") is True:
                    for feed in feeds:
                        feed.acknowledge()
            topic = frame.get("topic")
            if any(feed.consume(topic, frame) for feed in feeds):
                continue
            if isinstance(topic, str) and topic in self._books:
                book = self._books[topic]
                base = book.snapshot
                book.apply(frame)
                snapshot = book.snapshot
                if snapshot is not None and snapshot is not base and snapshot.bids and snapshot.asks:
                    self._renew_deadline(deadlines, topic, snapshot.event_time_ms)
                continue
            self._received += 1
            symbol = ticker_topics.get(topic) if isinstance(topic, str) else None
            previous = latest.get(symbol) if symbol is not None else None
            event = self._parse(frame) if symbol is not None else None
            if event is None:
                self._discarded += 1
                if previous is not None and previous.generation == self._generation:
                    raise ConnectionError("invalid subscribed ticker frame")
                continue
            event = self._advance_ticker(previous, event)
            if event is None:
                self._discarded += 1
                continue
            if self._events.full():
                # Give the consumer until the next heartbeat. Reconnect if input remains blocked.
                async with asyncio.timeout_at(min(next_ping, idle_deadline)):
                    await self._events.put(event)
            else:
                self._events.put_nowait(event)
            self._interest.observe(event.symbol, event.derivatives.tick(event.event_time_ms))
            latest[event.symbol] = event
            self._parsed += 1
            self._last_event_at = event.received_at
            self._renew_deadline(deadlines, f"tickers.{event.symbol}", event.event_time_ms)

    def _renew_deadline(self, deadlines: dict[str, float], topic: str, event_time_ms: int) -> None:
        # The venue timestamp limits each observation's lifetime even when old frames keep arriving.
        age = max(0.0, datetime.now(UTC).timestamp() - event_time_ms / 1_000)
        if age < self._idle_timeout:
            deadlines[topic] = asyncio.get_running_loop().time() + (self._idle_timeout - age)

    def _advance_ticker(self, previous: TickerEvent | None, event: TickerEvent) -> TickerEvent | None:
        base = previous if previous is not None and previous.generation == self._generation else None
        if not plausible_event_time(event.event_time_ms, datetime.now(UTC)):
            if base is not None:
                raise ConnectionError("invalid subscribed ticker time")
            return None
        if previous is not None and event.event_time_ms < previous.event_time_ms:
            return None
        if (
            base is not None
            and base.sequence is not None
            and event.sequence is not None
            and event.sequence <= base.sequence
        ):
            return None
        if event.kind == "snapshot":
            last_sequence = base.sequence if base is not None else None
            return replace(
                event, generation=self._generation, sequence=last_sequence if event.sequence is None else event.sequence
            )
        if base is None:
            return None
        return replace(
            event,
            generation=self._generation,
            last_price=base.last_price if event.last_price is None else event.last_price,
            bid_price=base.bid_price if event.bid_price is None else event.bid_price,
            ask_price=base.ask_price if event.ask_price is None else event.ask_price,
            derivatives=base.derivatives.with_delta(event.derivatives),
            sequence=base.sequence if event.sequence is None else event.sequence,
        )

    @staticmethod
    async def _close_socket(socket: WebSocketConnection) -> None:
        async with asyncio.timeout(5):
            await socket.close()

    @staticmethod
    def _parse(frame: Mapping[str, object]) -> TickerEvent | None:
        topic = frame.get("topic")
        kind = frame.get("type")
        if not isinstance(topic, str) or not topic.startswith("tickers.") or (kind != "snapshot" and kind != "delta"):
            return None
        topic_symbol = topic.removeprefix("tickers.")
        if not topic_symbol:
            return None
        payload = frame.get("data")
        if isinstance(payload, list) and payload:
            payload = payload[0]
        if not isinstance(payload, dict):
            return None
        item = cast(Mapping[str, object], payload)
        symbol = item.get("symbol", topic_symbol)
        if symbol != topic_symbol:
            return None
        event_time = timestamp_ms(frame.get("ts"))
        cross_sequence = sequence(frame.get("cs"))
        if event_time is None or ("cs" in frame and cross_sequence is None):
            return None
        keys = ("lastPrice", "bid1Price", "ask1Price")
        prices = tuple(market_number(item.get(key)) for key in keys)
        if any(key in item and price is None for key, price in zip(keys, prices, strict=True)):
            return None
        return TickerEvent(
            symbol=topic_symbol,
            last_price=prices[0],
            bid_price=prices[1],
            ask_price=prices[2],
            event_time_ms=event_time,
            received_at=datetime.now(UTC).isoformat(),
            kind="snapshot" if kind == "snapshot" else "delta",
            sequence=cross_sequence,
            derivatives=DerivativeFields.from_wire(item),
        )
