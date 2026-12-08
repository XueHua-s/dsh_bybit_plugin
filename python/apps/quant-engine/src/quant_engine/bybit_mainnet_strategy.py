"""Strict wire contracts for bounded Mainnet strategy proposals."""

from typing import Annotated, Literal

from pydantic import Field
from quant_data.commands import CommandRecord
from quant_data.mainnet_authorization_contracts import MainnetActivationReceipt
from quant_data.mainnet_strategy_store import MainnetStrategyRequest

from .paper_api_models import Opaque, PaperModel

DecimalText = Annotated[str, Field(pattern=r"^[0-9]{1,19}(\.[0-9]{1,18})?$", max_length=38)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$", max_length=64)]
Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9]{1,24}USDT$", max_length=28)]

Exposure = Annotated[str, Field(pattern=r"^-?(0|0\.[0-9]{1,18}|1(?:\.0{1,18})?)$", max_length=20)]
StrategyId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$", max_length=64)]
Version = Annotated[
    str, Field(pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?$", max_length=64)
]
MainnetStrategyOutcome = Literal[
    "queued",
    "evaluating",
    "refused",
    "risk_rejected",
    "handed_off",
    "uncertain",
    "reconciliation_pending",
    "existing",
]


class MainnetStrategyRequestInput(PaperModel):
    environment: Literal["mainnet"]
    session_id: Opaque
    request_id: Opaque
    cycle_id: Opaque
    grant_digest: Digest
    symbol: Symbol
    strategy_id: StrategyId
    strategy_version: Version
    evidence_digest: Digest
    target_exposure: Exposure
    generation: Annotated[int, Field(ge=0, le=2**53 - 1)]
    reconciliation_revision: Annotated[int, Field(ge=0, le=2**53 - 1)]


class MainnetStrategyLeg(PaperModel):
    native_request_id: Opaque
    command_id: Opaque | None
    command_state: str | None
    filled_quantity: DecimalText | None


class MainnetStrategyReceipt(PaperModel):
    environment: Literal["mainnet"] = "mainnet"
    session_id: Opaque
    request_id: Opaque
    cycle_id: Opaque
    strategy_id: StrategyId
    strategy_version: Version
    target_exposure: Exposure
    proposal_revision: Annotated[int, Field(ge=0, le=2**53 - 1)] | None = None
    bound_revision: Annotated[int, Field(ge=0, le=2**53 - 1)] | None = None
    dispatch_revision: Annotated[int, Field(ge=0, le=2**53 - 1)] | None = None
    outcome: MainnetStrategyOutcome
    reason: Opaque | None
    leg: MainnetStrategyLeg


class MainnetStrategyChoice(PaperModel):
    symbol: Symbol
    strategy_id: StrategyId
    strategy_version: Version
    evidence_digest: Digest


class MainnetStrategyPlan(PaperModel):
    environment: Literal["mainnet"] = "mainnet"
    session_id: Opaque
    generation: Annotated[int, Field(ge=0, le=2**53 - 1)]
    reconciliation_revision: Annotated[int, Field(ge=0, le=2**53 - 1)]
    grant_active: bool
    grant_digest: Digest | None
    choices: list[MainnetStrategyChoice]


def project_strategy_receipt(
    session_id: str,
    row: MainnetStrategyRequest,
    record: CommandRecord | None,
    generation: int,
    grant: MainnetActivationReceipt | None,
    now_ns: int,
) -> MainnetStrategyReceipt:
    leg = MainnetStrategyLeg(
        native_request_id=row.native_request_id,
        command_id=None if record is None else record.id,
        command_state=None if record is None else record.state.value,
        filled_quantity=None if record is None else format(record.cumulative_filled, "f"),
    )
    outcome, reason = row.outcome, row.reason
    if outcome in {"queued", "evaluating"} and record is not None:
        outcome, reason = "reconciliation_pending", "mainnet_receipt_recovered"
    elif outcome in {"queued", "evaluating"} and (
        generation != row.generation
        or now_ns >= row.expires_at_ns
        or grant is None
        or row.grant_id != str(grant.sequence)
    ):
        outcome, reason = "refused", "mainnet_strategy_grant_inactive"
    return MainnetStrategyReceipt(
        session_id=session_id,
        request_id=row.request_id,
        cycle_id=row.cycle_id,
        strategy_id=row.strategy_id,
        strategy_version=row.strategy_version,
        target_exposure=format(row.target_exposure, "f"),
        proposal_revision=row.proposal_revision if row.proposal_revision is not None else row.reconciliation_revision,
        bound_revision=row.reconciliation_revision,
        dispatch_revision=row.dispatch_revision,
        outcome=outcome,  # type: ignore[arg-type] -- stored states are checked on write.
        reason=reason,
        leg=leg,
    )
