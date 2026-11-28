"""Model-facing research requests and the projections allowed out of the lab."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .research_evaluation import Digest, OpaqueRef
from .research_model_review import FrozenReviewSpec
from .research_strategy_models import StrategyDataset, StrategyMetric, StrategyRef

type FactorName = Literal["ROC5", "MA5", "STD5", "RSV5", "SUMP5"]
type ReportKind = Literal[
    "factor", "strategy_candidate", "strategy_candidate_validation", "model_evaluation", "registered_model_evidence"
]
_Count = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Number = Annotated[float, Field(allow_inf_nan=False)]
_DecimalText = Annotated[str, Field(pattern=r"^-?[0-9]{1,28}(?:\.[0-9]{1,36})?$")]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class FactorRequest(_Contract):
    dataset_version: OpaqueRef
    factor: FactorName
    horizon_hours: Annotated[int, Field(ge=1, le=12)]


class CandidateParameter(_Contract):
    name: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
    value: int | _Number


class CandidateRequest(_Contract):
    dataset_version: OpaqueRef
    factor_report_sha256: Digest
    strategy: StrategyRef
    expected_relationship: Literal["positive", "negative"]
    parameters: Annotated[list[CandidateParameter], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len({row.name for row in self.parameters}) != len(self.parameters):
            raise ValueError("duplicate_candidate_parameter")
        return self


class ModelEvaluationRequest(_Contract):
    dataset_version: OpaqueRef
    version_sha256: Digest
    training_evidence_sha256: Digest
    review: FrozenReviewSpec


class CandidateValidationRequest(_Contract):
    candidate_report_sha256: Digest
    dataset_version: OpaqueRef


class FactorWindow(_Contract):
    phase: Literal["backtest", "out_of_sample", "walk_forward"]
    start_ms: _Count
    end_ms: _Count
    earliest_cutoff_ms: _Count | None
    latest_cutoff_ms: _Count | None
    latest_label_ms: _Count | None
    samples: _Count
    sample_sha256: Digest
    status: Literal["observed", "constant_series", "insufficient_samples"]
    pearson_ic: Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)] | None
    mean_factor: _Number | None
    mean_return_bps: _Number | None


class FactorSummary(_Contract):
    kind: Literal["factor"]
    dataset: StrategyDataset
    factor: FactorName
    feature_code_sha256: Digest
    observation_delay_hours: _Count
    horizon_hours: _Count
    factor_source: str
    label: Literal["future_open_to_open_return_bps"]
    windows: Annotated[list[FactorWindow], Field(min_length=4, max_length=18)]


class CandidateValue(_Contract):
    name: str
    value: _Number


class CandidateSummary(_Contract):
    kind: Literal["strategy_candidate"]
    dataset: StrategyDataset
    factor_report_sha256: Digest
    evidence_last_label_ms: _Count
    expected_relationship: Literal["positive", "negative"]
    base_strategy: StrategyRef
    implementation_sha256: Digest
    source_repository: str
    source_commit: str | None
    license: str
    configuration: list[CandidateValue]
    status: Literal["awaiting_independent_validation"]
    required_validation: list[Literal["isolation", "backtest", "out_of_sample", "walk_forward", "paper", "review"]]


class CandidateRecord(_Contract):
    report_sha256: Digest
    created_at_ms: _Count
    summary: CandidateSummary


class StrategyCandidateList(_Contract):
    items: Annotated[list[CandidateRecord], Field(max_length=12)]


class CandidateMeasurement(_Contract):
    ready_samples: _Count
    filled_orders: _Count
    net_return: _Number
    max_drawdown: _Number
    annualized_hourly_sharpe: _Number | None
    impaired: bool
    trace_sha256: Digest


class CandidateValidationWindow(_Contract):
    phase: Literal["backtest", "out_of_sample", "walk_forward", "native"]
    start_ms: _Count
    end_ms: _Count
    samples: _Count
    candidate: CandidateMeasurement
    baseline: CandidateMeasurement


class CandidateValidationSummary(_Contract):
    kind: Literal["strategy_candidate_validation"]
    candidate_report_sha256: Digest
    discovery_archive_end_ms: _Count
    dataset: StrategyDataset
    strategy: StrategyRef
    implementation_sha256: Digest
    engine: Literal["nautilus_trader"]
    engine_version: str
    windows: Annotated[list[CandidateValidationWindow], Field(min_length=5, max_length=19)]


class ForecastMetrics(_Contract):
    samples: _Count
    mse_bps2: _DecimalText
    mae_bps: _DecimalText


class ModelCheck(_Contract):
    name: Literal["forecast_error", "native_return"]
    prior_gap_bps: _DecimalText
    current_gap_bps: _DecimalText
    gap_increase_bps: _DecimalText
    triggered: bool


class ModelEvaluationSummary(_Contract):
    kind: Literal["model_evaluation"]
    dataset: StrategyDataset
    version_sha256: Digest
    training_evidence_sha256: Digest
    native_artifact_sha256: Digest
    review_code_sha256: Digest
    review: FrozenReviewSpec
    last_original_label_ms: _Count
    first_signal_cutoff_ms: _Count
    evaluation_start_ms: _Count
    evaluation_end_ms: _Count
    last_label_end_ms: _Count
    state: Literal["within_tolerances", "degraded", "impaired"]
    forecast: ForecastMetrics
    training_mean_baseline: ForecastMetrics
    native_trace_sha256: Digest
    native_baseline_trace_sha256: Digest
    native: list[StrategyMetric]
    native_baseline: list[StrategyMetric]
    checks: list[ModelCheck]


class RegisteredEvidenceSummary(_Contract):
    kind: Literal["registered_model_evidence"]
    version_sha256: Digest
    evidence_kind: Literal["purged_model", "cpcv", "frozen_review", "model_paper"]
    artifact_sha256: Digest
    report_bytes_sha256: Digest


class LabReport(_Contract):
    report_sha256: Digest
    created_at_ms: _Count
    research_only: Literal[True]
    deployment_eligible: Literal[False]
    summary: (
        FactorSummary
        | CandidateSummary
        | CandidateValidationSummary
        | ModelEvaluationSummary
        | RegisteredEvidenceSummary
    )
