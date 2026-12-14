"""Schema for the authenticated HTTP routes served by the DSH Host bundle."""

from typing import Annotated, Literal, Never

from fastapi import Depends, FastAPI, Header, Query
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, RootModel

_Moment = Annotated[int, Field(ge=0, le=8_640_000_000_000_000)]
_Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Uid = Annotated[str, Field(pattern=r"^[0-9]{1,24}$")]
_Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9]{2,32}$")]
_Attempt = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{32}$")]
_Job = Annotated[str, Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")]
_DecisionId = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:-]{1,128}$")]
_Text = Annotated[str, Field(max_length=500)]
_Environment = Literal["testnet", "demo", "live"]
_Direction = Literal["long", "short", "flat"]
_Role = Literal["market", "technical", "sentiment", "strategy", "bull", "bear", "risk", "portfolio"]
_Confidence = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class DshConnectBegin(_Contract):
    action: Literal["begin"]
    requestId: _Job


class DshConnectSelect(_Contract):
    action: Literal["select"]
    attempt: _Attempt
    id: _Uid


class DshConnectCancel(_Contract):
    action: Literal["cancel"]
    attempt: _Attempt


class DshConnectSubmitToken(_Contract):
    action: Literal["submit_token"]
    attempt: _Attempt
    token: Annotated[
        str, Field(min_length=1, max_length=4096, pattern=r"^[!-~]+$", json_schema_extra={"writeOnly": True})
    ]


class DshConnectSubmitCode(_Contract):
    action: Literal["submit_code"]
    attempt: _Attempt
    code: Annotated[
        str, Field(min_length=1, max_length=2048, pattern=r"^[!-~]+$", json_schema_extra={"writeOnly": True})
    ]


class DshConnectAction(
    RootModel[DshConnectBegin | DshConnectSelect | DshConnectCancel | DshConnectSubmitToken | DshConnectSubmitCode]
):
    pass


class DshOAuthState(_Contract):
    attempt: _Attempt
    stage: Literal["waiting", "authorizing", "cancelling", "authorized", "cancelled"]


class DshOAuthFailure(_Contract):
    attempt: _Attempt
    stage: Literal["failed"]
    reason: Literal["code_exchange", "account_list"] | None = None


class DshOAuthBrowser(_Contract):
    attempt: _Attempt
    stage: Literal["open_browser", "enter_token"]
    url: Annotated[str, Field(max_length=2048, pattern=r"^https://(testnet|www)\.bybit\.com/oauth\?")]


class DshOAuthAccount(_Contract):
    id: _Uid
    label: Annotated[str, Field(min_length=1, max_length=80)]


class DshOAuthAccounts(_Contract):
    attempt: _Attempt
    stage: Literal["select_account"]
    accounts: Annotated[list[DshOAuthAccount], Field(max_length=5)]


type DshOAuthAttempt = DshOAuthState | DshOAuthBrowser | DshOAuthAccounts | DshOAuthFailure


class DshOAuthStatus(_Contract):
    connected: bool
    accountId: _Uid | None = None


class DshBackgroundStatus(_Contract):
    state: Literal[
        "disabled",
        "not_configured",
        "environment_rejected",
        "starting",
        "running",
        "idle",
        "backoff",
        "blocked",
        "stopping",
    ]
    enabled: bool
    environment: Literal["testnet", "internal_paper", "demo", "live"]
    interval_ms: _Counter
    next_run_at_ms: _Moment | None
    last_started_at_ms: _Moment | None
    last_completed_at_ms: _Moment | None
    consecutive_failures: _Counter
    pending_recovery: _Counter
    last_outcome: Literal["completed", "failed"] | None
    decisions_recorded: _Counter | None


class DshResearchStatus(_Contract):
    state: Literal["disabled", "environment_rejected", "not_configured", "idle", "running", "blocked", "stopping"]
    active_job_id: _Job | None
    running_roles: Annotated[list[_Role], Field(max_length=8)]
    last_outcome: Literal["completed", "failed", "unsealed"] | None


class DshAgentStatus(_Contract):
    environment: _Environment
    background: DshBackgroundStatus
    research: DshResearchStatus


class DshSimulationDecision(_Contract):
    id: _DecisionId
    symbol: _Symbol
    recorded_at_ms: _Moment
    direction: _Direction
    status: Literal["open", "closed", "flat", "rejected"]
    confidence: _Confidence
    risk_allowed: bool | None
    trusted: Literal[False]
    thesis: _Text
    invalidation: _Text


class DshResearchDecision(_Contract):
    id: _Job
    symbol: _Symbol
    category: Literal["linear", "spot"]
    direction: _Direction
    strategy_id: Annotated[str, Field(min_length=1, max_length=96)] | None
    target_exposure: Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]
    confidence: _Confidence
    data_at_ms: _Moment
    expires_at_ms: _Moment
    trusted: Literal[False]
    reasoning_summary: _Text
    risk_summary: _Text


class DshSimulationDecisions(_Contract):
    source: Literal["local_simulation"]
    environment: _Environment
    items: Annotated[list[DshSimulationDecision], Field(max_length=25)]
    next_before: _DecisionId | None


class DshResearchDecisions(_Contract):
    source: Literal["research_team"]
    environment: Literal["testnet"]
    decision: DshResearchDecision | None


type DshDecisionResponse = DshSimulationDecisions | DshResearchDecisions


class DshDecisionQuery(_Contract):
    source: Literal["local_simulation", "research_team"] = "local_simulation"
    limit: Annotated[int, Field(ge=1, le=25)] = 20
    before: _DecisionId | None = None
    job_id: _Job | None = None


class DshGatewayError(_Contract):
    code: Literal["forbidden", "invalid_arguments", "busy", "not_found", "not_ready", "request_conflict", "unavailable"]


def _shape_only() -> Never:
    raise RuntimeError("Routes are served by the DSH Host connection bridge")


def dsh_gateway_schema() -> dict[str, object]:
    """Declare the schema without starting a second server or accepting credentials."""
    cookie = APIKeyHeader(
        name="Cookie",
        scheme_name="DshSession",
        description="Use the authority-bound session cookie issued by the DSH Web carrier.",
    )
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": DshGatewayError} for code in (403, 404, 409, 422, 503)
    }
    errors[401] = {"description": "DSH session required"}
    app = FastAPI(title="Bybit Quant DSH Web", version="1.0", dependencies=[Depends(cookie)])

    @app.post("/api/v1/bybit/connect", responses=errors)
    def connect(action: DshConnectAction, x_bybit_quant_oauth: Annotated[Literal["1"], Header()]) -> DshOAuthAttempt:
        """Begin, complete or cancel the managed OAuth interaction for the current Profile."""
        _shape_only()

    @app.get("/api/bybit-quant/oauth", responses=errors)
    def oauth_status(attempt: _Attempt | None = None) -> DshOAuthStatus | DshOAuthAttempt:
        """Read the managed connection or the current interaction stage."""
        _shape_only()

    @app.get("/api/v1/agents/status", responses=errors)
    def agents_status() -> DshAgentStatus:
        _shape_only()

    @app.get("/api/v1/decisions", responses=errors)
    def decisions(query: Annotated[DshDecisionQuery, Query()]) -> DshDecisionResponse:
        """Read the local simulated journal or an already sealed portfolio decision."""
        _shape_only()

    return app.openapi()
