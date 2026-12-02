"""Project operator-pinned periodic evidence into a bounded research context."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat
from quant_data.model_evidence_store import ModelEvidenceStore, ScheduledReviewEvidence
from quant_execution.bybit_klines import HOUR_MS

from .bybit_operator_frame import parse_json_object, require_object
from .research_evaluation import Digest, TestnetSymbol
from .research_history import artifact_json
from .research_lab_model import _forecast
from .research_lab_models import ForecastMetrics
from .research_model_review import model_review_ready_at_ms
from .research_model_schedule import ModelScheduleSpec
from .research_strategy_models import StrategyRef
from .strategy_regime import Regime

MAX_REVIEW_SCHEDULES = 8
MAX_REVIEW_COHORTS = 6
_Clock = Annotated[int, Field(gt=0, le=2**53 - 1)]
_Counter = Annotated[int, Field(ge=0, le=2**31 - 1)]
_Decimal = Annotated[str, Field(pattern=r"^-?[0-9]{1,40}(\.[0-9]{1,18})?$")]
_Evaluation = Annotated[str, Field(pattern=r"^sha256:[a-f0-9]{64}$")]
type _Check = Literal["forecast_error", "native_return"]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class ScheduledResearchPin(_Contract):
    symbol: TestnetSymbol
    schedule_sha256: Digest


class ScheduledStrategyCohort(_Contract):
    strategy: StrategyRef
    evaluation_ref: _Evaluation
    opening_regime: Regime
    closed_positions: _Counter
    prior_closed_positions: _Counter
    net_return_bps: _Decimal | None
    prior_net_return_bps: _Decimal | None
    change_bps: _Decimal | None
    net_pnl_usdt: _Decimal
    fees_usdt: _Decimal
    funding_usdt: _Decimal
    worst_sampled_position_drawdown_usdt: _Decimal | None
    mean_position_entry_slippage_bps: _Decimal | None
    stability: Literal["insufficient_evidence", "deteriorating", "within_tolerance", "improving"]


class ScheduledFeedback(_Contract):
    start_ms: _Clock
    observations_sha256: Digest
    coverage: Literal["complete", "partial"]
    covered_ms: _Counter
    gap_count: _Counter
    unattributed_closures: _Counter
    total_cohorts: _Counter
    cohorts: Annotated[list[ScheduledStrategyCohort], Field(max_length=MAX_REVIEW_COHORTS)]


class ScheduledResearchReview(ScheduledResearchPin):
    evidence_sha256: Digest
    model_version_sha256: Digest
    window_end_ms: _Clock
    ready_at_ms: _Clock
    valid_until_ms: _Clock
    recorded_at_ms: _Clock
    state: Literal["within_tolerances", "degraded", "impaired"]
    forecast: ForecastMetrics
    training_mean_baseline: ForecastMetrics
    replay_net_return: FiniteFloat
    baseline_net_return: FiniteFloat
    replay_max_drawdown: FiniteFloat
    triggered_checks: Annotated[list[_Check], Field(max_length=2)]
    testnet_feedback: ScheduledFeedback | None


class ScheduledResearchReviews(_Contract):
    research_only: Literal[True] = True
    deployment_eligible: Literal[False] = False
    items: Annotated[list[ScheduledResearchReview], Field(max_length=MAX_REVIEW_SCHEDULES)]


def _feedback(raw: object) -> ScheduledFeedback | None:
    if raw is None:
        return None
    body = require_object(raw)
    coverage = require_object(body["coverage"])
    cohorts = body["cohorts"]
    if not isinstance(cohorts, list):
        raise TypeError("scheduled_research_cohorts_invalid")

    def rank(value: object) -> tuple[int, int]:
        row = require_object(value)
        count = row["closed_positions"]
        if type(count) is not int:
            raise ValueError("scheduled_research_count_invalid")
        return (0 if row["stability"] == "deteriorating" else 1, -count)

    projected = []
    for value in sorted(cohorts, key=rank)[:MAX_REVIEW_COHORTS]:
        row = require_object(value)
        # JSON input has string regimes. This boundary selects fields before schema validation.
        selected = {key: row[key] for key in ScheduledStrategyCohort.model_fields}
        projected.append(ScheduledStrategyCohort.model_validate_json(artifact_json(selected)))
    return ScheduledFeedback.model_validate(
        {
            "start_ms": body["start_ms"],
            "observations_sha256": body["observations_sha256"],
            "coverage": coverage["state"],
            "covered_ms": coverage["covered_ms"],
            "gap_count": coverage["gap_count"],
            "unattributed_closures": coverage["unattributed_closures"],
            "total_cohorts": len(cohorts),
            "cohorts": projected,
        }
    )


def _project(pin: ScheduledResearchPin, retained: ScheduledReviewEvidence) -> ScheduledResearchReview:
    raw = parse_json_object(retained.report_text.encode())
    if (
        raw.get("symbol") != pin.symbol
        or raw.get("source") != "bybit_testnet_public"
        or raw.get("purpose") != "research_frozen_model_review"
    ):
        raise ValueError("scheduled_research_report_scope_mismatch")
    policy = ModelScheduleSpec.model_validate_json(retained.schedule_json)
    forecast, baseline = _forecast(raw["metrics"]), _forecast(raw["training_mean_baseline"])
    rows = raw["predictions"]
    if not isinstance(rows, list) or not rows or len(rows) != forecast.samples or len(rows) != baseline.samples:
        raise ValueError("scheduled_research_sample_scope_mismatch")
    label_end = require_object(rows[-1])["label_end_ms"]
    run = retained.run
    if type(label_end) is not int or not 0 <= label_end - run.end_ms <= 11 * HOUR_MS or label_end % HOUR_MS:
        raise ValueError("scheduled_research_window_scope_mismatch")
    horizon = 1 + (label_end - run.end_ms) // HOUR_MS
    ready = model_review_ready_at_ms(run.end_ms, horizon)
    if run.recorded_at_ms < ready:
        raise ValueError("scheduled_research_publication_scope_mismatch")
    native = require_object(require_object(raw["native"])["metrics"])
    reference = require_object(require_object(raw["native_factor_baseline"])["metrics"])
    checks = require_object(raw["checks"])
    return ScheduledResearchReview.model_validate(
        {
            **pin.model_dump(),
            "evidence_sha256": run.evidence_sha256,
            "model_version_sha256": policy.model_version_sha256,
            "window_end_ms": run.end_ms,
            "ready_at_ms": ready,
            "valid_until_ms": ready + policy.cadence_hours * HOUR_MS,
            "recorded_at_ms": run.recorded_at_ms,
            "state": raw["state"],
            "forecast": forecast,
            "training_mean_baseline": baseline,
            "replay_net_return": native["net_return"],
            "baseline_net_return": reference["net_return"],
            "replay_max_drawdown": native["max_drawdown"],
            "triggered_checks": [
                key for key in ("forecast_error", "native_return") if require_object(checks[key])["triggered"] is True
            ],
            "testnet_feedback": _feedback(raw.get("testnet_feedback")),
        }
    )


def read_scheduled_research(
    store: ModelEvidenceStore, pins: tuple[ScheduledResearchPin, ...]
) -> ScheduledResearchReviews:
    items = []
    for pin in pins:
        rows = store.latest_scheduled_evidence(pin.schedule_sha256, limit=1)
        if rows:
            items.append(_project(pin, rows[0]))
    return ScheduledResearchReviews(items=items)
