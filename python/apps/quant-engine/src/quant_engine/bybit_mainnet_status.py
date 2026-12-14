"""Observe the Mainnet owner through one scoped loopback principal."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import time_ns
from typing import Annotated, Literal, Self

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from quant_data.commands import CommandState
from quant_data.mainnet_strategy_store import MainnetStrategyActivity

from .bybit_mainnet_control import MainnetNativeState
from .bybit_mainnet_control_api import DecimalText, MainnetControlOperations, Symbol, register_mainnet_control
from .bybit_mainnet_policy import NS_PER_MS
from .bybit_mainnet_strategy import MainnetStrategyOutcome, StrategyId, Version
from .local_capability import LocalCapabilityBroker
from .local_http_auth import authorize_local_capability
from .local_http_server import LOOPBACK_HOST, LoopbackCapabilityServer
from .native_risk_observation import NativeRiskObservation
from .paper_api_models import Opaque
from .paper_config import Capability
from .trading_observation import MainnetTradingBook
from .trading_read_api import TradingEventRead, register_trading_reads
from .trading_read_models import TradingReadStatus
from .venue_history import HistoryRead, register_venue_history

_Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Measurement = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class MainnetEmergencyStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    sequence: _Counter
    permit_active: bool
    pending_orders: _Counter
    claimed_pending: _Counter
    claimed_settled: _Counter
    outside_orders: _Counter | None


class MainnetPositionExitStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    sequence: _Counter
    request_id: Opaque
    symbol: Symbol
    expires_at_ms: _Counter
    command_state: CommandState | None
    filled_quantity: DecimalText | None


class MainnetLatestProposalStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    strategy_id: StrategyId
    strategy_version: Version
    age_ms: _Measurement | None
    recorded_outcome: MainnetStrategyOutcome
    command_state: CommandState | None


class MainnetStrategyActivityStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    queue_depth: _Counter
    risk_vetoes: _Counter
    latest: MainnetLatestProposalStatus | None

    @classmethod
    def from_activity(cls, activity: MainnetStrategyActivity) -> Self:
        proposal = activity.latest
        latest = None
        if proposal is not None:
            age_ns = time_ns() - proposal.received_at_ns
            latest = MainnetLatestProposalStatus.model_validate(
                {
                    "strategy_id": proposal.strategy_id,
                    "strategy_version": proposal.strategy_version,
                    "age_ms": age_ns / NS_PER_MS if age_ns >= 0 else None,
                    "recorded_outcome": proposal.recorded_outcome,
                    "command_state": proposal.command_state,
                }
            )
        return cls(queue_depth=activity.queue_depth, risk_vetoes=activity.risk_vetoes, latest=latest)


class MainnetOwnerStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["mainnet"] = "mainnet"
    state: Literal["observing"] = "observing"
    protected: bool = True
    order_submission_allowed: bool = False
    native_state: MainnetNativeState = "disabled"
    authorized_until_ms: _Counter | None = None
    native_market_queue: _Counter | None = None
    native_execution_event_queue: _Counter | None = None
    native_acceptance_latency_ms: _Measurement | None = None
    emergency: MainnetEmergencyStatus | None = None
    position_exit: MainnetPositionExitStatus | None = None
    strategy_activity: MainnetStrategyActivityStatus | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    session_id: Opaque
    generation: _Counter
    reconciliation_revision: _Counter
    reconciliation_fresh: bool
    reconciliation_complete: bool
    reconciliation_failed: bool
    reconciliation_latency_ms: _Measurement | None
    reconciliation_age_ms: _Measurement | None = None
    reconciliation_reason: Opaque | None
    private_stream_healthy: bool
    private_stream_reason: Opaque | None
    queued_events: _Counter
    reconnects: _Counter
    process_cpu_percent: _Measurement
    process_peak_rss_bytes: _Counter


class MainnetObservationError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detail: Literal["authentication_required", "observation_forbidden", "unavailable"]


def create_mainnet_status_app(
    capability: Capability,
    authority: str,
    read_status: Callable[[bool], MainnetOwnerStatus],
    read_book: Callable[[], MainnetTradingBook],
    *,
    control: Capability | None = None,
    order: Capability | None = None,
    operations: MainnetControlOperations | None = None,
    proposal: Capability | None = None,
    read_risk: Callable[[], NativeRiskObservation] | None = None,
    read_events: TradingEventRead | None = None,
    read_venue_history: HistoryRead | None = None,
    account_ref: str = "schema-account",
) -> FastAPI:
    app = FastAPI(
        title="Bybit Quant Mainnet Observation", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None
    )
    bearer = HTTPBearer(auto_error=False)

    async def observe(
        request: Request, principal: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
    ) -> None:
        authorize_local_capability(request, principal, capability, authority, "observe")

    errors: dict[int | str, dict[str, object]] = {code: {"model": MainnetObservationError} for code in (401, 403, 503)}

    @app.get("/api/v1/mainnet/status", dependencies=[Depends(observe)], responses=errors)
    async def status(include_strategy_activity: bool = False) -> MainnetOwnerStatus:
        try:
            return read_status(include_strategy_activity)
        except Exception:  # noqa: BLE001 - never expose owner or persistence diagnostics
            raise HTTPException(503, "unavailable") from None

    @app.get("/api/v1/mainnet/book", dependencies=[Depends(observe)], responses=errors)
    async def book() -> MainnetTradingBook:
        try:
            return read_book()
        except Exception:  # noqa: BLE001 - the caller only receives fixed availability states
            raise HTTPException(503, "unavailable") from None

    @app.get("/api/v1/mainnet/risk", dependencies=[Depends(observe)], responses=errors)
    @app.get("/api/v1/risk", dependencies=[Depends(observe)], responses=errors)
    async def risk() -> NativeRiskObservation:
        try:
            if read_risk is None:
                raise ValueError("risk_observation_unavailable")
            return read_risk()
        except Exception:  # noqa: BLE001 - the caller only receives fixed availability states
            raise HTTPException(503, "unavailable") from None

    async def trading_status() -> TradingReadStatus:
        current = await status()
        return TradingReadStatus(
            environment=current.environment,
            session_id=current.session_id,
            generation=current.generation,
            ready=current.reconciliation_fresh,
            protected=current.protected,
            private_stream_healthy=current.private_stream_healthy,
            reconciliation_revision=current.reconciliation_revision,
            reconciliation_complete=current.reconciliation_complete,
        )

    register_trading_reads(app, "mainnet", capability.session_id, observe, book, trading_status, read_events)
    register_venue_history(app, "mainnet", observe, read_venue_history)
    register_mainnet_control(app, authority, capability.session_id, account_ref, control, order, operations, proposal)
    return app


@dataclass(frozen=True)
class MainnetObservationBinding:
    socket_path: Path
    port: int
    control_socket: Path | None = None
    order_socket: Path | None = None
    proposal_socket: Path | None = None

    def __post_init__(self) -> None:
        paths = [
            path
            for path in (self.socket_path, self.control_socket, self.order_socket, self.proposal_socket)
            if path is not None
        ]
        if len(set(paths)) != len(paths) or (self.order_socket is not None and self.control_socket is None):
            raise ValueError("Mainnet capability scopes require distinct sockets")


class MainnetStatusServer(LoopbackCapabilityServer):
    def __init__(
        self,
        binding: MainnetObservationBinding,
        session_id: str,
        read_status: Callable[[bool], MainnetOwnerStatus],
        read_book: Callable[[], MainnetTradingBook],
        *,
        account_ref: str,
        operations: MainnetControlOperations | None = None,
        read_risk: Callable[[], NativeRiskObservation] | None = None,
        read_events: TradingEventRead | None = None,
        read_venue_history: HistoryRead | None = None,
    ) -> None:
        authority = f"{LOOPBACK_HOST}:{binding.port}"
        brokers: list[LocalCapabilityBroker] = []

        def register(path: Path, scope: str) -> Capability:
            principal = Capability(secrets.token_urlsafe(48).encode("ascii"), session_id, frozenset({scope}))
            brokers.append(LocalCapabilityBroker(path, principal, f"http://{authority}", environment="mainnet"))
            return principal

        observer = register(binding.socket_path, "observe")
        control = None if binding.control_socket is None else register(binding.control_socket, "control")
        order = None if binding.order_socket is None else register(binding.order_socket, "order")
        proposal = None if binding.proposal_socket is None else register(binding.proposal_socket, "proposal")
        app = create_mainnet_status_app(
            observer,
            authority,
            read_status,
            read_book,
            control=control,
            order=order,
            operations=operations,
            proposal=proposal,
            read_risk=read_risk,
            read_events=read_events,
            read_venue_history=read_venue_history,
            account_ref=account_ref,
        )
        super().__init__(app, binding.port, tuple(brokers), label="mainnet_status")
