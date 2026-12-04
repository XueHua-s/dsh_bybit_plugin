"""Serve a scoped venue history without retaining a venue cursor in the browser."""

import asyncio
import secrets
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from time import monotonic, time_ns
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from quant_execution.bybit_http_provider import BybitReconciliationReader
from quant_execution.bybit_preflight import ProfileBinding, ProviderUnavailable
from quant_execution.bybit_venue_history import (
    DAY_MS,
    HISTORY_PAGE_SIZE,
    ClosedStatus,
    HistoryKind,
    HistorySide,
    history_identity,
)

type VenueEnvironment = Literal["testnet", "mainnet", "demo"]
type HistoryRead = Callable[["VenueHistoryQuery"], Awaitable["VenueHistoryView"]]
_Time = Annotated[int, Field(gt=0, le=2**53 - 1)]
_Opaque = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
_Page = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{32}$")]
_Unsigned = Annotated[str, Field(pattern=r"^[0-9]{1,32}(\.[0-9]{1,24})?$")]
_Signed = Annotated[str, Field(pattern=r"^-?[0-9]{1,32}(\.[0-9]{1,24})?$")]
_MAX_PAGES = 200
_MAX_HANDLES = 32
_HANDLE_LIFETIME_SECONDS = 900


class VenueHistoryQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: HistoryKind
    start_ms: _Time
    end_ms: _Time
    page: _Page | None = None


class _Row(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    order_id: _Opaque
    symbol: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,24}USDT$")]
    side: HistorySide
    time_ms: _Time
    quantity: _Unsigned


class HistoricOrder(_Row):
    price: _Unsigned | None
    filled_quantity: _Unsigned
    status: ClosedStatus


class HistoricFill(_Row):
    price: _Unsigned
    trade_id: _Opaque
    fee: _Signed | None
    fee_currency: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,24}$")] | None


class VenueHistoryView(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: VenueEnvironment
    session_id: _Opaque
    source: Literal["bybit_history"]
    kind: HistoryKind
    start_ms: _Time
    end_ms: _Time
    rows: Annotated[list[HistoricOrder | HistoricFill], Field(max_length=HISTORY_PAGE_SIZE)]
    next_page: _Page | None
    window_limit_reached: bool


class VenueHistoryError(BaseModel):
    detail: Literal["authentication_required", "observation_forbidden", "invalid_request", "unavailable"]


class InvalidHistoryQuery(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class _Continuation:
    window: tuple[HistoryKind, int, int]
    cursor: str
    cursors: frozenset[str]
    seen: frozenset[tuple[str, str]]
    expires: float


class OwnerVenueHistory:
    """Limit competing signed history reads and bind pagination to this owner and window."""

    def __init__(
        self, reader: BybitReconciliationReader, binding: ProfileBinding, session_id: str, environment: VenueEnvironment
    ) -> None:
        if binding.environment != environment:
            raise ValueError("history_scope_invalid")
        self._reader = reader
        self._binding = binding
        self._session_id = session_id
        self._environment: VenueEnvironment = environment
        self._pages: OrderedDict[str, _Continuation] = OrderedDict()
        self._active: asyncio.Task[VenueHistoryView] | None = None

    async def read(self, query: VenueHistoryQuery) -> VenueHistoryView:
        now_ms = time_ns() // 1_000_000
        if not 0 < query.end_ms - query.start_ms <= 7 * DAY_MS or query.end_ms > now_ms + 1000:
            raise InvalidHistoryQuery
        window = (query.kind, query.start_ms, query.end_ms)
        previous = self._pages.get(query.page) if query.page is not None else None
        if query.page is not None and (previous is None or previous.window != window or previous.expires < monotonic()):
            raise InvalidHistoryQuery
        if self._active is not None and not self._active.done():
            raise ProviderUnavailable("venue_history_busy")
        self._active = asyncio.create_task(self._read(window, previous))
        # Cancelled HTTP requests may leave a bounded signed read in progress.
        # Retain its slot until it finishes and collect exceptions even after disconnect.
        self._active.add_done_callback(self._consume)
        return await asyncio.shield(self._active)

    @staticmethod
    def _consume(task: asyncio.Task[VenueHistoryView]) -> None:
        if not task.cancelled():
            task.exception()

    async def _read(self, window: tuple[HistoryKind, int, int], previous: _Continuation | None) -> VenueHistoryView:
        kind, start_ms, end_ms = window
        page = await asyncio.to_thread(
            self._reader.venue_history,
            self._binding,
            kind,
            start_ms,
            end_ms,
            None if previous is None else previous.cursor,
        )
        seen = frozenset() if previous is None else previous.seen
        cursors = frozenset() if previous is None else previous.cursors
        rows = [row for row in page.rows if history_identity(row) not in seen]
        next_page = None
        limit_reached = page.next_cursor is not None and len(cursors) + 1 >= _MAX_PAGES
        if page.next_cursor is not None:
            if page.next_cursor in cursors:
                raise ProviderUnavailable("venue_history_cursor_repeated")
            if not limit_reached:
                next_page = secrets.token_urlsafe(24)
                self._pages[next_page] = _Continuation(
                    window,
                    page.next_cursor,
                    cursors | {page.next_cursor},
                    seen | {history_identity(row) for row in rows},
                    monotonic() + _HANDLE_LIFETIME_SECONDS,
                )
                if len(self._pages) > _MAX_HANDLES:
                    self._pages.popitem(last=False)
        return VenueHistoryView.model_validate(
            {
                "environment": self._environment,
                "session_id": self._session_id,
                "source": "bybit_history",
                "kind": kind,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "rows": [asdict(row) for row in rows],
                "next_page": next_page,
                "window_limit_reached": limit_reached,
            }
        )


def register_venue_history(
    app: FastAPI, environment: VenueEnvironment, observe: Callable[..., Awaitable[None]], read: HistoryRead | None
) -> None:
    @app.get(
        f"/api/v1/{environment}/venue-history",
        dependencies=[Depends(observe)],
        responses={code: {"model": VenueHistoryError} for code in (401, 403, 422, 503)},
    )
    async def venue_history(request: Request, query: Annotated[VenueHistoryQuery, Query()]) -> VenueHistoryView:
        try:
            if len(request.query_params) != len(request.query_params.multi_items()):
                raise InvalidHistoryQuery
            if read is None:
                raise ProviderUnavailable("venue_history_unavailable")
            return await read(query)
        except InvalidHistoryQuery:
            raise HTTPException(422, "invalid_request") from None
        except Exception:  # noqa: BLE001 - keep raw exchange diagnostics inside the owner
            raise HTTPException(503, "unavailable") from None
