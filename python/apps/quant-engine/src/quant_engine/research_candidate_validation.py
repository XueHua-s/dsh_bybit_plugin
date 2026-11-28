"""Compare a frozen Lab candidate and installed defaults on independent native replays."""

from dataclasses import asdict

from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA

from .research_evaluation import implementation_digest
from .research_history import HistoricalInput, HistoricalReplay, WindowEvidence
from .research_lab_models import CandidateMeasurement, CandidateSummary, CandidateValidationSummary
from .research_strategy_models import StrategyDataset
from .strategy_registry import StrategyRegistry


def frozen_candidate_settings(candidate: CandidateSummary) -> dict[str, int | float]:
    strategy = candidate.base_strategy
    definition = next(
        (
            row
            for row in STRATEGY_METADATA
            if (row.strategy_id, row.version) == (strategy.strategy_id, strategy.version)
        ),
        None,
    )
    if (
        definition is None
        or candidate.implementation_sha256 != implementation_digest()
        or (candidate.source_repository, candidate.source_commit, candidate.license)
        != (definition.source_repository, definition.source_commit, definition.license)
    ):
        raise ValueError("candidate_implementation_changed")
    defaults = DEFAULT_CONFIGS[strategy.strategy_id]
    values = {row.name: row.value for row in candidate.configuration}
    if values.keys() != defaults.keys() or len(values) != len(candidate.configuration):
        raise ValueError("candidate_configuration_incomplete")
    settings: dict[str, int | float] = {}
    for field in definition.configuration_schema:
        value = values[field.name]
        # Earlier manifests encoded integer lookbacks as floats.
        settings[field.name] = int(value) if field.kind == "integer" and value.is_integer() else value
    if settings == defaults or settings["max_exposure"] != defaults["max_exposure"]:
        raise ValueError("candidate_configuration_invalid")
    StrategyRegistry().register(definition, settings)
    return settings


def _measurement(window: WindowEvidence) -> dict[str, object]:
    metrics = window.metrics
    return CandidateMeasurement.model_validate(
        {
            "ready_samples": window.signal_ready_samples,
            "filled_orders": metrics["filled_orders"],
            "net_return": metrics["net_return"],
            "max_drawdown": metrics["max_drawdown"],
            "annualized_hourly_sharpe": metrics["hourly_sharpe_annualized"],
            "impaired": metrics["historical_equity_impaired"],
            "trace_sha256": window.trace_sha256,
        }
    ).model_dump(mode="json")


def validate_candidate(
    job: HistoricalInput,
    archive: StrategyDataset,
    source_digest: str,
    candidate: CandidateSummary,
) -> dict[str, object]:
    discovery = candidate.dataset
    if archive.symbol != discovery.symbol or archive.first_bar_ms < discovery.last_close_ms:
        raise ValueError("candidate_validation_archive_not_independent")
    settings = frozen_candidate_settings(candidate)
    strategy = candidate.base_strategy
    proposed = HistoricalReplay(job, strategy.strategy_id, settings)
    baseline = HistoricalReplay(job, strategy.strategy_id)
    windows = []
    evidence = []
    for (actual, _), (default, _) in zip(proposed.measure_partitions(), baseline.measure_partitions(), strict=True):
        windows.append(
            {
                "phase": actual.phase,
                "start_ms": actual.start_ms,
                "end_ms": actual.end_ms,
                "samples": actual.samples,
                "candidate": _measurement(actual),
                "baseline": _measurement(default),
            }
        )
        evidence.append({"candidate": asdict(actual), "baseline": asdict(default)})
    summary = CandidateValidationSummary.model_validate(
        {
            "kind": "strategy_candidate_validation",
            "candidate_report_sha256": source_digest,
            "discovery_archive_end_ms": discovery.last_close_ms,
            "dataset": archive,
            "strategy": strategy,
            "implementation_sha256": candidate.implementation_sha256,
            "engine": "nautilus_trader",
            "engine_version": proposed.engine_version,
            "windows": windows,
        }
    )
    return {"summary": summary.model_dump(mode="json"), "assumptions": proposed.assumptions(), "windows": evidence}
