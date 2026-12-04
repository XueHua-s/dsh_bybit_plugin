"""Bind one retained model to the credential-free prospective paper owner."""

import asyncio
import hashlib
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from importlib.metadata import version
from time import time_ns

from pydantic import TypeAdapter
from quant_execution.bybit_klines import HOUR_MS, ClosedKlines
from quant_execution.bybit_paper_market import PaperMarketSample
from quant_execution.models import InstrumentSpec
from quant_strategies.alpha158 import factors

from .bybit_operator_frame import parse_json_object, require_object
from .bybit_strategy_plan import closed_candle_snapshot
from .paper_config import PaperDatabaseTarget, synthetic_config
from .paper_database import PaperDatabase
from .research_evaluation import Digest, implementation_digest
from .research_history import HistoricalInput, artifact_digest, market_input_digests
from .research_model_artifacts import fit_code_digest
from .research_model_review import _RetainedFit, original_model_review
from .research_model_study import _FACTOR_QUANTUM, _FEATURES, _PERIOD
from .research_paper_trial import (
    PaperSignal,
    PaperTrialFailure,
    PaperTrialSpec,
    TrialMarket,
    _json_fields,
    observe_paper_trial,
    protect_trial,
)
from .research_ridge import RidgeFit

_BPS = Decimal(10_000)
_MS = 1_000_000
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class PaperForecast:
    entry_ms: int
    signal_cutoff_ms: int
    label_end_ms: int
    candle_sha256: str
    feature_sha256: str
    forecast_bps: Decimal
    target_exposure: Decimal


@dataclass(frozen=True, slots=True)
class PaperOutcome:
    start_open: Decimal
    end_open: Decimal
    return_bps: Decimal
    candle_sha256: str


class FrozenPaperModel:
    """Own the verified fit, one causal prediction per hour and later labels."""

    def __init__(
        self,
        registered: dict[str, object],
        training: dict[str, object],
        template_bytes: bytes,
    ) -> None:
        original = original_model_review(registered, training)
        manifest = require_object(registered["manifest"])
        expected_fit = require_object(manifest["fit"])
        template = HistoricalInput.model_validate(parse_json_object(template_bytes))
        cost_digest = market_input_digests(template)["cost_model_sha256"]
        scope: dict[str, object] = {
            "method": "ridge_alpha158_walk_forward_v1",
            "symbol": template.symbol,
            "feature_code_sha256": implementation_digest(),
            "fit_code_sha256": fit_code_digest(),
            "cost_model_sha256": cost_digest,
            "dataset_bytes_sha256": hashlib.sha256(template_bytes).hexdigest(),
            "engine_version": version("nautilus_trader"),
            "fit_sha256": artifact_digest(expected_fit),
        }
        if (
            any(manifest.get(key) != value for key, value in scope.items())
            or scope["fit_sha256"] != original.holdout["fit_sha256"]
            or template.source != "bybit_testnet_public"
            or original.prior.get("source") != template.source
            or original.prior.get("signal_delay_hours") != template.costs.delay_hours
        ):
            raise ValueError("model_paper_fit_scope_mismatch")
        retained = _RetainedFit.model_validate(expected_fit)
        self.version_sha256 = TypeAdapter(Digest).validate_python(registered["version_sha256"])
        self.training_evidence_sha256 = TypeAdapter(Digest).validate_python(training["evidence_sha256"])
        self._fit = RidgeFit(retained.mean, retained.scale, retained.intercept, retained.coefficients)
        self._scope = scope
        self.template = template
        self._delay = template.costs.delay_hours
        self._horizon = original.horizon_hours
        self._last_label = original.last_label_ms
        self._band = Decimal(str(original.prior["prediction_deadband_bps"]))
        if not self._band.is_finite() or self._band < 0:
            raise ValueError("model_paper_cost_band_invalid")
        self._predictions: dict[int, PaperForecast] = {}
        self._outcomes: dict[int, PaperOutcome] = {}

    def binding(self) -> dict[str, object]:
        return self._scope | {
            "market_source": self.template.source,
            "last_original_label_ms": self._last_label,
            "horizon_hours": self._horizon,
            "signal_delay_hours": self._delay,
            "prediction_deadband_bps": str(self._band),
            "exposure_fraction": str(self.template.costs.exposure_fraction),
            "maker_fee_bps": str(self.template.costs.maker_fee_bps),
            "taker_fee_bps": str(self.template.costs.taker_fee_bps),
        }

    def paper_instrument(self, instrument: InstrumentSpec) -> InstrumentSpec:
        if instrument.symbol != self.template.symbol or any(
            getattr(instrument, key) != value for key, value in self.template.instrument.model_dump().items()
        ):
            raise ValueError("model_paper_instrument_scope_mismatch")
        costs = self.template.costs
        return replace(instrument, maker_fee=costs.maker_fee_bps / _BPS, taker_fee=costs.taker_fee_bps / _BPS)

    def signal(self, sample: PaperMarketSample) -> PaperSignal:
        entry = sample.depth.timestamp_ns // _MS // HOUR_MS * HOUR_MS
        candles = sample.candles
        period = self.template.funding_interval_hours * HOUR_MS
        if candles.end_ms != entry or candles.symbol != self.template.symbol or sample.funding_period_ms != period:
            raise PaperTrialFailure("model_paper_market_scope_mismatch")
        prediction = self._predictions.get(entry)
        if prediction is None:
            prediction = self.forecast(candles, entry)
            self._predictions[entry] = prediction
        next_open = {row.start_ms: row.open for row in candles.candles}
        for forecast in self._predictions.values():
            if forecast.entry_ms in self._outcomes or forecast.label_end_ms >= candles.end_ms:
                continue
            opened, terminal = next_open.get(forecast.entry_ms), next_open.get(forecast.label_end_ms)
            if opened is None or terminal is None or opened <= 0 or terminal <= 0:
                raise PaperTrialFailure("model_paper_forecast_outcome_missing")
            with localcontext(prec=34, rounding=ROUND_HALF_EVEN):
                self._outcomes[forecast.entry_ms] = PaperOutcome(
                    opened, terminal, (terminal / opened - 1) * _BPS, candles.digest
                )
        return PaperSignal(prediction.target_exposure, asdict(prediction), self.template.costs.exposure_fraction)

    def forecast(self, candles: ClosedKlines, entry_ms: int) -> PaperForecast:
        cutoff = entry_ms - self._delay * HOUR_MS
        available = tuple(row for row in candles.candles if cutoff - (_PERIOD + 1) * HOUR_MS <= row.start_ms < cutoff)
        if cutoff <= self._last_label:
            raise PaperTrialFailure("model_paper_overlaps_original_holdout")
        if (
            cutoff > candles.end_ms
            or candles.symbol != self.template.symbol
            or tuple(row.start_ms for row in available)
            != tuple(range(cutoff - (_PERIOD + 1) * HOUR_MS, cutoff, HOUR_MS))
        ):
            raise PaperTrialFailure("model_paper_feature_window_unavailable")
        selected = replace(candles, end_ms=cutoff, candles=available)
        calculated = factors(closed_candle_snapshot(selected, 0.0), _PERIOD)
        if calculated is None or tuple(name for name, _ in calculated) != _FEATURES:
            raise PaperTrialFailure("model_paper_factors_unavailable")
        with localcontext(prec=34, rounding=ROUND_HALF_EVEN):
            vector = tuple(Decimal(str(value)).quantize(_FACTOR_QUANTUM) for _, value in calculated)
        predicted = self._fit.predict(vector)
        target = predicted.compare(_ZERO) if abs(predicted) > self._band else _ZERO
        return PaperForecast(
            entry_ms,
            cutoff,
            entry_ms + self._horizon * HOUR_MS,
            candles.digest,
            artifact_digest(vector),
            predicted,
            target,
        )

    def outcome_summary(self) -> dict[str, object]:
        results = [
            {
                "entry_ms": at,
                "label_end_ms": self._predictions[at].label_end_ms,
                "forecast_bps": str(self._predictions[at].forecast_bps),
                "entry_open": str(realized.start_open),
                "label_end_open": str(realized.end_open),
                "observed_bps": str(realized.return_bps),
                "outcome_candle_sha256": realized.candle_sha256,
            }
            for at, realized in self._outcomes.items()
        ]
        resolved = len(results)
        model_error = sum(
            abs(self._predictions[at].forecast_bps - realized.return_bps) for at, realized in self._outcomes.items()
        )
        mean_error = sum(abs(self._fit.intercept - realized.return_bps) for realized in self._outcomes.values())
        return {
            "forecast_hours": len(self._predictions),
            "resolved_forecasts": resolved,
            "open_forecasts": len(self._predictions) - resolved,
            "model_mae_bps": str(model_error / resolved) if resolved else None,
            "training_mean_mae_bps": str(mean_error / resolved) if resolved else None,
            "forecast_outcomes": results,
        }


async def run_model_paper_trial(
    database: PaperDatabaseTarget,
    trial: PaperTrialSpec,
    market: TrialMarket,
    model: FrozenPaperModel,
    stop: asyncio.Event,
) -> dict[str, object]:
    if trial.source_digest != model.training_evidence_sha256:
        raise ValueError("model_paper_training_evidence_mismatch")
    instrument = model.paper_instrument(await asyncio.to_thread(market.instrument))
    base = synthetic_config(database, trial.session_id)
    cash = model.template.costs.initial_cash
    baseline = replace(base, fixture=replace(base.fixtures[0], starting_balance=cash))
    started = time_ns()
    with closing(PaperDatabase(database)) as persistence:
        journal = persistence.trial_journal(trial.session_id)
        journal.begin_model(
            model.version_sha256,
            model.training_evidence_sha256,
            started,
            model.binding()
            | {
                "observations": trial.observations,
                "interval_seconds": trial.interval_seconds,
                "market_retry_seconds": trial.market_retry_seconds,
                "starting_balance": str(cash),
                "policy": _json_fields(asdict(baseline.policy)),
                "instrument": _json_fields(asdict(instrument)),
            },
        )
        try:
            result, first, last = await observe_paper_trial(
                trial, market, model.signal, journal, stop, baseline, persistence, instrument, started
            )
            if stop.is_set():
                raise PaperTrialFailure("research_trial_interrupted")
            evidence = journal.evidence_digest()
            journal.complete_model(
                time_ns(),
                evidence,
                model.outcome_summary()
                | {
                    "start_ms": first // _MS,
                    "end_ms": last // _MS,
                    "starting_balance": str(cash),
                    "final_equity": str(result.equity),
                    "net_return": str(result.equity / cash - 1),
                    "max_drawdown": str(result.drawdown),
                    "simulated_filled_orders": result.filled_orders,
                },
            )
        except (Exception, asyncio.CancelledError) as error:
            protect_trial(journal, error)
            if isinstance(error, asyncio.CancelledError):
                raise
        return journal.status()
