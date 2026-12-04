"""Apply launcher-approved Testnet adjustments to one already bounded target."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from math import copysign
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from quant_data.model_evidence_store import ModelEvidenceStore
from quant_portfolio import TargetProposal, Transition, TransitionStep
from quant_strategies import MarketSnapshot
from sqlalchemy.exc import SQLAlchemyError

from .portfolio import selection_to_proposal
from .research_evaluation import Digest, OpaqueRef, TestnetSymbol
from .research_testnet_feedback import TestnetCohort, retained_testnet_declines
from .strategy_regime import MarketQuality
from .strategy_registry import StrategyRegistry
from .strategy_review import CandidateTiming
from .strategy_selector import SelectionCandidate, SelectionDecision, select_strategy

_HOUR_MS = 3_600_000
_BPS = 10_000
_MIN_CHANGE = 1e-12
_Revision = Annotated[int, Field(ge=1, le=2**31 - 1)]
_Clock = Annotated[int, Field(gt=0, le=2**53 - 1)]
_Multiplier = Annotated[int, Field(ge=0, le=_BPS)]
_Exposure = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]
type _Reason = Literal[
    "applied",
    "operator_selection",
    "no_baseline_increase",
    "feedback_unavailable",
    "feedback_stale",
    "no_qualified_decline",
    "parameter_variant_unavailable",
]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class AdjustmentApproval(_Contract):
    revision: _Revision
    evaluation_sha256: Digest


class StrategyAdjustmentRule(_Contract):
    symbol: TestnetSymbol
    strategy_id: OpaqueRef
    baseline: AdjustmentApproval
    parameter_variant: AdjustmentApproval | None = None
    schedule_sha256: Digest
    max_feedback_age_hours: Annotated[int, Field(ge=1, le=336)]
    increase_scale_bps: _Multiplier = _BPS

    @model_validator(mode="after")
    def require_adjustment(self) -> Self:
        variant = self.parameter_variant
        if variant is None and self.increase_scale_bps == _BPS:
            raise ValueError("strategy_adjustment_has_no_effect")
        if variant is not None and (
            variant.revision >= self.baseline.revision or variant.evaluation_sha256 == self.baseline.evaluation_sha256
        ):
            raise ValueError("strategy_adjustment_variant_scope_invalid")
        return self


class TestnetStrategyAdjustment(_Contract):
    reason: _Reason
    baseline: AdjustmentApproval
    parameter_variant: AdjustmentApproval | None = None
    baseline_target_exposure: _Exposure
    increase_scale_bps: _Multiplier
    schedule_sha256: Digest
    feedback_evidence_sha256: Digest | None = None
    prior_feedback_evidence_sha256: Digest | None = None
    feedback_end_ms: _Clock | None = None
    valid_until_ms: _Clock | None = None
    change_bps: Annotated[str, Field(pattern=r"^-[0-9]{1,100}(\.[0-9]{1,18})?$")] | None = None


@dataclass(frozen=True, slots=True)
class ReviewedParameterVariant:
    candidate: SelectionCandidate
    registry: StrategyRegistry
    timing: CandidateTiming
    exposure_fraction: float

    def proposal(
        self,
        symbol: str,
        market: MarketSnapshot,
        delayed: dict[CandidateTiming, MarketSnapshot],
        quality: MarketQuality,
        now_ms: int,
        minimum_confidence: float,
    ) -> TargetProposal | None:
        delayed_input = delayed.get(self.timing)
        if delayed_input is None or self.candidate.confidence < minimum_confidence:
            return None
        selection = select_strategy(
            market, (self.candidate,), self.registry, now_ms, market_for=lambda _: delayed_input, market_quality=quality
        )
        proposal = selection_to_proposal(symbol, selection)
        if proposal is None or proposal.target_exposure is None:
            return None
        return replace(proposal, target_exposure=proposal.target_exposure * self.exposure_fraction)


@dataclass(frozen=True, slots=True)
class BoundStrategyAdjustment:
    rule: StrategyAdjustmentRule
    variant: ReviewedParameterVariant | None


@dataclass(frozen=True, slots=True)
class AdjustmentFeedback:
    current_sha256: str
    previous_sha256: str
    end_ms: int
    recorded_at_ms: int
    declines: dict[TestnetCohort, Decimal]


class StrategyAdjustmentFeedback:
    """Read sealed reviews from the operator's configured research store."""

    def __init__(self, store: ModelEvidenceStore, session_id: str) -> None:
        self._store = store
        self._session_id = session_id

    def read(self, schedule_sha256: str, symbol: str) -> AdjustmentFeedback | None:
        try:
            rows = self._store.latest_scheduled_evidence(schedule_sha256)
            if len(rows) != 2:
                return None
            current, previous = rows
            declines = retained_testnet_declines(current, previous, self._session_id, symbol)
            if declines is not None:
                return AdjustmentFeedback(
                    current.run.evidence_sha256,
                    previous.run.evidence_sha256,
                    current.run.end_ms,
                    current.run.recorded_at_ms,
                    declines,
                )
        except (ValueError, TypeError, KeyError, SQLAlchemyError):
            pass  # An unavailable or invalid review cannot adjust an already approved baseline.
        return None


@dataclass(frozen=True, slots=True)
class ActiveStrategyAdjustments:
    rules: dict[tuple[str, str], BoundStrategyAdjustment]
    feedback: StrategyAdjustmentFeedback

    def read_for(self, symbols: tuple[str, ...]) -> dict[tuple[str, str], AdjustmentFeedback | None]:
        sources = {
            (rule.rule.symbol, rule.rule.schedule_sha256) for rule in self.rules.values() if rule.rule.symbol in symbols
        }
        return {(symbol, digest): self.feedback.read(digest, symbol) for symbol, digest in sorted(sources)}


@dataclass(frozen=True, slots=True)
class AdjustedStrategyTarget:
    transition: Transition
    audit: TestnetStrategyAdjustment
    selected_variant: TargetProposal | None = None


def adjust_strategy_target(
    approved: BoundStrategyAdjustment,
    baseline: Transition,
    selection: SelectionDecision,
    feedback: AdjustmentFeedback | None,
    *,
    pinned: bool,
    now_ms: int,
    evaluate_variant: Callable[[ReviewedParameterVariant], TargetProposal | None],
) -> AdjustedStrategyTarget:
    rule = approved.rule
    version, evaluation = selection.version, selection.evaluation_ref
    if (baseline.symbol, selection.strategy_id, evaluation, baseline.evidence_ref) != (
        rule.symbol,
        rule.strategy_id,
        f"sha256:{rule.baseline.evaluation_sha256}",
        evaluation,
    ):
        raise ValueError("strategy_adjustment_plan_scope_invalid")
    reason: _Reason
    change = None
    expiry = None
    variant = None
    if pinned:
        reason = "operator_selection"
    elif baseline.steps[0].phase != "increase":
        reason = "no_baseline_increase"
    elif feedback is None:
        reason = "feedback_unavailable"
    else:
        expiry = feedback.end_ms + rule.max_feedback_age_hours * _HOUR_MS
        if not feedback.end_ms <= feedback.recorded_at_ms <= now_ms < expiry:
            reason = "feedback_stale"
        else:
            key = (rule.strategy_id, version or "", evaluation or "", selection.regime.regime.value)
            change = feedback.declines.get(key)
            if change is None:
                reason = "no_qualified_decline"
            else:
                variant = None if approved.variant is None else evaluate_variant(approved.variant)
                reason = (
                    "parameter_variant_unavailable"
                    if approved.variant is not None and variant is None and rule.increase_scale_bps == _BPS
                    else "applied"
                )
    applied = reason == "applied"
    transition = _restrict(baseline, rule.increase_scale_bps, variant) if applied else baseline
    audit = TestnetStrategyAdjustment(
        reason=reason,
        baseline=rule.baseline,
        parameter_variant=rule.parameter_variant if variant is not None else None,
        baseline_target_exposure=baseline.target_exposure,
        increase_scale_bps=rule.increase_scale_bps if applied else _BPS,
        schedule_sha256=rule.schedule_sha256,
        feedback_evidence_sha256=None if feedback is None else feedback.current_sha256,
        prior_feedback_evidence_sha256=None if feedback is None else feedback.previous_sha256,
        feedback_end_ms=None if feedback is None else feedback.end_ms,
        valid_until_ms=expiry if applied else None,
        change_bps=None if change is None else format(change, ".18f").rstrip("0").rstrip("."),
    )
    return AdjustedStrategyTarget(transition, audit, variant)


def _restrict(baseline: Transition, scale: int, variant: TargetProposal | None) -> Transition:
    current, target = baseline.current_exposure, baseline.target_exposure
    growth = (abs(target) - abs(current)) * scale / _BPS
    if variant is not None and variant.target_exposure is not None:
        suggestion = variant.target_exposure
        permitted = max(0.0, abs(suggestion) - abs(current)) if target * suggestion > 0 else 0.0
        growth = min(growth, permitted)
    adjusted = copysign(min(abs(target), abs(current) + growth), target)
    delta = adjusted - current
    if abs(delta) <= _MIN_CHANGE:
        adjusted = current
        delta = 0.0
    return replace(
        baseline,
        target_exposure=adjusted,
        proposal_target_exposure=baseline.proposal_target_exposure if variant is None else variant.target_exposure,
        steps=(TransitionStep(adjusted, delta, "increase" if delta else "hold"),),
        reason=baseline.reason if delta else "hold",
        evidence_ref=baseline.evidence_ref if variant is None else variant.evidence_ref,
    )
