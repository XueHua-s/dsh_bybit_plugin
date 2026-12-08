"""Replay the deployed selector chronologically, entirely outside account authority."""

from bisect import bisect_right
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from importlib.metadata import version
from statistics import fmean

from quant_execution.bybit_klines import WINDOW
from quant_strategies import Bar, MarketSnapshot
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA
from quant_strategies.metadata import LifecycleStatus, ValidationStatus

from .research_economics import EconomicWindow, measurement
from .research_evaluation import defaults_digest, implementation_digest
from .research_history import (
    HistoricalInput,
    HistoricalReplay,
    ReplayWindow,
    WindowEvidence,
    artifact_digest,
    replay_research_targets,
)
from .research_history_capture import cost_document
from .research_metrics import execution_trace
from .research_selector_dependencies import behavior_dependencies
from .research_selector_metrics import StudySleeve, portfolio_evidence
from .research_selector_spec import (
    FrozenSelectorStudy,
    SelectorStudySpec,
    input_references,
    research_registry_document,
    selector_implementation_digest,
    study_implementation_digest,
    study_inputs,
)
from .strategy_registry import StrategyRegistry
from .strategy_selector import MIN_OOS_SAMPLE_COUNT, Regime, SelectionCandidate, SelectionState, select_strategy

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _registry(spec: SelectorStudySpec) -> StrategyRegistry:
    registry = StrategyRegistry()
    for candidate in spec.candidates:
        metadata = next(item for item in STRATEGY_METADATA if item.strategy_id == candidate.strategy_id)
        registry.register(
            replace(
                metadata,
                current_status=LifecycleStatus.APPROVED,
                validation_status=ValidationStatus.PAPER_PASSED,
                approval_ref="research-only-process-local-fixture",
            ),
            DEFAULT_CONFIGS[candidate.strategy_id],
        )
    return registry


def _snapshot(job: HistoricalInput, cutoff: int) -> MarketSnapshot:
    bars = tuple(
        Bar(
            _EPOCH + timedelta(milliseconds=row.start_ms),
            float(row.open),
            float(row.high),
            float(row.low),
            float(row.close),
            float(row.volume),
        )
        for row in job.candles[cutoff - WINDOW : cutoff]
    )
    time = job.candles[cutoff].start_ms
    known = bisect_right([row.timestamp_ms for row in job.funding], time) - 1
    return MarketSnapshot(bars, None if known < 0 else float(job.funding[known].rate))


def _economic_window(actual: WindowEvidence, cash: WindowEvidence, passive: WindowEvidence) -> EconomicWindow:
    return EconomicWindow.model_validate(
        {
            "phase": "out_of_sample",
            "start_ms": actual.start_ms,
            "end_ms": actual.end_ms,
            "samples": actual.samples,
            "strategy": measurement(actual),
            "cash": measurement(cash),
            "passive_long": measurement(passive),
        }
    )


def _qualify(
    job: HistoricalInput,
    spec: SelectorStudySpec,
    cutoff: int,
) -> tuple[tuple[SelectionCandidate, ...], dict[str, object]]:
    # The terminal mark is an already known opening price at decision time.
    # No bar whose close occurs after that time participates in qualification.
    first = max(job.first_replay_index, cutoff - spec.qualification_bars)
    interval = ReplayWindow("out_of_sample", first, cutoff)
    zero = dict.fromkeys(range(first, cutoff), Decimal(0))
    cash, _ = replay_research_targets(job, interval, zero)
    passive, _ = replay_research_targets(job, interval, dict.fromkeys(zero, Decimal(1)))
    candidates, rows = [], []
    for declared in spec.candidates:
        replay = HistoricalReplay(job, declared.strategy_id, through_index=cutoff)
        actual, _ = replay.measure(interval)
        economic = _economic_window(actual, cash, passive)
        reasons = economic.rejection_reasons()
        if actual.samples < MIN_OOS_SAMPLE_COUNT:
            reasons.append("insufficient_oos_samples")
        if not reasons:
            score = economic.strategy.annualized_hourly_sharpe
            assert score is not None
            candidates.append(
                SelectionCandidate(
                    declared.strategy_id,
                    str(replay.identity["version"]),
                    max(-100.0, min(100.0, score)),
                    declared.confidence,
                    float(
                        job.costs.taker_fee_bps
                        + job.costs.half_spread_bps
                        + job.costs.slippage_bps
                        + job.costs.market_impact_bps
                    ),
                    "selector-study://" + artifact_digest([replay.identity, asdict(actual)]),
                    actual.end_ms,
                    actual.samples,
                    tuple(Regime(value) for value in declared.regimes),
                )
            )
        rows.append(
            {
                "strategy_id": declared.strategy_id,
                "metrics": economic.strategy.model_dump(mode="json"),
                "excess_over_passive": economic.strategy.net_return - economic.passive_long.net_return,
                "rejection_reasons": reasons,
            }
        )
    return tuple(candidates), {
        "start_ms": cash.start_ms,
        "end_ms": cash.end_ms,
        "samples": cash.samples,
        "cash": measurement(cash),
        "passive_long": measurement(passive),
        "candidates": rows,
    }


def _dynamic_sleeve(
    job: HistoricalInput, spec: SelectorStudySpec, window: ReplayWindow
) -> tuple[StudySleeve, dict[str, object]]:
    registry, previous = _registry(spec), None
    candidates: tuple[SelectionCandidate, ...] = ()
    targets: dict[int, Decimal] = {}
    decisions, qualifications = [], []
    last_choice: str | None = None
    switches = 0
    for index in range(window.first, window.end):
        cutoff = index - job.costs.delay_hours
        if (index - window.first) % spec.qualification_interval_bars == 0:
            candidates, report = _qualify(job, spec, cutoff)
            qualifications.append(report)
        now = job.candles[cutoff].start_ms
        decision = select_strategy(
            _snapshot(job, cutoff),
            candidates,
            registry,
            now,
            previous=previous,
            cooldown_ms=spec.cooldown_ms,
            hysteresis=spec.hysteresis,
        )
        target = Decimal(0) if decision.signal is None else Decimal(str(decision.signal.target_exposure))
        targets[index] = target
        if decision.strategy_id is not None and decision.version is not None:
            if previous is None or (previous.strategy_id, previous.version) != (decision.strategy_id, decision.version):
                previous = SelectionState(decision.strategy_id, decision.version, now)
            if last_choice is not None and last_choice != decision.strategy_id:
                switches += 1
            last_choice = decision.strategy_id
        decisions.append(
            {
                "decision_ms": now,
                "execution_ms": job.candles[index].start_ms,
                "kind": decision.kind,
                "reason": decision.reason,
                "regime": decision.regime.regime.value,
                "strategy_id": decision.strategy_id,
                "score": decision.score,
                "target": str(target),
                "evaluated_at_ms": decision.evaluated_at_ms,
            }
        )
    evidence, result = replay_research_targets(job, window, targets)
    return StudySleeve(job.symbol, evidence, result, job.costs.initial_cash, job.costs.slippage_bps), {
        "evidence": asdict(evidence),
        "decisions": decisions,
        "qualifications": qualifications,
        "switches": switches,
        "abstention_signal_hours": sum(row["kind"] == "abstain" for row in decisions),
        "realized_flat_marks": sum(row.position == 0 for row in result.marks),
        "execution_trace": execution_trace(result),
    }


def run_selector_study(frozen: FrozenSelectorStudy, jobs: list[HistoricalInput]) -> dict[str, object]:
    """Study fixed candidates against a causal selector, cash and passive on every declared cell."""
    # Frozen models contain JSON lists: recheck the seal at the callable boundary
    # as well as at CLI load, so an in-process nested mutation cannot bypass it.
    frozen = FrozenSelectorStudy.model_validate(frozen.model_dump(mode="json"))
    spec = frozen.spec
    keyed = study_inputs(spec, jobs)
    if (
        input_references(spec, jobs) != frozen.inputs
        or implementation_digest() != frozen.implementation_sha256
        or selector_implementation_digest() != frozen.selector_sha256
        or study_implementation_digest() != frozen.research_sha256
        or behavior_dependencies() != frozen.behavior_dependencies
        or version("nautilus_trader") != frozen.engine_version
        or {item.strategy_id: defaults_digest(item.strategy_id) for item in spec.candidates} != frozen.defaults_sha256
    ):
        raise ValueError("selector_study_frozen_inputs_or_implementation_changed")
    cells, dates = [], []
    date_returns: dict[str, list[float]] = {}
    families = {item.strategy_id: item.family for item in spec.candidates}
    for start in spec.holdout_start_ms:
        portfolios: dict[str, list[StudySleeve]] = {name: [] for name in ("dynamic_selector", "cash", "passive_long")}
        family_sleeves: dict[str, list[StudySleeve]] = {}
        for symbol in spec.symbols:
            job = keyed[symbol, start]
            first = job.first_replay_index + job.splits.historical_bars
            end = first + job.splits.holdout_bars if spec.evaluation_scope == "holdout" else len(job.candles) - 1
            window = ReplayWindow("out_of_sample", first, end)
            dynamic, report = _dynamic_sleeve(job, spec, window)
            portfolios["dynamic_selector"].append(dynamic)
            fixed = []
            for declared in spec.candidates:
                replay = HistoricalReplay(job, declared.strategy_id)
                evidence, result = replay.measure(window)
                sleeve = StudySleeve(
                    symbol + "/" + declared.strategy_id,
                    evidence,
                    result,
                    job.costs.initial_cash,
                    job.costs.slippage_bps,
                )
                portfolios.setdefault(declared.strategy_id, []).append(sleeve)
                family_sleeves.setdefault(families[declared.strategy_id], []).append(sleeve)
                fixed.append(
                    {"strategy_id": declared.strategy_id, "family": declared.family, "evidence": asdict(evidence)}
                )
            for name, target in (("cash", Decimal(0)), ("passive_long", Decimal(1))):
                evidence, result = replay_research_targets(job, window, dict.fromkeys(range(first, end), target))
                portfolios[name].append(
                    StudySleeve(symbol, evidence, result, job.costs.initial_cash, job.costs.slippage_bps)
                )
            cells.append(
                {"symbol": symbol, "holdout_start_ms": start, "dynamic_selector": report, "fixed_candidates": fixed}
            )
        by_portfolio = {name: portfolio_evidence(sleeves) for name, sleeves in portfolios.items()}
        for name, sleeves in portfolios.items():
            capital = sum((item.cash for item in sleeves), Decimal(0))
            equity = sum((item.result.marks[-1].equity for item in sleeves), Decimal(0))
            date_returns.setdefault(name, []).append(float(equity / capital - 1))
        dates.append(
            {
                "holdout_start_ms": start,
                "portfolios": by_portfolio,
                "families": {name: portfolio_evidence(sleeves) for name, sleeves in family_sleeves.items()},
            }
        )
    summary: dict[str, object] = {}
    for name in ("dynamic_selector", "cash", "passive_long", *families):
        values = date_returns[name]
        summary[name] = {
            "equal_date_mean_net_return": fmean(values),
            "positive_dates": sum(value > 0 for value in values),
            "date_count": len(values),
            "worst_date_net_return": min(values),
            "leave_one_date_out_means": [fmean(values[:i] + values[i + 1 :]) for i in range(len(values))]
            if len(values) > 1
            else [],
        }
    report: dict[str, object] = {
        "format_version": 1,
        "state": "research_only",
        "purpose": "retrospective_dynamic_selector_comparison",
        "study_sha256": frozen.study_sha256,
        "engine": "nautilus_trader",
        "engine_version": version("nautilus_trader"),
        "authority": research_registry_document(),
        "spec": spec.model_dump(mode="json"),
        "costs": cost_document(jobs[0].costs),
        "inputs": [row.model_dump(mode="json") for row in frozen.inputs],
        "cells": cells,
        "dates": dates,
        "summary": summary,
        "qualification_policy": "EconomicWindow.rejection_reasons plus >=30 samples; rolling past-only research windows; no full promotion",
        "attribution_limits": [
            "Symbol P&L and portfolio drawdown contributions reconcile to native after-cost equity, including switches.",
            "Fixed-candidate family baskets are separately funded equal-initial-cash sleeves, not selector allocations.",
            "Netting, partial fills and residual inventory prevent identifying selector family lot P&L; no such attribution is claimed.",
            "Ensemble vote weights are not realized capital/risk weights; standalone family baskets do not measure ensemble diversification.",
            "Abstention sends a zero target; executable depth and minimum sizes can leave residual realized inventory.",
            "Date blocks reset capital and are not concatenated; symbols sharing dates and overlapping qualifications are not independent trials.",
            "Market quality uses closed candles only; historical top-of-book quality filters cannot be measured from these archives.",
        ],
    }
    return report | {"artifact_sha256": artifact_digest(report)}
