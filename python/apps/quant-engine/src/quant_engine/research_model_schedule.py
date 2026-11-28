"""Resume public Testnet model reviews from the last committed UTC window."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict
from threading import Event
from time import time_ns
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from quant_data.model_evidence_store import ModelEvidenceStore, ScheduledReviewRun
from quant_data.postgres_owner import PostgresOwner
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.bybit_paper_market import BybitPaperMarket
from quant_execution.bybit_preflight import ProviderUnavailable

from .bybit_operator_frame import parse_json_object, require_object
from .research_evaluation import Digest
from .research_history import HistoricalInput, artifact_digest, market_input_digests
from .research_model_experiment import advance_model_experiment, experiment_status
from .research_model_review import FrozenReviewSpec, original_model_review, review_model

_NS_PER_MS = 1_000_000
_PUBLICATION_DELAY_MS = 5_000
_RETRY_SECONDS = 15
type _State = Literal["waiting", "ready", "completed", "retry", "stopped"]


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

    @field_validator("format_version", mode="before")
    @classmethod
    def integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("scheduled_model_version_invalid")
        return value

    def document(self) -> dict[str, object]:
        return self.model_dump(mode="json", exclude_defaults=True)

    def digest(self) -> str:
        return artifact_digest(self.document())


class ModelReviewSchedule:
    """Own the timing, immutable inputs and execution of one review policy."""

    def __init__(
        self, spec: ModelScheduleSpec, store: ModelEvidenceStore, *, ownership: PostgresOwner | None = None
    ) -> None:
        self._spec = spec
        self._schedule = spec.digest()
        self._store = store
        self._ownership = ownership
        self._version = store.version(spec.model_version_sha256)
        self._training = store.evidence(spec.training_evidence_sha256)
        self._original = original_model_review(self._version, self._training)
        self._manifest = require_object(self._version["manifest"])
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
    ) -> dict[str, object]:
        template_raw = parse_json_object(template_bytes)
        template = HistoricalInput.model_validate(template_raw)
        self._require_template(template, template_bytes)
        market = BybitPaperMarket(template.symbol)
        while True:
            if self._ownership is not None:
                self._ownership.require()
            latest, end_ms, ready_at = self._next()
            if stop.is_set():
                return self._status("stopped", latest, end_ms, ready_at)
            wait_ms = ready_at - self._clock()
            if wait_ms > 0:
                if not watch:
                    return self._status("waiting", latest, end_ms, ready_at)
                stop.wait(min(wait_ms / 1000, 60))
                continue
            try:
                archive = self._collect(market, template_raw, template, end_ms)
            except ProviderUnavailable:
                if not watch:
                    raise
                emit(self._status("retry", latest, end_ms, ready_at))
                stop.wait(_RETRY_SECONDS)
                continue
            if stop.is_set():
                return self._status("stopped", latest, end_ms, ready_at)
            result = self._review(archive, end_ms, latest, stop)
            if result is None:
                return self._status("stopped", latest, end_ms, ready_at)
            next_end = end_ms + self._spec.cadence_hours * HOUR_MS
            completed = self._status("completed", result, next_end, self._ready_at(next_end))
            if not watch:
                return completed
            emit(completed)
            stop.wait(1)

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

    def _review(
        self, archive: bytes, end_ms: int, previous: ScheduledReviewRun | None, stop: Event
    ) -> ScheduledReviewRun | None:
        job = HistoricalInput.model_validate(parse_json_object(archive))
        spec = FrozenReviewSpec(
            format_version=1,
            end_ms=end_ms,
            forecast_gap_increase_bps=self._spec.forecast_gap_increase_bps,
            native_gap_increase_bps=self._spec.native_gap_increase_bps,
        )
        evidence = review_model(job, spec, self._version, self._training, hashlib.sha256(archive).hexdigest())
        if self._spec.run_candidate_experiments and not stop.is_set():
            evidence = advance_model_experiment(evidence, self._report(previous), job)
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
        return end_ms + self._original.horizon_hours * HOUR_MS + _PUBLICATION_DELAY_MS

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
            "latest": None if latest is None else asdict(latest),
            "next_end_ms": end_ms,
            "ready_at_ms": ready_at,
        }
        if self._spec.run_candidate_experiments:
            payload["candidate_experiment"] = experiment_status(self._report(latest)) or None
        return payload
