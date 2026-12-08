"""Read-only REST and resumable SSE on a single authenticated owner origin."""

import asyncio
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from hashlib import sha256
from time import monotonic
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from quant_data.trading_event_read import TradingCursorExpired, TradingJournalEvent, TradingJournalPage

from .trading_observation import TradingBalances
from .trading_read_models import (
    OwnerBook,
    TradingAccount,
    TradingEnvironment,
    TradingEvent,
    TradingEventPage,
    TradingOrders,
    TradingPositions,
    TradingReadError,
    TradingReadScope,
    TradingReadStatus,
)

type TradingEventRead = Callable[[int | None], Awaitable[TradingJournalPage]]
_POLL_SECONDS = 1.0
_KEEP_ALIVE_SECONDS = 5.0
_STREAM_SECONDS = 35.0
_STREAM_LIMIT = 2
_STREAM_EVENT_LIMIT = 256
_NO_STORE = {"Cache-Control": "no-store"}


class _Cursor:
    def __init__(self, environment: TradingEnvironment, session_id: str) -> None:
        self._scope = sha256(f"{environment}\0{session_id}".encode()).hexdigest()[:32]

    def encode(self, sequence: int) -> str:
        if not 0 <= sequence <= 2**53 - 1:
            raise ValueError("trading_sequence_unsupported")
        return f"{self._scope}.{sequence}" if sequence else "0"

    def parse(self, value: str) -> int:
        if value == "0":
            return 0
        match = re.fullmatch(r"([0-9a-f]{32})\.([1-9][0-9]{0,15})", value)
        if match is None or int(match[2]) > 2**53 - 1:
            raise HTTPException(422, "invalid_cursor")
        if match[1] != self._scope:
            raise HTTPException(409, "cursor_out_of_scope")
        return int(match[2])

    def event(self, record: TradingJournalEvent) -> TradingEvent:
        return TradingEvent(
            cursor=self.encode(record.sequence),
            kind=record.kind,
            state=record.state,
            occurred_at_ms=record.occurred_at_ms,
            command_id=record.command_id,
            client_order_id=record.client_order_id,
            venue_order_id=record.venue_order_id,
            cumulative_filled=record.cumulative_filled,
        )


def _frame(name: str, cursor: str, data: BaseModel) -> str:
    return f"id: {cursor}\nevent: {name}\ndata: {data.model_dump_json()}\n\n"


def register_trading_reads(
    app: FastAPI,
    environment: TradingEnvironment,
    session_id: str,
    auth: Callable[..., Awaitable[None]],
    read_book: Callable[[], Awaitable[OwnerBook]],
    read_status: Callable[[], Awaitable[TradingReadStatus]],
    journal: TradingEventRead | None,
) -> None:
    options: dict[int | str, dict[str, object]] = {
        code: {"model": TradingReadError, "description": description}
        for code, description in [(401, "Authenticate"), (403, "Forbidden"), (503, "Observation unavailable")]
    }

    async def private_response(response: Response) -> None:
        response.headers.update(_NO_STORE)

    depends = [Depends(auth), Depends(private_response)]
    cursor = _Cursor(environment, session_id)
    active_streams = 0

    @app.get("/api/v1/bybit/status", dependencies=depends, responses=options)
    async def status() -> TradingReadStatus:
        try:
            result = await read_status()
            if result.environment != environment or result.session_id != session_id:
                raise ValueError("trading_status_scope_mismatch")
            return result
        except Exception:  # noqa: BLE001 - keep owner and persistence diagnostics local
            raise HTTPException(503, "unavailable") from None

    async def book() -> OwnerBook:
        try:
            result = await read_book()
            if result.environment != environment or result.session_id != session_id:
                raise ValueError("trading_book_scope_mismatch")
            return result
        except Exception:  # noqa: BLE001 - maintain a fixed read error contract
            raise HTTPException(503, "unavailable") from None

    @app.get("/api/v1/account", dependencies=depends, responses=options)
    async def account() -> TradingAccount:
        snapshot = await book()
        return TradingAccount(
            scope=TradingReadScope.from_book(snapshot),
            balances=TradingBalances.model_validate(snapshot.model_dump(include=set(TradingBalances.model_fields))),
        )

    @app.get("/api/v1/positions", dependencies=depends, responses=options)
    async def positions() -> TradingPositions:
        snapshot = await book()
        return TradingPositions(scope=TradingReadScope.from_book(snapshot), positions=snapshot.positions)

    @app.get("/api/v1/orders", dependencies=depends, responses=options)
    async def orders() -> TradingOrders:
        snapshot = await book()
        return TradingOrders(scope=TradingReadScope.from_book(snapshot), orders=snapshot.orders)

    async def page(after: int | None) -> TradingJournalPage:
        try:
            if journal is None:
                raise ValueError("trading_journal_unavailable")
            return await journal(after)
        except TradingCursorExpired:
            raise HTTPException(409, "cursor_expired") from None
        except Exception:  # noqa: BLE001 - never leak journal details
            raise HTTPException(503, "unavailable") from None

    async def stream(
        first_status: TradingReadStatus, first_page: TradingJournalPage, first_after: int | None
    ) -> AsyncIterator[str]:
        nonlocal active_streams
        # The first send can race with another response. Hold the slot for the generator lifetime.
        if active_streams >= _STREAM_LIMIT:
            yield "event: unavailable\ndata: {}\n\n"
            return
        active_streams += 1
        last = first_page.next_sequence if first_after is None else first_after
        previous = first_status
        batch = first_page
        deadline = monotonic() + _STREAM_SECONDS
        keep_alive_at = monotonic() + _KEEP_ALIVE_SECONDS
        sent = 0
        try:
            yield _frame("status", cursor.encode(last), previous)
            while monotonic() < deadline and sent < _STREAM_EVENT_LIMIT:
                for record in batch.events:
                    if sent == _STREAM_EVENT_LIMIT or monotonic() >= deadline:
                        return
                    event = cursor.event(record)
                    yield _frame("trade", event.cursor, event)
                    last = record.sequence
                    sent += 1
                if not batch.has_more:
                    await asyncio.sleep(_POLL_SECONDS)
                if monotonic() >= deadline or sent >= _STREAM_EVENT_LIMIT:
                    break
                latest = await status()
                if latest != previous:
                    yield _frame("status", cursor.encode(last), latest)
                    previous = latest
                    keep_alive_at = monotonic() + _KEEP_ALIVE_SECONDS
                elif monotonic() >= keep_alive_at:
                    yield ": keep-alive\n\n"
                    keep_alive_at = monotonic() + _KEEP_ALIVE_SECONDS
                batch = await page(last)
        except Exception:  # noqa: BLE001 - reconnect with the last acknowledged cursor
            yield "event: unavailable\ndata: {}\n\n"
        finally:
            active_streams -= 1

    @app.get(
        "/api/v1/events",
        response_model=TradingEventPage,
        dependencies=depends,
        responses={
            **options,
            200: {
                "content": {"text/event-stream": {"schema": {"type": "string"}}},
                "description": "JSON event page or SSE with status (TradingReadStatus) and trade (TradingEvent) frames.",
            },
            409: {"model": TradingReadError, "description": "Cursor is outside the retained scoped journal"},
            422: {"model": TradingReadError, "description": "Invalid cursor"},
        },
    )
    async def events(
        request: Request,
        after: Annotated[str | None, Query(description="Opaque replay cursor. Use 0 for history.")] = None,
        last_event_id: Annotated[str | None, Header(description="Resumption cursor from a prior SSE frame.")] = None,
    ) -> TradingEventPage | StreamingResponse:
        if (
            len(request.query_params.getlist("after")) > 1
            or set(request.query_params) - {"after"}
            or len(request.headers.getlist("last-event-id")) > 1
        ):
            raise HTTPException(422, "invalid_cursor")
        sequence = None if after is None else cursor.parse(after)
        if last_event_id is not None:
            sequence = cursor.parse(last_event_id)
        sse = any(
            part.partition(";")[0].strip().lower() == "text/event-stream"
            for header in request.headers.getlist("accept")
            for part in header.split(",")
        )
        if sse and active_streams >= _STREAM_LIMIT:
            raise HTTPException(503, "stream_capacity")
        snapshot = await status()
        batch = await page(sequence)
        if sse:
            return StreamingResponse(
                stream(snapshot, batch, sequence),
                media_type="text/event-stream",
                headers={**_NO_STORE, "X-Accel-Buffering": "no"},
            )
        try:
            return TradingEventPage(
                status=snapshot,
                events=[cursor.event(record) for record in batch.events],
                next_cursor=cursor.encode(batch.next_sequence),
                has_more=batch.has_more,
            )
        except ValueError:
            raise HTTPException(503, "unavailable") from None
