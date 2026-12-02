"""Authenticated Testnet observation, strategy intake, and protective controls."""

import asyncio
from collections.abc import Awaitable, Callable
from threading import Lock
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from quant_data.commands import CommandRecord, CommandState, InvalidTransition, LedgerConflict, decimal_text
from quant_data.native_strategy_store import StrategyQueueUnavailable
from quant_data.position_outcome_source import MAX_POSITION_QUERY_MS

from .bybit_strategy_activation import TestnetActivationReceipt, TestnetActivationRequest, TestnetActivationSet
from .bybit_strategy_execution import TestnetStrategyReceipt, TestnetStrategyRequestInput
from .bybit_strategy_execution_evidence import TestnetStrategyExecutionEvidence
from .bybit_strategy_grant import PositionActions
from .bybit_strategy_history import TestnetStrategyHistory
from .bybit_strategy_plan import MAX_PLAN_SYMBOLS, StrategyPlanUnavailable, TestnetStrategyPlan
from .local_http_auth import authorize_local_capability
from .native_risk_observation import NativeRiskObservation
from .paper_config import Capability
from .research_evaluation import TestnetSymbol
from .testnet_position_contract import (
    POSITION_OPENING_LOOKBACK_MS,
    POSITION_QUERY_WINDOW_MS,
    TestnetStrategyPerformance,
)
from .trading_observation import TradingBook
from .trading_read_api import TradingEventRead, register_trading_reads
from .trading_read_models import TradingReadStatus
from .venue_history import HistoryRead, register_venue_history

type NativeConnection = Literal["disabled", "connecting", "connected", "failed"]
Opaque = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$", min_length=1, max_length=128)]
Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]


class TestnetStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["testnet"] = "testnet"
    session_id: Opaque
    generation: Counter
    reconciliation_revision: Counter
    reconciliation_fresh: bool
    private_stream_healthy: bool
    protected: bool
    entry_mode: Literal["open", "freeze", "stop"]
    entry_revision: Counter
    managed_pending: Counter
    native_state: NativeConnection
    market_queue: Counter | None
    execution_queue: Counter | None
    private_reconnects: Counter
    native_restart_count: Counter = 0
    native_acceptance_latency_ms: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None
    scheduling_allowed: bool
    strategy_symbols: Annotated[tuple[TestnetSymbol, ...], Field(max_length=32)] = ()
    strategy_grant_active: bool = False
    strategy_position_actions: PositionActions | None = None


class TestnetCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["testnet"] = "testnet"
    session_id: Opaque
    request_id: Opaque
    command_id: Opaque
    client_order_id: Opaque
    state: CommandState
    cumulative_filled: Annotated[str, Field(pattern=r"^[0-9]{1,31}(\.[0-9]{1,18})?$")]


class TestnetReadError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detail: Literal[
        "authentication_required",
        "observation_forbidden",
        "invalid_request",
        "unknown_order",
        "unavailable",
        "strategy_plan_disabled",
        "strategy_plan_unavailable",
        "strategy_request_unknown",
        "strategy_submission_disabled",
        "strategy_request_conflict",
        "strategy_request_unavailable",
        "strategy_activation_disabled",
        "strategy_activation_conflict",
        "strategy_activation_unavailable",
        "entry_control_disabled",
        "entry_control_forbidden",
        "entry_control_conflict",
        "entry_control_unavailable",
    ]


class TestnetEntryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["testnet"]
    session_id: Opaque
    request_id: Opaque
    action: Literal["freeze", "stop"]


class TestnetEntryReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["testnet"] = "testnet"
    session_id: Opaque
    request_id: Opaque
    action: Literal["freeze", "stop"]
    applied_revision: Annotated[int, Field(gt=0, le=2**53 - 1)]
    entry_mode: Literal["open", "freeze", "stop"]
    entry_revision: Counter


class TestnetStrategySelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    symbols: Annotated[list[TestnetSymbol], Field(min_length=1, max_length=MAX_PLAN_SYMBOLS)]


def create_testnet_status_app(
    capability: Capability,
    authority: str,
    read_status: Callable[[], TestnetStatus],
    read_order: Callable[[str], CommandRecord | None],
    read_strategy_plan: Callable[[tuple[str, ...]], Awaitable[TestnetStrategyPlan]] | None = None,
    read_request: Callable[[str], TestnetStrategyReceipt | None] | None = None,
    submit_request: Callable[[TestnetStrategyRequestInput], TestnetStrategyReceipt] | None = None,
    submit_capability: Capability | None = None,
    *,
    read_book: Callable[[], TradingBook] | None = None,
    read_risk: Callable[[], NativeRiskObservation] | None = None,
    read_events: TradingEventRead | None = None,
    read_venue_history: HistoryRead | None = None,
    read_strategy_history: Callable[[], TestnetStrategyHistory] | None = None,
    read_strategy_execution: Callable[[str], TestnetStrategyExecutionEvidence | None] | None = None,
    read_strategy_performance: Callable[[TestnetSymbol, int, int, int | None], TestnetStrategyPerformance]
    | None = None,
    control_capability: Capability | None = None,
    change_entry: Callable[[TestnetEntryRequest], TestnetEntryReceipt] | None = None,
    change_activation: Callable[[TestnetActivationRequest], TestnetActivationReceipt] | None = None,
    read_activations: Callable[[], TestnetActivationSet] | None = None,
) -> FastAPI:
    """Serve observation and independently authorized native strategy intake."""
    app = FastAPI(
        title="Bybit Quant Testnet Observation", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None
    )
    bearer = HTTPBearer(auto_error=False)
    performance_read_lock = Lock()

    async def observe(
        request: Request, principal: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
    ) -> None:
        authorize_local_capability(request, principal, capability, authority, "observe")

    async def submit_principal(
        request: Request, principal: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
    ) -> None:
        if submit_capability is None:
            raise HTTPException(404, "strategy_submission_disabled")
        authorize_local_capability(request, principal, submit_capability, authority, "control")

    async def control_principal(
        request: Request, principal: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
    ) -> None:
        if control_capability is None:
            raise HTTPException(404, "entry_control_disabled")
        authorize_local_capability(request, principal, control_capability, authority, "control")

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "invalid_request"}, status_code=422)

    errors: dict[int | str, dict[str, object]] = {code: {"model": TestnetReadError} for code in (401, 403, 422, 503)}

    @app.get("/api/v1/testnet/status", dependencies=[Depends(observe)], responses=errors)
    async def status() -> TestnetStatus:
        try:
            return read_status()
        except Exception:  # noqa: BLE001 - route returns no internal diagnostics
            raise HTTPException(503, "unavailable") from None

    @app.get("/api/v1/testnet/book", dependencies=[Depends(observe)], responses=errors)
    async def book() -> TradingBook:
        try:
            if read_book is None:
                raise ValueError("no_reconciled_book")
            return read_book()
        except Exception:  # noqa: BLE001 - account projection errors are redacted at the boundary
            raise HTTPException(503, "unavailable") from None

    @app.get("/api/v1/testnet/risk", dependencies=[Depends(observe)], responses=errors)
    @app.get("/api/v1/risk", dependencies=[Depends(observe)], responses=errors)
    async def risk() -> NativeRiskObservation:
        try:
            if read_risk is None:
                raise ValueError("risk_observation_unavailable")
            return read_risk()
        except Exception:  # noqa: BLE001 - keep owner storage and policy diagnostics private
            raise HTTPException(503, "unavailable") from None

    async def trading_status() -> TradingReadStatus:
        current = await status()
        ready = current.reconciliation_fresh and current.private_stream_healthy
        return TradingReadStatus(
            environment=current.environment,
            session_id=current.session_id,
            generation=current.generation,
            ready=ready,
            protected=current.protected or current.entry_mode != "open",
            private_stream_healthy=current.private_stream_healthy,
            reconciliation_revision=current.reconciliation_revision,
            reconciliation_complete=True if ready else None,
        )

    register_trading_reads(app, "testnet", capability.session_id, observe, book, trading_status, read_events)

    @app.get("/api/v1/testnet/strategy-history", dependencies=[Depends(observe)], responses=errors)
    @app.get("/api/v1/decisions", dependencies=[Depends(observe)], responses=errors)
    async def strategy_history() -> TestnetStrategyHistory:
        try:
            if read_strategy_history is None:
                raise ValueError("strategy_history_unavailable")
            return read_strategy_history()
        except Exception:  # noqa: BLE001 - no database or capability details cross the boundary
            raise HTTPException(503, "unavailable") from None

    @app.get(
        "/api/v1/testnet/strategy-executions",
        dependencies=[Depends(observe)],
        responses={**errors, 404: {"model": TestnetReadError}},
    )
    def strategy_execution(
        request_id: Annotated[str, Query(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")],
    ) -> TestnetStrategyExecutionEvidence:
        if read_strategy_execution is None:
            raise HTTPException(503, "unavailable")
        try:
            evidence = read_strategy_execution(request_id)
        except Exception:  # noqa: BLE001 - keep ledger and private report details inside the owner
            raise HTTPException(503, "unavailable") from None
        if evidence is None:
            raise HTTPException(404, "strategy_request_unknown")
        return evidence

    @app.get("/api/v1/testnet/strategy-performance", dependencies=[Depends(observe)], responses=errors)
    def strategy_performance(
        symbol: TestnetSymbol,
        start_ms: Annotated[int, Query(gt=0, le=MAX_POSITION_QUERY_MS)],
        end_ms: Annotated[int, Query(gt=0, le=MAX_POSITION_QUERY_MS)],
        opened_since_ms: Annotated[int | None, Query(gt=0, le=MAX_POSITION_QUERY_MS)] = None,
    ) -> TestnetStrategyPerformance:
        if not 0 < end_ms - start_ms <= POSITION_QUERY_WINDOW_MS or (
            opened_since_ms is not None and not 0 <= start_ms - opened_since_ms <= POSITION_OPENING_LOOKBACK_MS
        ):
            raise HTTPException(422, "invalid_request")
        if read_strategy_performance is None or not performance_read_lock.acquire(blocking=False):
            raise HTTPException(503, "unavailable")
        try:
            return read_strategy_performance(symbol, start_ms, end_ms, opened_since_ms)
        except Exception:  # noqa: BLE001 - keep private venue and ledger diagnostics inside the owner
            raise HTTPException(503, "unavailable") from None
        finally:
            performance_read_lock.release()

    register_venue_history(app, "testnet", observe, read_venue_history)

    @app.get(
        "/api/v1/testnet/commands/by-request",
        dependencies=[Depends(observe)],
        responses={**errors, 404: {"model": TestnetReadError}},
    )
    async def order(request_id: Annotated[str, Query(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]) -> TestnetCommand:
        try:
            record = read_order(request_id)
        except Exception:  # noqa: BLE001 - route returns no internal diagnostics
            raise HTTPException(503, "unavailable") from None
        if record is None:
            raise HTTPException(404, "unknown_order")
        return TestnetCommand(
            session_id=capability.session_id,
            request_id=record.command.request_id,
            command_id=record.id,
            client_order_id=record.native_client_order_id,
            state=record.state,
            cumulative_filled=decimal_text(record.cumulative_filled),
        )

    async def build_strategy_plan(symbols: list[str]) -> TestnetStrategyPlan:
        if read_strategy_plan is None:
            raise HTTPException(404, "strategy_plan_disabled")
        try:
            return await read_strategy_plan(tuple(symbols))
        except Exception:  # noqa: BLE001 - don't echo venue, policy or request payloads
            raise HTTPException(503, "strategy_plan_unavailable") from None

    plan_errors = {**errors, 404: {"model": TestnetReadError}}

    @app.get("/api/v1/testnet/strategy-plan", dependencies=[Depends(observe)], responses=plan_errors)
    async def strategy_plan(
        symbol: Annotated[list[TestnetSymbol], Query(min_length=1, max_length=MAX_PLAN_SYMBOLS)],
    ) -> TestnetStrategyPlan:
        return await build_strategy_plan(symbol)

    @app.post(
        "/api/v1/strategies/select",
        dependencies=[Depends(observe)],
        responses=plan_errors,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": TestnetStrategySelection.model_json_schema()}},
            }
        },
    )
    async def select_strategies(request: Request) -> TestnetStrategyPlan:
        try:
            payload = TestnetStrategySelection.model_validate_json(await _bounded_json(request))
            if len(set(payload.symbols)) != len(payload.symbols):
                raise ValueError("duplicate_strategy_selection_symbol")
        except (TimeoutError, ValueError):
            raise HTTPException(422, "invalid_request") from None
        return await build_strategy_plan(payload.symbols)

    @app.get("/api/v1/strategies/activations", dependencies=[Depends(observe)], responses=plan_errors)
    async def activations() -> TestnetActivationSet:
        try:
            if read_activations is not None:
                return read_activations()
        except Exception:  # noqa: BLE001 - only publish redacted status when the ledger is unavailable
            raise HTTPException(503, "strategy_activation_unavailable") from None
        raise HTTPException(404, "strategy_activation_disabled")

    activation_schema = TestnetActivationRequest.model_json_schema(ref_template="#/components/schemas/{model}")
    activation_schema.pop("$defs", None)

    @app.post(
        "/api/v1/strategies/activate",
        dependencies=[Depends(control_principal)],
        responses={**plan_errors, 409: {"model": TestnetReadError}},
        openapi_extra={
            "requestBody": {"required": True, "content": {"application/json": {"schema": activation_schema}}}
        },
    )
    async def activate_strategy(request: Request) -> TestnetActivationReceipt:
        if change_activation is None:
            raise HTTPException(404, "strategy_activation_disabled")
        try:
            payload = TestnetActivationRequest.model_validate_json(await _bounded_json(request))
        except (ValidationError, TimeoutError):
            raise HTTPException(422, "invalid_request") from None
        try:
            return change_activation(payload)
        except LedgerConflict:
            raise HTTPException(409, "strategy_activation_conflict") from None
        except (ValueError, InvalidTransition):
            raise HTTPException(409, "strategy_activation_unavailable") from None
        except Exception:  # noqa: BLE001 - policy and persistence errors may contain private input
            raise HTTPException(503, "strategy_activation_unavailable") from None

    request_path = "/api/v1/testnet/strategy-requests"

    @app.get(request_path, dependencies=[Depends(observe)], responses={**errors, 404: {"model": TestnetReadError}})
    async def strategy_receipt(
        request_id: Annotated[str, Query(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")],
    ) -> TestnetStrategyReceipt:
        try:
            receipt = None if read_request is None else read_request(request_id)
        except Exception:  # noqa: BLE001 - the transport returns only fixed failures
            raise HTTPException(503, "strategy_request_unavailable") from None
        if receipt is None:
            raise HTTPException(404, "strategy_request_unknown")
        return receipt

    @app.post(
        request_path,
        dependencies=[Depends(submit_principal)],
        status_code=202,
        responses={**errors, 404: {"model": TestnetReadError}, 409: {"model": TestnetReadError}},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {"schema": TestnetStrategyRequestInput.model_json_schema()},
                },
            }
        },
    )
    async def create_strategy_request(request: Request) -> TestnetStrategyReceipt:
        if submit_request is None:
            raise HTTPException(404, "strategy_submission_disabled")
        try:
            payload = TestnetStrategyRequestInput.model_validate_json(await _bounded_json(request))
            return submit_request(payload)
        except (ValidationError, TimeoutError):
            raise HTTPException(422, "invalid_request") from None
        except LedgerConflict:
            raise HTTPException(409, "strategy_request_conflict") from None
        except (StrategyQueueUnavailable, StrategyPlanUnavailable, InvalidTransition):
            raise HTTPException(409, "strategy_request_unavailable") from None
        except HTTPException:
            raise
        except Exception:  # noqa: BLE001 - venue and grant diagnostics stay within the owner
            raise HTTPException(503, "strategy_request_unavailable") from None

    @app.post(
        "/api/v1/testnet/entry-control",
        dependencies=[Depends(control_principal)],
        responses={**errors, 404: {"model": TestnetReadError}, 409: {"model": TestnetReadError}},
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": TestnetEntryRequest.model_json_schema()}},
            }
        },
    )
    async def entry_control(request: Request) -> TestnetEntryReceipt:
        if change_entry is None:
            raise HTTPException(404, "entry_control_disabled")
        try:
            payload = TestnetEntryRequest.model_validate_json(await _bounded_json(request))
            if payload.session_id != capability.session_id:
                raise HTTPException(403, "entry_control_forbidden")
            return await asyncio.to_thread(change_entry, payload)
        except (ValidationError, TimeoutError):
            raise HTTPException(422, "invalid_request") from None
        except (LedgerConflict, InvalidTransition):
            raise HTTPException(409, "entry_control_conflict") from None
        except HTTPException:
            raise
        except Exception:  # noqa: BLE001 - owner and persistence failures stay within the service
            raise HTTPException(503, "entry_control_unavailable") from None

    return app


async def _bounded_json(request: Request) -> bytearray:
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json" or request.url.query:
        raise HTTPException(422, "invalid_request")
    body = bytearray()
    async with asyncio.timeout(1):
        async for chunk in request.stream():
            if len(body) + len(chunk) > 1024:
                raise HTTPException(422, "invalid_request")
            body.extend(chunk)
    return body
