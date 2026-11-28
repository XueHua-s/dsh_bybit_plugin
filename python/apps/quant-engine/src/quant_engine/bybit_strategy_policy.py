"""Install a host-attested Testnet strategy roster without importing external code."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from quant_data.research_ledger import ResearchLedger, ResearchScope
from quant_execution.bybit_klines import WINDOW
from quant_portfolio import PortfolioPolicy
from quant_strategies import MarketSnapshot
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA
from quant_strategies.metadata import LifecycleStatus, Market, ValidationStatus

from .bybit_operator_frame import parse_testnet_frame
from .research_evaluation import ReviewedStrategy, defaults_digest
from .strategy_registry import StrategyRegistry
from .strategy_review import CandidateReview, CandidateTiming, read_strategy_review
from .strategy_selector import Regime, SelectionCandidate, SelectionDecision, select_strategy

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
            definition = self._metadata[(item.strategy_id, item.version)]
            review = approved_candidates.get((item.symbol, item.strategy_id, item.version))
            if item.candidate_sha256 is not None and review is None:
                continue
            configuration = DEFAULT_CONFIGS[item.strategy_id] if review is None else review.settings()
            registry = registries.setdefault(item.symbol, StrategyRegistry())
            approved = replace(
                definition,
                current_status=LifecycleStatus.APPROVED,
                validation_status=ValidationStatus.PAPER_PASSED,
                approval_ref=item.approval_ref,
            )
            registry.register(approved, configuration)
            candidates.setdefault(item.symbol, []).append(
                SelectionCandidate(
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
            )
        return {
            symbol: _SelectionInputs(registries[symbol], tuple(candidates[symbol])) for symbol in sorted(candidates)
        }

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
            approval = ledger.approval(scope, item.symbol, item.strategy_id)
            if approval is None or approval.evaluation_digest != item.evaluation_sha256:
                raise ValueError("strategy_approval_unavailable")
            report = read_strategy_review(ledger.evaluation(approval.evaluation_digest))
            report.require_testnet_eligible(now_ms)
            if item != report.roster_entry(approval):
                raise ValueError("strategy_approval_roster_mismatch")
            if isinstance(report, CandidateReview):
                approved_candidates[(item.symbol, item.strategy_id, item.version)] = report
        self._selection = self._install(approved_candidates)
        self._candidates = approved_candidates

    def limits(self, now_ms: int) -> PortfolioPolicy:
        return replace(self._limits, now_ms=now_ms)

    def timings(self, symbol: str) -> tuple[CandidateTiming, ...]:
        values = {review.timing for key, review in self._candidates.items() if key[0] == symbol}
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
    ) -> SelectionDecision:
        inputs = self._selection[symbol]

        def market_for(candidate: SelectionCandidate) -> MarketSnapshot:
            review = self._candidates.get((symbol, candidate.strategy_id, candidate.version))
            if review is None:
                return snapshot
            if delayed is None or review.timing not in delayed:
                raise ValueError("candidate_signal_evidence_unavailable")
            return delayed[review.timing]

        decision = select_strategy(snapshot, inputs.candidates, inputs.registry, now_ms, market_for=market_for)
        if decision.signal is None or decision.strategy_id is None or decision.version is None:
            return decision
        review = self._candidates.get((symbol, decision.strategy_id, decision.version))
        if review is None:
            return decision
        return replace(
            decision,
            signal=replace(decision.signal, target_exposure=decision.signal.target_exposure * review.exposure_fraction),
        )
