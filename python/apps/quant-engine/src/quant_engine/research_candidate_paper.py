"""Bind retained strategy settings and causal market inputs to a native paper trial."""

import asyncio
from contextlib import closing
from dataclasses import asdict, replace
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from time import time_ns

from quant_data.research_artifacts import ArtifactRecord
from quant_execution.bybit_klines import HOUR_MS, WINDOW
from quant_execution.bybit_paper_market import BybitPaperMarket, PaperMarketSample
from quant_execution.models import InstrumentSpec
from quant_strategies import evaluate

from .bybit_operator_frame import parse_json_object, require_object
from .bybit_strategy_plan import closed_candle_snapshot
from .paper_config import PaperDatabaseTarget, synthetic_config
from .paper_database import PaperDatabase
from .research_candidate_validation import frozen_candidate_settings
from .research_lab_models import CandidateSummary, CandidateValidationSummary
from .research_paper_trial import (
    PaperSignal,
    PaperTrialFailure,
    PaperTrialSpec,
    TrialMarket,
    _json_fields,
    _read_market,
    observe_paper_trial,
    protect_trial,
)
from .research_strategy_api import load_strategy_datasets

_MS = 1_000_000
_BPS = Decimal(10_000)


class FrozenPaperCandidate:
    """Resolve the exact comparison archive and reproduce the candidate's causal inputs."""

    def __init__(self, candidate: ArtifactRecord, validation: ArtifactRecord, archive: Path) -> None:
        self.source_digest = candidate.digest
        self.validation_digest = validation.digest
        source = CandidateSummary.model_validate(
            require_object(parse_json_object(candidate.document_json.encode("ascii"))["summary"])
        )
        result = CandidateValidationSummary.model_validate(
            require_object(parse_json_object(validation.document_json.encode("ascii"))["summary"])
        )
        ((self._archive, manifest),) = load_strategy_datasets([archive])
        self._engine_version = version("nautilus_trader")
        if (
            result.candidate_report_sha256 != candidate.digest
            or result.strategy != source.base_strategy
            or result.implementation_sha256 != source.implementation_sha256
            or result.discovery_archive_end_ms != source.dataset.last_close_ms
            or result.dataset != manifest
            or result.dataset.symbol != source.dataset.symbol
            or result.dataset.first_bar_ms < source.dataset.last_close_ms
            or result.engine_version != self._engine_version
            or validation.created_at_ms > time_ns() // _MS
        ):
            raise ValueError("candidate_paper_validation_scope_mismatch")
        self.symbol = manifest.symbol
        self.starting_balance = self._archive.costs.initial_cash
        self._archive_end_ms = manifest.last_close_ms
        self._manifest = manifest
        self.manifest = source
        self._settings = frozen_candidate_settings(source)

    def market(self) -> BybitPaperMarket:
        return BybitPaperMarket(self.symbol, signal_delay_hours=self._archive.costs.delay_hours)

    def paper_instrument(self, current: InstrumentSpec) -> InstrumentSpec:
        if current.symbol != self.symbol or any(
            getattr(current, field) != value for field, value in self._archive.instrument.model_dump().items()
        ):
            raise ValueError("candidate_paper_instrument_scope_mismatch")
        costs = self._archive.costs
        return replace(current, maker_fee=costs.maker_fee_bps / _BPS, taker_fee=costs.taker_fee_bps / _BPS)

    def binding(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "strategy": self.manifest.base_strategy.model_dump(mode="json"),
            "implementation_sha256": self.manifest.implementation_sha256,
            "engine_version": self._engine_version,
            "configuration": self._settings,
            "validation_archive": self._manifest.model_dump(mode="json"),
            "delay_hours": self._archive.costs.delay_hours,
            "exposure_fraction": str(self._archive.costs.exposure_fraction),
        }

    def signal(self, sample: PaperMarketSample) -> PaperSignal:
        candles = sample.candles
        entry = sample.depth.timestamp_ns // _MS // HOUR_MS * HOUR_MS
        cutoff = entry - self._archive.costs.delay_hours * HOUR_MS
        period = self._archive.funding_interval_hours * HOUR_MS
        funding = sample.signal_funding
        if cutoff < self._archive_end_ms:
            raise PaperTrialFailure("candidate_paper_overlaps_validation")
        if (
            candles.symbol != self.symbol
            or candles.end_ms != cutoff
            or tuple(row.start_ms for row in candles.candles)
            != tuple(range(cutoff - WINDOW * HOUR_MS, cutoff, HOUR_MS))
            or sample.funding_period_ms != period
            or funding is None
            or funding[0] != cutoff // period * period
            or not funding[1].is_finite()
            or abs(funding[1]) > Decimal("0.1")
        ):
            raise PaperTrialFailure("candidate_paper_signal_scope_mismatch")
        signal = evaluate(
            self.manifest.base_strategy.strategy_id,
            closed_candle_snapshot(candles, float(funding[1])),
            self._settings,
        )
        return PaperSignal(
            Decimal(str(signal.target_exposure)) if signal.ready else None,
            asdict(signal)
            | {
                "signal_cutoff_ms": cutoff,
                "settled_funding_ms": funding[0],
                "settled_funding_rate": str(funding[1]),
            },
            self._archive.costs.exposure_fraction,
        )


async def run_candidate_paper_trial(
    database: PaperDatabaseTarget,
    trial: PaperTrialSpec,
    archive: Path,
    stop: asyncio.Event,
    *,
    market: TrialMarket | None = None,
) -> dict[str, object]:
    with closing(PaperDatabase(database)) as persistence:
        journal = persistence.trial_journal(trial.session_id)
        candidate = FrozenPaperCandidate(*journal.candidate_sources(trial.source_digest), archive)
        observations = candidate.market() if market is None else market
        current = await _read_market(
            observations.instrument,
            stop,
            budget_seconds=trial.market_retry_seconds,
            failure="candidate_paper_instrument_unavailable",
        )
        instrument = candidate.paper_instrument(current)
        base = synthetic_config(database, trial.session_id)
        cash = candidate.starting_balance
        baseline = replace(base, fixture=replace(base.fixtures[0], starting_balance=cash))
        started = time_ns()
        journal.begin_candidate(
            candidate.source_digest,
            candidate.validation_digest,
            started,
            candidate.binding()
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
                trial, observations, candidate.signal, journal, stop, baseline, persistence, instrument, started
            )
            if stop.is_set():
                raise PaperTrialFailure("research_trial_interrupted")
            journal.complete_candidate(
                time_ns(),
                journal.evidence_digest(),
                {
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
