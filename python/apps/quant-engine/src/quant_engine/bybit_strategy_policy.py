"""Install a host-attested Testnet strategy roster without importing external code."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from quant_data.model_evidence_store import ModelEvidenceStore
from quant_data.native_strategy_activation import StrategyFocus
from quant_data.research_ledger import ResearchLedger, ResearchScope
from quant_execution.bybit_klines import WINDOW
from quant_portfolio import PortfolioPolicy
from quant_strategies import MarketSnapshot
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA
from quant_strategies.metadata import LifecycleStatus, Market, ValidationStatus

from .bybit_operator_frame import parse_testnet_frame
from .bybit_strategy_adjustment import (
    ActiveStrategyAdjustments,
    BoundStrategyAdjustment,
    ReviewedParameterVariant,
    StrategyAdjustmentFeedback,
    StrategyAdjustmentRule,
)
from .research_evaluation import EvaluationReport, ReviewedStrategy, defaults_digest
from .strategy_regime import MarketQuality, Regime
from .strategy_registry import StrategyRegistry
from .strategy_review import CandidateReview, CandidateTiming, read_strategy_review
from .strategy_selector import SelectionCandidate, SelectionDecision, SelectionState, select_strategy

_Fraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class _Roster(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    format_version: Annotated[int, Field(ge=1, le=1)]
    max_gross_exposure: _Fraction
    max_single_exposure: _Fraction
    minimum_confidence: _Fraction
    max_turnover: _Fraction
    strategies: Annotated[list[ReviewedStrategy], Field(min_length=1, max_length=32)]


@dataclass(frozen=True, slots=True)
class _SelectionInputs:
    registry: StrategyRegistry
    candidates: tuple[SelectionCandidate, ...]


class TestnetStrategyPolicy:
    """Own the reviewed versions and target limits for one native owner lifetime."""

    def __init__(self, roster: _Roster, native_symbols: tuple[str, ...]) -> None:
        self._reviews = tuple(roster.strategies)
        self._limits = PortfolioPolicy(
            roster.max_gross_exposure, roster.max_single_exposure, roster.minimum_confidence, roster.max_turnover, 1
        )
        metadata = {(item.strategy_id, item.version): item for item in STRATEGY_METADATA}
        for item in roster.strategies:
            definition = metadata.get((item.strategy_id, item.version))
            if (
                item.symbol not in native_symbols
                or definition is None
                or Market.LINEAR not in definition.supported_markets
                or "1h" not in definition.timeframes
                or definition.warmup_period > WINDOW
                or not ({"ALL", item.symbol} & set(definition.supported_instruments))
                or item.approval_ref.startswith("fixture-")
            ):
                raise ValueError("strategy_roster_scope_invalid")
            if defaults_digest(item.strategy_id) != item.defaults_sha256:
                raise ValueError("strategy_roster_configuration_mismatch")
        if len({(item.symbol, item.strategy_id, item.version) for item in self._reviews}) != len(self._reviews):
            raise ValueError("strategy_roster_scope_invalid")
        self._metadata = metadata
        self._candidates: dict[tuple[str, str, str], CandidateReview] = {}
        self._selection = self._install(self._candidates)

    def _install(self, approved_candidates: dict[tuple[str, str, str], CandidateReview]) -> dict[str, _SelectionInputs]:
        registries: dict[str, StrategyRegistry] = {}
        candidates: dict[str, list[SelectionCandidate]] = {}
        for item in self._reviews:
            review = approved_candidates.get((item.symbol, item.strategy_id, item.version))
            if item.candidate_sha256 is not None and review is None:
                continue
            registry = registries.setdefault(item.symbol, StrategyRegistry())
            candidates.setdefault(item.symbol, []).append(self._register(registry, item, review))
        return {
            symbol: _SelectionInputs(registries[symbol], tuple(candidates[symbol])) for symbol in sorted(candidates)
        }

    def _register(
        self, registry: StrategyRegistry, item: ReviewedStrategy, review: CandidateReview | None
    ) -> SelectionCandidate:
        definition = self._metadata[(item.strategy_id, item.version)]
        configuration = DEFAULT_CONFIGS[item.strategy_id] if review is None else review.settings()
        approved = replace(
            definition,
            current_status=LifecycleStatus.APPROVED,
            validation_status=ValidationStatus.PAPER_PASSED,
            approval_ref=item.approval_ref,
        )
        registry.register(approved, configuration)
        return SelectionCandidate(
            item.strategy_id,
            item.version,
            item.oos_score,
            item.confidence,
            item.expected_cost_bps,
            f"sha256:{item.evaluation_sha256}",
            item.evaluated_at_ms,
            item.out_of_sample_samples,
            tuple(Regime(regime) for regime in item.regimes),
        )

    @classmethod
    def from_launcher(
        cls, frame: bytes, *, session_id: str, account_ref: str, profile_ref: str, native_symbols: tuple[str, ...]
    ) -> "TestnetStrategyPolicy":
        data = parse_testnet_frame(
            frame, set(_Roster.model_fields), session_id=session_id, account_ref=account_ref, profile_ref=profile_ref
        )
        return cls(_Roster.model_validate(data), native_symbols)

    @property
    def symbols(self) -> tuple[str, ...]:
        return tuple(sorted({item.symbol for item in self._reviews}))

    @property
    def has_candidates(self) -> bool:
        return any(item.candidate_sha256 is not None for item in self._reviews)

    def authorized_versions(self, symbols: tuple[str, ...]) -> tuple[tuple[str, str, str], ...]:
        return tuple(
            sorted((row.symbol, row.strategy_id, row.version) for row in self._reviews if row.symbol in symbols)
        )

    def require_execution_approvals(
        self, ledger: ResearchLedger, scope: ResearchScope, granted_symbols: tuple[str, ...], now_ms: int
    ) -> None:
        approved_candidates: dict[tuple[str, str, str], CandidateReview] = {}
        for item in self._reviews:
            if item.symbol not in granted_symbols and item.candidate_sha256 is None:
                continue
            report = self._approved_review(ledger, scope, item, now_ms)
            if isinstance(report, CandidateReview):
                approved_candidates[(item.symbol, item.strategy_id, item.version)] = report
        self._selection = self._install(approved_candidates)
        self._candidates = approved_candidates

    @staticmethod
    def _approved_review(
        ledger: ResearchLedger, scope: ResearchScope, item: ReviewedStrategy, now_ms: int
    ) -> EvaluationReport | CandidateReview:
        approval = ledger.approval(scope, item.symbol, item.strategy_id)
        if approval is None or approval.evaluation_digest != item.evaluation_sha256:
            raise ValueError("strategy_approval_unavailable")
        report = read_strategy_review(ledger.evaluation(approval.evaluation_digest))
        report.require_testnet_eligible(now_ms)
        if item != report.roster_entry(approval):
            raise ValueError("strategy_approval_roster_mismatch")
        return report

    def bind_adjustments(
        self,
        rules: tuple[StrategyAdjustmentRule, ...],
        ledger: ResearchLedger,
        scope: ResearchScope,
        feedback_store: ModelEvidenceStore,
        now_ms: int,
    ) -> ActiveStrategyAdjustments:
        """Bind every explicitly permitted configuration to its underlying review."""
        reviews = {(item.symbol, item.strategy_id, item.evaluation_sha256): item for item in self._reviews}
        bound: dict[tuple[str, str], BoundStrategyAdjustment] = {}
        for rule in rules:
            key = (rule.symbol, rule.strategy_id)
            baseline = reviews.get((*key, rule.baseline.evaluation_sha256))
            approval = ledger.approval(scope, *key)
            if (
                key in bound
                or baseline is None
                or approval is None
                or (approval.revision, approval.evaluation_digest)
                != (rule.baseline.revision, rule.baseline.evaluation_sha256)
                or baseline.evaluation_sha256 != approval.evaluation_digest
            ):
                raise ValueError("strategy_adjustment_baseline_unapproved")
            variant = (
                None if rule.parameter_variant is None else self._bind_variant(rule, baseline, ledger, scope, now_ms)
            )
            bound[key] = BoundStrategyAdjustment(rule, variant)
        return ActiveStrategyAdjustments(bound, StrategyAdjustmentFeedback(feedback_store, scope.session_id))

    def _bind_variant(
        self,
        rule: StrategyAdjustmentRule,
        baseline: ReviewedStrategy,
        ledger: ResearchLedger,
        scope: ResearchScope,
        now_ms: int,
    ) -> ReviewedParameterVariant:
        pin = rule.parameter_variant
        assert pin is not None
        approved = ledger.approval(scope, rule.symbol, rule.strategy_id, revision=pin.revision)
        if (
            approved is None
            or approved.evaluation_digest != pin.evaluation_sha256
            or approved.review_ref.startswith("fixture-")
        ):
            raise ValueError("strategy_adjustment_variant_unapproved")
        review = read_strategy_review(ledger.evaluation(approved.evaluation_digest))
        base = self._candidates.get((baseline.symbol, baseline.strategy_id, baseline.version))
        if (
            not isinstance(review, CandidateReview)
            or base is None
            or (
                (review.symbol, review.strategy_id, review.candidate.base_strategy.version, review.timing)
                != (baseline.symbol, baseline.strategy_id, baseline.version, base.timing)
            )
        ):
            raise ValueError("strategy_adjustment_variant_scope_invalid")
        review.require_testnet_eligible(now_ms)
        registry = StrategyRegistry()
        candidate = self._register(registry, review.roster_entry(approved), review)
        return ReviewedParameterVariant(candidate, registry, review.timing, review.exposure_fraction)

    def require_activation(
        self, ledger: ResearchLedger, scope: ResearchScope, symbol: str, focus: StrategyFocus | None, now_ms: int
    ) -> None:
        approved = [
            item
            for item in self._reviews
            if item.symbol == symbol
            and (focus is None or focus == StrategyFocus(item.strategy_id, item.version, item.evaluation_sha256))
        ]
        if not approved:
            raise ValueError("strategy_activation_unapproved")
        for item in approved:
            self._approved_review(ledger, scope, item, now_ms)

    def limits(self, now_ms: int) -> PortfolioPolicy:
        return replace(self._limits, now_ms=now_ms)

    def timings(self, symbol: str, focus: StrategyFocus | None = None) -> tuple[CandidateTiming, ...]:
        values = {
            review.timing
            for key, review in self._candidates.items()
            if key[0] == symbol and (focus is None or key[1:] == (focus.strategy_id, focus.version))
        }
        return tuple(sorted(values, key=lambda item: (item.delay_hours, item.funding_interval_hours)))

    def selected_timing(self, symbol: str, decision: SelectionDecision) -> CandidateTiming | None:
        if decision.strategy_id is None or decision.version is None:
            return None
        review = self._candidates.get((symbol, decision.strategy_id, decision.version))
        return None if review is None else review.timing

    def select(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        now_ms: int,
        delayed: Mapping[CandidateTiming, MarketSnapshot] | None = None,
        *,
        focus: StrategyFocus | None = None,
        previous: SelectionState | None = None,
        market_quality: MarketQuality | None = None,
    ) -> SelectionDecision:
        inputs = self._selection[symbol]

        def market_for(candidate: SelectionCandidate) -> MarketSnapshot:
            review = self._candidates.get((symbol, candidate.strategy_id, candidate.version))
            if review is None:
                return snapshot
            if delayed is None or review.timing not in delayed:
                raise ValueError("candidate_signal_evidence_unavailable")
            return delayed[review.timing]

        candidates = tuple(
            candidate
            for candidate in inputs.candidates
            if candidate.confidence >= self._limits.minimum_confidence
            and (
                focus is None
                or (candidate.strategy_id, candidate.version, candidate.evaluation_ref)
                == (focus.strategy_id, focus.version, f"sha256:{focus.evaluation_digest}")
            )
        )
        decision = select_strategy(
            snapshot,
            candidates,
            inputs.registry,
            now_ms,
            previous=previous,
            market_for=market_for,
            market_quality=market_quality,
        )
        if decision.signal is None or decision.strategy_id is None or decision.version is None:
            return decision
        review = self._candidates.get((symbol, decision.strategy_id, decision.version))
        if review is None:
            return decision
        return replace(
            decision,
            signal=replace(decision.signal, target_exposure=decision.signal.target_exposure * review.exposure_fraction),
        )
