"""Demo-only protective controls, serialized with admission and separately authorized."""

import asyncio
from collections.abc import Callable
from time import time_ns
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from quant_data.commands import InvalidTransition, LedgerConflict
from quant_data.reconciliation_store import ReconciliationRecord

from .bybit_entry_gate import BybitEntryGate
from .bybit_session import BybitAccountSession
from .bybit_status_api import Counter, Opaque
from .bybit_stop_drain import BybitStopDrain
from .local_http_auth import authorize_local_capability, read_bounded_control_json
from .paper_config import Capability


class _DemoControl(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class DemoEntryRequest(_DemoControl):
    environment: Literal["demo"]
    session_id: Opaque
    request_id: Opaque
    action: Literal["freeze", "stop"]


class DemoEntryReceipt(_DemoControl):
    environment: Literal["demo"] = "demo"
    session_id: Opaque
    request_id: Opaque
    action: Literal["freeze", "stop"]
    applied_revision: Annotated[int, Field(gt=0, le=2**53 - 1)]
    entry_mode: Literal["open", "freeze", "stop"]
    entry_revision: Counter


class DemoEntryControlStatus(_DemoControl):
    control_enabled: bool
    cancellation_enabled: bool
    mode: Literal["open", "freeze", "stop"]
    frozen: bool
    revision: Counter
    managed_pending: Counter
    outside_native_scope: Counter
    other_open_orders: Counter | None
    latest_cancel_outcome: Opaque | None
    latest_cancel_reasons: Annotated[tuple[Opaque, ...], Field(max_length=32)]


class DemoControlError(BaseModel):
    detail: Literal[
        "authentication_required",
        "observation_forbidden",
        "invalid_request",
        "entry_control_disabled",
        "entry_control_forbidden",
        "entry_control_conflict",
        "entry_control_unavailable",
    ]


class DemoProtectiveControl:
    """Own only protective actions; no resume, opening orders or position exits."""

    def __init__(
        self,
        session: BybitAccountSession,
        gate: BybitEntryGate,
        drain: BybitStopDrain,
        symbols: tuple[str, ...],
        *,
        enabled: bool,
        cancellation_enabled: bool,
    ) -> None:
        if session.binding().environment != "demo":
            raise ValueError("Demo control environment invalid")
        self._session, self._gate, self.drain = session, gate, drain
        self._symbols, self._enabled, self._cancellation_enabled = symbols, enabled, cancellation_enabled

    def status(self, snapshot: ReconciliationRecord | None) -> DemoEntryControlStatus:
        return DemoEntryControlStatus(
            control_enabled=self._enabled,
            cancellation_enabled=self._cancellation_enabled,
            **self.drain.facts(self._symbols, snapshot),
        )

    def change(self, request: DemoEntryRequest) -> DemoEntryReceipt:
        if not self._enabled or request.session_id != self._session.session_id:
            raise InvalidTransition("Demo control scope invalid")
        # Match the owner-before-entry lock order used at native handoff. PG
        # ownership remains held until its independently bound control write commits.
        with self._session.execution_window(), self._gate.serialized(wait_seconds=2) as window:
            applied = window.control.change(request.action, request.request_id, time_ns())
        return DemoEntryReceipt(
            session_id=self._session.session_id,
            request_id=request.request_id,
            action=request.action,
            applied_revision=applied.applied_revision,
            entry_mode=applied.state.mode,
            entry_revision=applied.state.revision,
        )


def register_demo_control(
    app: FastAPI,
    capability: Capability | None,
    authority: str,
    session_id: str,
    change: Callable[[DemoEntryRequest], DemoEntryReceipt] | None,
) -> None:
    bearer = HTTPBearer(auto_error=False)

    async def principal(
        request: Request, supplied: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
    ) -> None:
        if capability is None:
            raise HTTPException(404, "entry_control_disabled")
        authorize_local_capability(request, supplied, capability, authority, "control")

    @app.post(
        "/api/v1/demo/entry-control",
        dependencies=[Depends(principal)],
        responses={code: {"model": DemoControlError} for code in (401, 403, 404, 409, 422, 503)},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": DemoEntryRequest.model_json_schema()}},
            },
        },
    )
    async def entry_control(request: Request) -> DemoEntryReceipt:
        if change is None:
            raise HTTPException(404, "entry_control_disabled")
        try:
            payload = DemoEntryRequest.model_validate_json(await read_bounded_control_json(request))
            if payload.session_id != session_id:
                raise HTTPException(403, "entry_control_forbidden")
            return await asyncio.to_thread(change, payload)
        except (ValidationError, TimeoutError):
            raise HTTPException(422, "invalid_request") from None
        except (LedgerConflict, InvalidTransition):
            raise HTTPException(409, "entry_control_conflict") from None
        except HTTPException:
            raise
        except Exception:  # noqa: BLE001 - owner/DB diagnostics never leave the protective boundary
            raise HTTPException(503, "entry_control_unavailable") from None
