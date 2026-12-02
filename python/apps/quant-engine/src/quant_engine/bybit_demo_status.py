"""Serve one Demo account's verified observation through a local capability."""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from quant_data.commands import CommandRecord, CommandState, decimal_text

from .bybit_status_api import Counter, Opaque
from .local_http_auth import authorize_local_capability
from .paper_config import Capability
from .trading_observation import DemoTradingBook
from .trading_read_api import TradingEventRead, register_trading_reads
from .trading_read_models import TradingReadStatus


class DemoOwnerStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["demo"] = "demo"
    session_id: Opaque
    generation: Counter
    reconciliation_revision: Counter
    protected: Literal[True] = True
    ready: bool
    private_stream_healthy: bool
    queued_events: Counter
    reconnects: Counter
    reconciliation_complete: bool | None
    reconciliation_failed: bool
    reconciliation_latency_ms: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None


class DemoObservationError(BaseModel):
    detail: Literal["authentication_required", "observation_forbidden", "unavailable", "unknown_order"]


class DemoCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["demo"] = "demo"
    session_id: Opaque
    request_id: Opaque
    command_id: Opaque
    client_order_id: Opaque
    state: CommandState
    cumulative_filled: Annotated[str, Field(pattern=r"^[0-9]{1,31}(\.[0-9]{1,18})?$")]


def create_demo_status_app(
    capability: Capability,
    authority: str,
    read_status: Callable[[], DemoOwnerStatus],
    read_book: Callable[[], DemoTradingBook],
    read_command: Callable[[str], CommandRecord | None],
    read_cancellation: Callable[[str], CommandRecord | None],
    *,
    read_events: TradingEventRead | None = None,
) -> FastAPI:
    app = FastAPI(
        title="Bybit Quant Demo Observation", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None
    )
    bearer = HTTPBearer(auto_error=False)

    async def observe(
        request: Request, principal: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
    ) -> None:
        authorize_local_capability(request, principal, capability, authority, "observe")

    errors: dict[int | str, dict[str, object]] = {code: {"model": DemoObservationError} for code in (401, 403, 503)}

    @app.get("/api/v1/demo/status", dependencies=[Depends(observe)], responses=errors)
    async def status() -> DemoOwnerStatus:
        try:
            return read_status()
        except Exception:  # noqa: BLE001 - preserve the fixed operator error contract
            raise HTTPException(503, "unavailable") from None

    @app.get("/api/v1/demo/book", dependencies=[Depends(observe)], responses=errors)
    async def book() -> DemoTradingBook:
        try:
            return read_book()
        except Exception:  # noqa: BLE001 - no account, transport or database details leave this boundary
            raise HTTPException(503, "unavailable") from None

    async def trading_status() -> TradingReadStatus:
        current = await status()
        return TradingReadStatus(
            environment=current.environment,
            session_id=current.session_id,
            generation=current.generation,
            ready=current.ready,
            protected=current.protected,
            private_stream_healthy=current.private_stream_healthy,
            reconciliation_revision=current.reconciliation_revision,
            reconciliation_complete=current.reconciliation_complete,
        )

    register_trading_reads(app, "demo", capability.session_id, observe, book, trading_status, read_events)

    def receipt_for(read: Callable[[str], CommandRecord | None], request_id: str) -> DemoCommand:
        try:
            record = read(request_id)
            if record is not None:
                return DemoCommand(
                    session_id=capability.session_id,
                    request_id=request_id,
                    command_id=record.id,
                    client_order_id=record.native_client_order_id,
                    state=record.state,
                    cumulative_filled=decimal_text(record.cumulative_filled),
                )
        except Exception:  # noqa: BLE001 - expose only fixed observation failures
            raise HTTPException(503, "unavailable") from None
        raise HTTPException(404, "unknown_order")

    receipt_errors = {**errors, 404: {"model": DemoObservationError}}

    @app.get("/api/v1/demo/commands/{request_id}", dependencies=[Depends(observe)], responses=receipt_errors)
    async def command(request_id: Opaque) -> DemoCommand:
        """Read the latest order state by the original order request ID."""
        return receipt_for(read_command, request_id)

    @app.get("/api/v1/demo/cancellations/{request_id}", dependencies=[Depends(observe)], responses=receipt_errors)
    async def cancellation(request_id: Opaque) -> DemoCommand:
        """Read the linked order state by a journaled cancellation request ID."""
        return receipt_for(read_cancellation, request_id)

    return app
