"""Separate trusted Mainnet activation, stop and order transport from observation."""

from decimal import Decimal
from typing import Annotated, Literal, Protocol

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPBearer
from pydantic import Field
from quant_data.commands import (
    CONDITIONAL_EXIT_TRIGGER_BASIS,
    CommandRecord,
    CommandState,
    Environment,
    InvalidTransition,
    LedgerConflict,
    OrderCommand,
    OrderType,
    Side,
    decimal_text,
)
from quant_data.mainnet_authorization_contracts import MainnetActivationPreview, MainnetActivationReceipt
from quant_data.mainnet_emergency import MainnetCancellationPermit
from quant_data.mainnet_position_exit import MainnetExitPermit, MainnetExitPreview
from quant_data.native_strategy_store import StrategyQueueUnavailable
from starlette.middleware.base import RequestResponseEndpoint

from .bybit_mainnet_execution import MainnetOrderReceipt
from .bybit_mainnet_policy import NS_PER_MS
from .bybit_mainnet_strategy import (
    MainnetStrategyChoice,
    MainnetStrategyPlan,
    MainnetStrategyReceipt,
    MainnetStrategyRequestInput,
)
from .local_http_auth import authorize_local_capability
from .paper_api_models import Opaque, PaperModel
from .paper_config import Capability

PositiveInt = Annotated[int, Field(gt=0, le=2**53 - 1)]
DecimalText = Annotated[str, Field(pattern=r"^[0-9]{1,19}(\.[0-9]{1,18})?$", max_length=38)]
Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9]{1,24}USDT$", max_length=28)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$", max_length=64)]
_MAX_CONTROL_REQUEST_BYTES = 4096
_ACTIVATION = "/api/v1/mainnet/activation"
_AUTHORIZE_LIVE = "/api/v1/trading/authorize-live"
_ORDERS = "/api/v1/mainnet/orders"
_ORDER_LOOKUP = f"{_ORDERS}/by-request"
_POSITION_EXIT = "/api/v1/mainnet/position-exit"
_STRATEGY_REQUESTS = "/api/v1/mainnet/strategy-requests"
_ABANDON_MISSING_STRATEGY = f"{_STRATEGY_REQUESTS}/abandon-missing"
_SCOPES = {
    ("POST", f"{_ACTIVATION}/prepare"): "control",
    ("POST", f"{_ACTIVATION}/confirm"): "control",
    ("POST", _AUTHORIZE_LIVE): "control",
    ("POST", f"{_ACTIVATION}/stop"): "control",
    ("POST", f"{_ACTIVATION}/emergency-stop"): "control",
    ("POST", f"{_POSITION_EXIT}/prepare"): "control",
    ("POST", f"{_POSITION_EXIT}/confirm"): "control",
    ("POST", _ORDERS): "order",
    ("GET", _ORDER_LOOKUP): "order",
    ("POST", _STRATEGY_REQUESTS): "proposal",
    ("GET", _STRATEGY_REQUESTS): "proposal",
    ("GET", f"{_STRATEGY_REQUESTS}/plan"): "proposal",
    ("POST", _ABANDON_MISSING_STRATEGY): "proposal",
}


class MainnetRequest(PaperModel):
    environment: Literal["mainnet"]
    session_id: Opaque
    request_id: Opaque


class MainnetStrategyAbandoned(MainnetRequest):
    outcome: Literal["abandoned"]


class MainnetPrepareRequest(MainnetRequest):
    duration_seconds: PositiveInt


class MainnetEmergencyRequest(MainnetRequest):
    approval_ref: Opaque


class MainnetConfirmRequest(MainnetEmergencyRequest):
    preview_digest: Digest


class _MainnetLimitRequest(MainnetRequest):
    symbol: Symbol
    quantity: DecimalText
    limit_price: DecimalText


class MainnetExitTrigger(PaperModel):
    action: Literal["stop_loss", "take_profit"]
    trigger_price: DecimalText


class MainnetExitPrepareRequest(_MainnetLimitRequest):
    condition: MainnetExitTrigger | None = None


class MainnetSubmitRequest(_MainnetLimitRequest):
    side: Literal["buy", "sell"]


class MainnetExitCondition(MainnetExitTrigger):
    trigger_basis: Literal["LastPrice"]
    trigger_direction: Literal["rise", "fall"]
    time_in_force: Literal["GTC"]


class MainnetPositionExitPreview(PaperModel):
    environment: Literal["mainnet"] = "mainnet"
    session_id: Opaque
    account_ref: Opaque
    request_id: Opaque
    generation: PositiveInt
    reconciliation_revision: PositiveInt
    approval_expires_at_ms: PositiveInt
    preview_digest: Digest
    symbol: Symbol
    side: Literal["buy", "sell"]
    quantity: DecimalText
    position_quantity: DecimalText
    limit_price: DecimalText
    condition: MainnetExitCondition | None = None

    @classmethod
    def project(cls, preview: MainnetExitPreview) -> "MainnetPositionExitPreview":
        command = preview.command
        assert command.limit_price is not None and command.expected_position_quantity is not None
        condition = None
        if command.trigger_price is not None:
            direction = command.trigger_direction
            assert direction is not None
            condition = MainnetExitCondition(
                action="stop_loss" if command.order_type is OrderType.STOP_LIMIT else "take_profit",
                trigger_price=decimal_text(command.trigger_price),
                trigger_basis=CONDITIONAL_EXIT_TRIGGER_BASIS,
                trigger_direction=direction,
                time_in_force="GTC",
            )
        return cls(
            session_id=preview.session_id,
            account_ref=command.account_ref,
            request_id=command.request_id,
            generation=preview.generation,
            reconciliation_revision=preview.revision,
            approval_expires_at_ms=preview.approval_expires_at_ns // NS_PER_MS,
            preview_digest=preview.digest,
            symbol=command.symbol,
            side=command.side.value,
            quantity=decimal_text(command.quantity),
            position_quantity=decimal_text(command.expected_position_quantity),
            limit_price=decimal_text(command.limit_price),
            condition=condition,
        )


class MainnetApprovalPreview(PaperModel):
    environment: Literal["mainnet"] = "mainnet"
    session_id: Opaque
    account_ref: Opaque
    request_id: Opaque
    generation: PositiveInt
    reconciliation_revision: PositiveInt
    duration_seconds: PositiveInt
    approval_expires_at_ms: PositiveInt
    preview_digest: Digest
    symbols: list[Symbol]
    strategy_roster: list[MainnetStrategyChoice] = Field(default_factory=list)
    minimum_available_margin_usdt: DecimalText
    max_order_notional_usdt: DecimalText
    max_total_notional_usdt: DecimalText

    @classmethod
    def project(cls, preview: MainnetActivationPreview, request_id: str, account_ref: str) -> "MainnetApprovalPreview":
        return cls(
            session_id=preview.session_id,
            account_ref=account_ref,
            request_id=request_id,
            generation=preview.generation,
            reconciliation_revision=preview.reconciliation_revision,
            duration_seconds=preview.duration_seconds,
            approval_expires_at_ms=preview.approval_expires_at_ns // NS_PER_MS,
            preview_digest=preview.digest,
            symbols=list(preview.limits.symbols),
            strategy_roster=[
                MainnetStrategyChoice(symbol=symbol, strategy_id=name, strategy_version=version, evidence_digest=digest)
                for symbol, name, version, digest in preview.limits.strategy_roster
            ],
            minimum_available_margin_usdt=format(preview.limits.minimum_available_margin_usdt, "f"),
            max_order_notional_usdt=format(preview.limits.max_order_notional_usdt, "f"),
            max_total_notional_usdt=format(preview.limits.max_total_notional_usdt, "f"),
        )


class MainnetGranted(PaperModel):
    environment: Literal["mainnet"] = "mainnet"
    session_id: Opaque
    request_id: Opaque
    grant_sequence: PositiveInt
    generation: PositiveInt
    expires_at_ms: PositiveInt

    @classmethod
    def project(cls, receipt: MainnetActivationReceipt, request_id: str) -> "MainnetGranted":
        return cls(
            session_id=receipt.preview.session_id,
            request_id=request_id,
            grant_sequence=receipt.sequence,
            generation=receipt.preview.generation,
            expires_at_ms=receipt.expires_at_ns // NS_PER_MS,
        )


class MainnetStopped(PaperModel):
    environment: Literal["mainnet"] = "mainnet"
    session_id: Opaque
    request_id: Opaque
    revocation_sequence: PositiveInt


class MainnetEmergencyStopped(MainnetStopped):
    cancellation_expires_at_ms: PositiveInt


class MainnetPositionExitApproved(MainnetStopped):
    expires_at_ms: PositiveInt


class MainnetOrderOutcome(PaperModel):
    environment: Literal["mainnet"] = "mainnet"
    session_id: Opaque
    request_id: Opaque
    outcome: Literal["existing", "refused", "handed_off", "uncertain"]
    reasons: list[Opaque]
    command_id: Opaque | None
    client_order_id: Opaque | None
    command_state: CommandState | None
    filled_quantity: DecimalText | None

    @classmethod
    def project(cls, session_id: str, request_id: str, result: MainnetOrderReceipt) -> "MainnetOrderOutcome":
        row = result.command
        return cls(
            session_id=session_id,
            request_id=request_id,
            outcome=result.outcome,
            reasons=list(result.reasons),
            command_id=None if row is None else row.id,
            client_order_id=None if row is None else row.native_client_order_id,
            command_state=None if row is None else row.state,
            filled_quantity=None if row is None else decimal_text(row.cumulative_filled),
        )


class MainnetControlError(PaperModel):
    detail: Literal[
        "authentication_required", "observation_forbidden", "not_found", "conflict", "invalid_request", "unavailable"
    ]


class MainnetControlOperations(Protocol):
    def prepare(self, request_id: str, duration_seconds: int) -> MainnetActivationPreview: ...
    def confirm(self, request_id: str, digest: str, approval_ref: str) -> MainnetActivationReceipt: ...
    def stop(self, request_id: str) -> int: ...
    def emergency_stop(self, request_id: str, approval_ref: str) -> MainnetCancellationPermit: ...
    def prepare_exit(
        self,
        request_id: str,
        symbol: str,
        quantity: Decimal,
        price: Decimal,
        *,
        order_type: OrderType = OrderType.LIMIT,
        trigger_price: Decimal | None = None,
    ) -> MainnetExitPreview: ...
    def confirm_exit(self, request_id: str, digest: str, approval_ref: str) -> MainnetExitPermit: ...
    def order(self, request_id: str) -> CommandRecord | None: ...
    async def submit(self, command: OrderCommand) -> MainnetOrderReceipt: ...
    def strategy_plan(self) -> MainnetStrategyPlan: ...
    def strategy_request(self, request: MainnetStrategyRequestInput) -> MainnetStrategyReceipt: ...
    def strategy_receipt(self, request_id: str) -> MainnetStrategyReceipt | None: ...
    def abandon_missing_strategy(self, request_id: str) -> None: ...


def register_mainnet_control(
    app: FastAPI,
    authority: str,
    session_id: str,
    account_ref: str,
    control: Capability | None,
    order: Capability | None,
    operations: MainnetControlOperations | None,
    proposal: Capability | None = None,
) -> None:
    bearer = HTTPBearer(auto_error=False)

    @app.middleware("http")
    async def fence(request: Request, call_next: RequestResponseEndpoint) -> Response:
        scope = _SCOPES.get((request.method, request.scope["path"].rstrip("/")))
        if scope is None:
            return await call_next(request)
        capability = order if scope == "order" else proposal if scope == "proposal" else control
        if capability is None or operations is None:
            return JSONResponse(status_code=401, content={"detail": "authentication_required"})
        try:
            authorize_local_capability(request, await bearer(request), capability, authority, scope)
        except HTTPException as error:
            return JSONResponse(status_code=error.status_code, content={"detail": error.detail})
        lengths = request.headers.getlist("content-length")
        if request.method == "POST" and (
            request.headers.get("transfer-encoding") is not None
            or len(lengths) != 1
            or not lengths[0].isascii()
            or not lengths[0].isdigit()
            or len(lengths[0]) > 4
            or not 0 < int(lengths[0]) <= _MAX_CONTROL_REQUEST_BYTES
        ):
            return JSONResponse(status_code=422, content={"detail": "invalid_request"})
        try:
            return await call_next(request)
        except Exception:  # noqa: BLE001 - owner persistence and transport errors may contain private input
            return JSONResponse(status_code=503, content={"detail": "unavailable"})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: Exception) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": "invalid_request"})

    def owner(requested_session: str) -> MainnetControlOperations:
        if operations is None or requested_session != session_id:
            raise HTTPException(403, "observation_forbidden")
        return operations

    errors: dict[int | str, dict[str, object]] = {
        code: {"model": MainnetControlError} for code in (401, 403, 409, 422, 503)
    }

    @app.post(f"{_ACTIVATION}/prepare", responses=errors)
    async def prepare(body: MainnetPrepareRequest) -> MainnetApprovalPreview:
        try:
            preview = owner(body.session_id).prepare(body.request_id, body.duration_seconds)
            return MainnetApprovalPreview.project(preview, body.request_id, account_ref)
        except (InvalidTransition, LedgerConflict, StrategyQueueUnavailable):
            raise HTTPException(409, "conflict") from None
        except ValueError:
            raise HTTPException(422, "invalid_request") from None

    @app.post(f"{_ACTIVATION}/confirm", responses=errors)
    @app.post(_AUTHORIZE_LIVE, dependencies=[Depends(bearer)], responses=errors)
    async def confirm(body: MainnetConfirmRequest) -> MainnetGranted:
        try:
            receipt = owner(body.session_id).confirm(body.request_id, body.preview_digest, body.approval_ref)
            return MainnetGranted.project(receipt, body.request_id)
        except (InvalidTransition, LedgerConflict):
            raise HTTPException(409, "conflict") from None

    @app.post(f"{_ACTIVATION}/stop", responses=errors)
    async def stop(body: MainnetRequest) -> MainnetStopped:
        revision = owner(body.session_id).stop(body.request_id)
        return MainnetStopped(session_id=session_id, request_id=body.request_id, revocation_sequence=revision)

    @app.post(f"{_ACTIVATION}/emergency-stop", responses=errors)
    async def emergency_stop(body: MainnetEmergencyRequest) -> MainnetEmergencyStopped:
        try:
            permit = owner(body.session_id).emergency_stop(body.request_id, body.approval_ref)
        except (InvalidTransition, LedgerConflict):
            raise HTTPException(409, "conflict") from None
        return MainnetEmergencyStopped(
            session_id=session_id,
            request_id=body.request_id,
            revocation_sequence=permit.sequence,
            cancellation_expires_at_ms=permit.expires_at_ns // NS_PER_MS,
        )

    @app.post(f"{_POSITION_EXIT}/prepare", responses=errors, response_model_exclude_none=True)
    async def prepare_exit(body: MainnetExitPrepareRequest) -> MainnetPositionExitPreview:
        try:
            condition = body.condition
            order_type = OrderType.LIMIT
            if condition is not None:
                order_type = OrderType.STOP_LIMIT if condition.action == "stop_loss" else OrderType.LIMIT_IF_TOUCHED
            preview = owner(body.session_id).prepare_exit(
                body.request_id,
                body.symbol,
                Decimal(body.quantity),
                Decimal(body.limit_price),
                order_type=order_type,
                trigger_price=None if condition is None else Decimal(condition.trigger_price),
            )
            return MainnetPositionExitPreview.project(preview)
        except (InvalidTransition, LedgerConflict):
            raise HTTPException(409, "conflict") from None
        except ValueError:
            raise HTTPException(422, "invalid_request") from None

    @app.post(f"{_POSITION_EXIT}/confirm", responses=errors)
    async def confirm_exit(body: MainnetConfirmRequest) -> MainnetPositionExitApproved:
        try:
            permit = owner(body.session_id).confirm_exit(body.request_id, body.preview_digest, body.approval_ref)
        except (InvalidTransition, LedgerConflict, ValueError):
            raise HTTPException(409, "conflict") from None
        return MainnetPositionExitApproved(
            session_id=session_id,
            request_id=body.request_id,
            revocation_sequence=permit.sequence,
            expires_at_ms=permit.expires_at_ns // NS_PER_MS,
        )

    @app.post(_ORDERS, responses=errors)
    async def place(body: MainnetSubmitRequest) -> MainnetOrderOutcome:
        handler = owner(body.session_id)
        try:
            result = await handler.submit(
                OrderCommand(
                    Environment.MAINNET,
                    account_ref,
                    body.request_id,
                    body.symbol,
                    Side(body.side),
                    OrderType.LIMIT,
                    Decimal(body.quantity),
                    Decimal(body.limit_price),
                    immediate_or_cancel=True,
                )
            )
            return MainnetOrderOutcome.project(session_id, body.request_id, result)
        except (InvalidTransition, LedgerConflict):
            raise HTTPException(409, "conflict") from None
        except ValueError:
            raise HTTPException(422, "invalid_request") from None

    @app.get(_ORDER_LOOKUP, responses={**errors, 404: {"model": MainnetControlError}})
    async def observe_order(request_id: Annotated[Opaque, Query()]) -> MainnetOrderOutcome:
        record = owner(session_id).order(request_id)
        if record is None:
            raise HTTPException(404, "not_found")
        return MainnetOrderOutcome.project(session_id, request_id, MainnetOrderReceipt("existing", record))

    @app.get(f"{_STRATEGY_REQUESTS}/plan", responses=errors)
    async def strategy_plan() -> MainnetStrategyPlan:
        return owner(session_id).strategy_plan()

    @app.post(_STRATEGY_REQUESTS, responses=errors, status_code=202)
    async def create_strategy_request(body: MainnetStrategyRequestInput) -> MainnetStrategyReceipt:
        try:
            if body.session_id != session_id:
                raise HTTPException(403, "observation_forbidden")
            return owner(body.session_id).strategy_request(body)
        except (InvalidTransition, LedgerConflict):
            raise HTTPException(409, "conflict") from None
        except (ValueError, TypeError):
            raise HTTPException(422, "invalid_request") from None

    @app.get(_STRATEGY_REQUESTS, responses={**errors, 404: {"model": MainnetControlError}})
    async def get_strategy_request(request_id: Annotated[Opaque, Query()]) -> MainnetStrategyReceipt:
        receipt = owner(session_id).strategy_receipt(request_id)
        if receipt is None:
            raise HTTPException(404, "not_found")
        return receipt

    @app.post(_ABANDON_MISSING_STRATEGY, responses=errors)
    async def abandon_missing_strategy(body: MainnetRequest) -> MainnetStrategyAbandoned:
        try:
            owner(body.session_id).abandon_missing_strategy(body.request_id)
        except (InvalidTransition, LedgerConflict):
            raise HTTPException(409, "conflict") from None
        return MainnetStrategyAbandoned(
            environment=body.environment, session_id=body.session_id, request_id=body.request_id, outcome="abandoned"
        )
