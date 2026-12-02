"""Immutable strategy review documents shared by the operator and Testnet owner."""

from decimal import Decimal
from importlib.metadata import version
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from quant_data.research_ledger import StrategyApproval

from .research_candidate_validation import frozen_candidate_settings
from .research_evaluation import (
    Digest,
    EvaluationReport,
    ReviewedStrategy,
    ReviewRegimes,
    TestnetSymbol,
    defaults_digest,
)
from .research_lab_models import CandidateSummary, CandidateValidationSummary
from .strategy_selector import MAX_EVALUATION_AGE_MS, MIN_OOS_SAMPLE_COUNT

Confidence = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
_Time = Annotated[int, Field(gt=0, le=2**53 - 1)]


class _ReviewModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class CandidateTiming(_ReviewModel):
    delay_hours: Annotated[int, Field(ge=1, le=24)]
    funding_interval_hours: Annotated[int, Field(ge=1, le=24)]

    def __hash__(self) -> int:
        return hash((self.delay_hours, self.funding_interval_hours))


class CandidateIsolation(_ReviewModel):
    runtime_sha256: Digest
    replay_bytes_sha256: Digest
    network_disabled: Literal[True]
    credential_free: Literal[True]


class CandidatePaperProof(_ReviewModel):
    candidate_paper_sha256: Digest
    paper_evidence_sha256: Digest
    source_candidate_sha256: Digest
    candidate_validation_sha256: Digest
    symbol: TestnetSymbol
    session_id: str
    start_ms: _Time
    end_ms: _Time
    simulated_filled_orders: Annotated[int, Field(ge=1, le=60)]


class CandidateReview(_ReviewModel):
    format_version: Literal[2] = 2
    candidate: CandidateSummary
    validation: CandidateValidationSummary
    paper: CandidatePaperProof
    isolation: CandidateIsolation
    timing: CandidateTiming
    exposure_fraction: Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)]
    expected_cost_bps: Annotated[float, Field(ge=0, le=10_000, allow_inf_nan=False)]
    confidence: Confidence
    regimes: ReviewRegimes

    @property
    def symbol(self) -> str:
        return self.candidate.dataset.symbol

    @property
    def strategy_id(self) -> str:
        return self.candidate.base_strategy.strategy_id

    def settings(self) -> dict[str, int | float]:
        return frozen_candidate_settings(self.candidate)

    def require_testnet_eligible(self, now_ms: int) -> None:
        candidate, validation, paper = self.candidate, self.validation, self.paper
        windows = validation.windows
        if (
            candidate.base_strategy != validation.strategy
            or candidate.implementation_sha256 != validation.implementation_sha256
            or len({candidate.dataset.symbol, validation.dataset.symbol, paper.symbol}) != 1
            or validation.discovery_archive_end_ms != candidate.dataset.last_close_ms
            or validation.dataset.first_bar_ms < candidate.dataset.last_close_ms
            or validation.candidate_report_sha256 != paper.source_candidate_sha256
            or validation.engine_version != version("nautilus_trader")
            or not validation.dataset.last_close_ms <= paper.start_ms < paper.end_ms <= now_ms
            or now_ms - paper.end_ms > MAX_EVALUATION_AGE_MS
            or not windows[1].phase == "out_of_sample"
            or windows[1].samples < MIN_OOS_SAMPLE_COUNT
            or windows[-1].phase != "native"
            or windows[-1].candidate.filled_orders == 0
            or any(window.candidate.ready_samples != window.samples or window.candidate.impaired for window in windows)
            or len(set(self.regimes)) != len(self.regimes)
        ):
            raise ValueError("candidate_review_evidence_not_qualified")
        self.settings()
        economics = validation.economics
        if economics is None:
            raise ValueError("strategy_economics_missing")
        if not 0 <= now_ms - economics.windows[1].end_ms <= MAX_EVALUATION_AGE_MS:
            raise ValueError("strategy_economics_stale")
        if (
            (economics.symbol, economics.data_sha256, economics.cost_model_sha256)
            != (self.symbol, validation.dataset.data_sha256, validation.dataset.cost_model_sha256)
            or Decimal(economics.exposure_fraction) != Decimal(str(self.exposure_fraction))
            or len(economics.windows) != len(windows)
        ):
            raise ValueError("strategy_economics_receipt_mismatch")
        for row, window in zip(economics.windows, windows, strict=True):
            if (row.phase, row.start_ms, row.end_ms, row.samples, row.strategy, row.installed_default) != (
                window.phase,
                window.start_ms,
                window.end_ms,
                window.samples,
                window.candidate,
                window.baseline,
            ):
                raise ValueError("strategy_economics_receipt_mismatch")
        economics.require_eligible(changed=True)

    def roster_entry(self, approval: StrategyApproval) -> ReviewedStrategy:
        oos = self.validation.windows[1]
        return ReviewedStrategy(
            symbol=self.symbol,
            strategy_id=self.strategy_id,
            version=self.candidate.base_strategy.version,
            approval_ref=approval.review_ref,
            defaults_sha256=defaults_digest(self.strategy_id),
            evaluation_sha256=approval.evaluation_digest,
            evaluated_at_ms=self.paper.end_ms,
            oos_score=max(-100, min(100, oos.candidate.annualized_hourly_sharpe or 0)),
            confidence=self.confidence,
            expected_cost_bps=self.expected_cost_bps,
            out_of_sample_samples=oos.samples,
            regimes=self.regimes,
            candidate_sha256=self.paper.source_candidate_sha256,
        )


def read_strategy_review(document: str) -> EvaluationReport | CandidateReview:
    return TypeAdapter(EvaluationReport | CandidateReview).validate_json(document)
