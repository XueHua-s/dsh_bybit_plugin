"""Resume public Testnet model reviews from the last committed UTC window."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict
from threading import Event
from time import time_ns
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from quant_data.model_evidence_store import ModelEvidenceStore, ScheduledReviewRun
from quant_data.postgres_owner import PostgresOwner
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.bybit_paper_market import BybitPaperMarket
from quant_execution.bybit_preflight import ProviderUnavailable

from .bybit_operator_frame import parse_json_object, require_object
from .research_evaluation import Digest
from .research_history import HistoricalInput, artifact_digest, market_input_digests
from .research_model_experiment import advance_model_experiment, experiment_status
from .research_model_review import (
    FrozenReviewSpec,
    model_review_ready_at_ms,
    original_model_review,
    review_model,
    review_runtime_matches,
)
from .research_model_schedule_status import WATCH_POLL_SECONDS, ScheduleWorkerPhase
from .research_testnet_feedback import (
    TestnetFeedbackPolicy,
    TestnetFeedbackRead,
    attach_testnet_feedback,
    collect_testnet_feedback,
    testnet_feedback_status,
)
from .testnet_position_contract import TestnetStrategyPerformance

_NS_PER_MS = 1_000_000
_RETRY_SECONDS = 15
type _State = Literal["waiting", "ready", "completed", "retry", "stopped"]
type _ReportProgress = Callable[[ScheduleWorkerPhase, int, int], None]


def _ignore_progress(_phase: ScheduleWorkerPhase, _end_ms: int, _ready_at_ms: int) -> None:
    return None


class ModelScheduleSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    format_version: Literal[1]
    model_version_sha256: Digest
    training_evidence_sha256: Digest
    first_end_ms: Annotated[int, Field(gt=0, le=2**53 - 1, multiple_of=HOUR_MS)]
    cadence_hours: Annotated[int, Field(ge=1, le=168)]
    forecast_gap_increase_bps: Annotated[int, Field(ge=1, le=10_000)]
    native_gap_increase_bps: Annotated[int, Field(ge=1, le=10_000)]
    run_candidate_experiments: bool = False
    testnet_feedback: TestnetFeedbackPolicy | None = None

    @field_validator("format_version", mode="before")
    @classmethod
    def integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("scheduled_model_version_invalid")
        return value

    @model_validator(mode="after")
    def feedback_window(self) -> Self:
        if self.testnet_feedback is not None and self.first_end_ms <= self.cadence_hours * HOUR_MS:
            raise ValueError("scheduled_testnet_feedback_window_invalid")
        return self

    def document(self) -> dict[str, object]:
        return self.model_dump(mode="json", exclude_defaults=True)

    def digest(self) -> str:
        return artifact_digest(self.document())


class ModelReviewSchedule:
    """Own the timing, immutable inputs and execution of one review policy."""

    def __init__(
        self,
        spec: ModelScheduleSpec,
        store: ModelEvidenceStore,
        *,
        ownership: PostgresOwner | None = None,
        read_testnet_feedback: TestnetFeedbackRead | None = None,
    ) -> None:
        self._spec = spec
        self._schedule = spec.digest()
        self._store = store
        self._ownership = ownership
        self._read_testnet_feedback = read_testnet_feedback
        self._version = store.version(spec.model_version_sha256)
        self._training = store.evidence(spec.training_evidence_sha256)
        self._original = original_model_review(self._version, self._training)
        self._manifest = require_object(self._version["manifest"])
        self._runtime_compatible = review_runtime_matches(self._manifest)
        if self._original.prior["source"] != "bybit_testnet_public":
            raise ValueError("scheduled_model_public_training_required")

    def status(self) -> dict[str, object]:
        latest, end_ms, ready_at = self._next()
        state = "ready" if self._clock() >= ready_at else "waiting"
        return self._status(state, latest, end_ms, ready_at)

    def execute(
        self,
        template_bytes: bytes,
        *,
        watch: bool,
        stop: Event,
        emit: Callable[[dict[str, object]], None],
        report_progress: _ReportProgress | None = None,
    ) -> dict[str, object]:
        if not self._runtime_compatible:
            raise ValueError("scheduled_review_runtime_mismatch")
        if (self._spec.testnet_feedback is None) != (self._read_testnet_feedback is None):
            raise ValueError("scheduled_testnet_feedback_binding_required")
        template_raw = parse_json_object(template_bytes)
        template = HistoricalInput.model_validate(template_raw)
        self._require_template(template, template_bytes)
        market = BybitPaperMarket(template.symbol)
        progress = report_progress if report_progress is not None else _ignore_progress
        while True:
            if self._ownership is not None:
                self._ownership.require()
            latest, end_ms, ready_at = self._next()
            if stop.is_set():
                break
            wait_ms = ready_at - self._clock()
            if wait_ms > 0:
                if not watch:
                    return self._status("waiting", latest, end_ms, ready_at)
                progress("waiting", end_ms, ready_at)
                stop.wait(min(wait_ms / 1000, WATCH_POLL_SECONDS))
                continue
            progress("collecting", end_ms, ready_at)
            try:
                feedback = self._feedback(template.symbol, end_ms, stop)
                if stop.is_set():
                    break
                archive = self._collect(market, template_raw, template, end_ms)
            except ProviderUnavailable:
                if not watch:
                    raise
                if stop.is_set():
                    break
                progress("retry", end_ms, ready_at)
                emit(self._status("retry", latest, end_ms, ready_at))
                stop.wait(_RETRY_SECONDS)
                continue
            if stop.is_set():
                break
            progress("reviewing", end_ms, ready_at)
            result = self._review(archive, end_ms, latest, feedback, stop)
            if result is None:
                break
            next_end = end_ms + self._spec.cadence_hours * HOUR_MS
            completed = self._status("completed", result, next_end, self._ready_at(next_end))
            if not watch:
                return completed
            emit(completed)
            stop.wait(1)
        progress("stopped", end_ms, ready_at)
        return self._status("stopped", latest, end_ms, ready_at)

    def _require_template(self, template: HistoricalInput, raw: bytes) -> None:
        original = self._original
        if (
            hashlib.sha256(raw).hexdigest() != self._manifest.get("dataset_bytes_sha256")
            or template.symbol != self._manifest.get("symbol")
            or template.source != "bybit_testnet_public"
            or market_input_digests(template)["cost_model_sha256"] != self._manifest.get("cost_model_sha256")
            or self._spec.first_end_ms - (original.samples + template.costs.delay_hours) * HOUR_MS
            <= original.last_label_ms
        ):
            raise ValueError("scheduled_review_template_or_window_mismatch")

    def _collect(
        self,
        market: BybitPaperMarket,
        template_raw: dict[str, object],
        template: HistoricalInput,
        end_ms: int,
    ) -> bytes:
        close_ms = end_ms + self._original.horizon_hours * HOUR_MS
        first_ms = close_ms - len(template.candles) * HOUR_MS
        history = market.history(first_ms, close_ms)
        actual_rules = history.instrument
        archived_rules = template.instrument.model_dump()
        if (
            history.funding_interval_hours != template.funding_interval_hours
            or actual_rules.symbol != template.symbol
            or any(getattr(actual_rules, key) != value for key, value in archived_rules.items())
        ):
            raise ValueError("scheduled_review_public_instrument_changed")
        archive = template_raw | {
            "dataset_version": f"bybit-testnet-{template.symbol.lower()}-{first_ms}-{close_ms}",
            "candles": [
                {
                    "start_ms": row.start_ms,
                    "open": format(row.open, "f"),
                    "high": format(row.high, "f"),
                    "low": format(row.low, "f"),
                    "close": format(row.close, "f"),
                    "volume": format(row.volume, "f"),
                }
                for row in history.candles
            ],
            "funding": [{"timestamp_ms": at, "rate": format(rate, "f")} for at, rate in history.funding],
        }
        return json.dumps(archive, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")

    def _feedback(self, symbol: str, end_ms: int, stop: Event) -> tuple[TestnetStrategyPerformance, ...]:
        policy, reader = self._spec.testnet_feedback, self._read_testnet_feedback
        if policy is None or reader is None:
            return ()
        return collect_testnet_feedback(
            reader, policy, symbol, end_ms - self._spec.cadence_hours * HOUR_MS, end_ms, stop
        )

    def _review(
        self,
        archive: bytes,
        end_ms: int,
        previous: ScheduledReviewRun | None,
        feedback: tuple[TestnetStrategyPerformance, ...],
        stop: Event,
    ) -> ScheduledReviewRun | None:
        job = HistoricalInput.model_validate(parse_json_object(archive))
        spec = FrozenReviewSpec(
            format_version=1,
            end_ms=end_ms,
            forecast_gap_increase_bps=self._spec.forecast_gap_increase_bps,
            native_gap_increase_bps=self._spec.native_gap_increase_bps,
        )
        evidence = review_model(job, spec, self._version, self._training, hashlib.sha256(archive).hexdigest())
        previous_report = (
            self._report(previous) if self._spec.run_candidate_experiments or self._spec.testnet_feedback else {}
        )
        if self._spec.run_candidate_experiments and not stop.is_set():
            evidence = advance_model_experiment(evidence, previous_report, job)
        if self._spec.testnet_feedback is not None and not stop.is_set():
            evidence = attach_testnet_feedback(
                evidence, previous_report, feedback, self._spec.testnet_feedback, job.symbol, end_ms
            )
        if stop.is_set():
            return None
        publication = (self._spec.document(), end_ms, archive, evidence, self._clock())
        if self._ownership is None:
            return self._store.record_scheduled_review(*publication)
        with self._ownership.bound_sessions() as sessions:
            return ModelEvidenceStore(sessions).record_scheduled_review(*publication)

    def _next(self) -> tuple[ScheduledReviewRun | None, int, int]:
        latest = self._store.latest_scheduled_review(self._schedule)
        end_ms = self._spec.first_end_ms if latest is None else latest.end_ms + self._spec.cadence_hours * HOUR_MS
        return latest, end_ms, self._ready_at(end_ms)

    def _ready_at(self, end_ms: int) -> int:
        return model_review_ready_at_ms(end_ms, self._original.horizon_hours)

    def _report(self, receipt: ScheduledReviewRun | None) -> dict[str, object]:
        if receipt is None:
            return {}
        body = self._store.evidence(receipt.evidence_sha256)["report_text"]
        if not isinstance(body, str):
            raise TypeError("scheduled_review_report_invalid")
        return parse_json_object(body.encode("utf-8"))

    @staticmethod
    def _clock() -> int:
        return time_ns() // _NS_PER_MS

    def _status(
        self, state: _State, latest: ScheduledReviewRun | None, end_ms: int, ready_at: int
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "state": state,
            "schedule_sha256": self._schedule,
            "model_version_sha256": self._spec.model_version_sha256,
            "runtime_compatible": self._runtime_compatible,
            "latest": None if latest is None else asdict(latest),
            "next_end_ms": end_ms,
            "ready_at_ms": ready_at,
            "due_windows": max(0, 1 + (self._clock() - ready_at) // (self._spec.cadence_hours * HOUR_MS)),
        }
        if self._spec.run_candidate_experiments or self._spec.testnet_feedback is not None:
            report = self._report(latest)
            if self._spec.run_candidate_experiments:
                payload["candidate_experiment"] = experiment_status(report) or None
            if self._spec.testnet_feedback is not None:
                payload["testnet_feedback"] = testnet_feedback_status(report)
        return payload
