"""Generate an immutable strategy configuration for independent validation."""

from quant_strategies.advanced import DCA
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA
from quant_strategies.passive import PASSIVE_STRATEGIES

from .research_evaluation import implementation_digest
from .research_history import HistoricalInput, HistoricalReplay
from .research_lab_models import CandidateRequest, CandidateSummary, CandidateValue, FactorSummary
from .research_strategy_models import StrategyDataset
from .strategy_registry import StrategyRegistry


def generate_candidate(
    job: HistoricalInput, archive: StrategyDataset, request: CandidateRequest, factor_report: FactorSummary
) -> CandidateSummary:
    latest_labels = [window.latest_label_ms for window in factor_report.windows if window.latest_label_ms is not None]
    if (
        factor_report.dataset != archive
        or not latest_labels
        or not any(window.status == "observed" for window in factor_report.windows)
    ):
        raise ValueError("candidate_factor_scope_or_measurement_invalid")
    reference = request.strategy
    if reference.strategy_id == DCA:
        raise ValueError("candidate_strategy_requires_offline_schedule")
    if reference.strategy_id in PASSIVE_STRATEGIES:
        raise ValueError("candidate_strategy_requires_order_tape")
    metadata = next(
        (
            item
            for item in STRATEGY_METADATA
            if (item.strategy_id, item.version) == (reference.strategy_id, reference.version)
        ),
        None,
    )
    if metadata is None or not any(market.value == "linear" for market in metadata.supported_markets):
        raise ValueError("candidate_strategy_version_invalid")
    changes = {row.name: row.value for row in request.parameters}
    defaults = DEFAULT_CONFIGS[metadata.strategy_id]
    if not changes.keys() <= defaults.keys() or "max_exposure" in changes:
        raise ValueError("candidate_parameter_unsupported")
    configuration = defaults | changes
    if configuration == defaults:
        raise ValueError("candidate_configuration_unchanged")
    StrategyRegistry().register(metadata, configuration)
    # Run the installed evaluator against one causal input to enforce joint
    # constraints and the supported native warmup, without simulating a fill.
    if (
        HistoricalReplay(job, metadata.strategy_id, configuration, through_index=job.first_replay_index + 1).ready_count
        != 1
    ):
        raise ValueError("candidate_warmup_unavailable")
    return CandidateSummary(
        kind="strategy_candidate",
        dataset=archive,
        factor_report_sha256=request.factor_report_sha256,
        evidence_last_label_ms=max(latest_labels),
        expected_relationship=request.expected_relationship,
        base_strategy=reference,
        implementation_sha256=implementation_digest(),
        source_repository=metadata.source_repository,
        source_commit=metadata.source_commit,
        license=metadata.license,
        configuration=[CandidateValue(name=name, value=value) for name, value in sorted(configuration.items())],
        status="awaiting_independent_validation",
        required_validation=["isolation", "backtest", "out_of_sample", "walk_forward", "paper", "review"],
    )
