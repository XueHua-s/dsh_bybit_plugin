"""Seal a complete retrospective selector comparison before its replay."""

from importlib.metadata import version
from pathlib import Path
from time import time_ns
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator
from quant_strategies.families import STRATEGY_METADATA
from quant_strategies.passive import PASSIVE_STRATEGIES

from .research_evaluation import Digest, OpaqueRef, TestnetSymbol, defaults_digest, implementation_digest
from .research_files import publish_file_once
from .research_history import HistoricalInput, artifact_digest, artifact_json
from .research_selector_dependencies import behavior_dependencies
from .research_venue_archive import ArchiveModel, Timestamp
from .strategy_regime import Regime, ReviewRegime

_HOURLY = {item.strategy_id for item in STRATEGY_METADATA if "1h" in item.timeframes} - set(PASSIVE_STRATEGIES)
MAX_STUDY_INPUTS = 128


class SelectorCandidateSpec(ArchiveModel):
    strategy_id: OpaqueRef
    family: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
    confidence: Annotated[float, Field(ge=0, le=1)]
    regimes: Annotated[list[ReviewRegime], Field(min_length=1, max_length=6)]

    @model_validator(mode="after")
    def known_strategy(self) -> Self:
        if self.strategy_id not in _HOURLY or len(set(self.regimes)) != len(self.regimes):
            raise ValueError("selector_study_invalid_candidate")
        return self


class SelectorStudySpec(ArchiveModel):
    format_version: Literal[1]
    symbols: Annotated[list[TestnetSymbol], Field(min_length=1, max_length=8)]
    holdout_start_ms: Annotated[list[Timestamp], Field(min_length=1, max_length=16)]
    candidates: Annotated[list[SelectorCandidateSpec], Field(min_length=1, max_length=32)]
    qualification_bars: Annotated[int, Field(ge=30, le=1024)]
    qualification_interval_bars: Annotated[int, Field(ge=1, le=168)]
    evaluation_scope: Literal["holdout", "holdout_and_walk_forward"]
    cooldown_ms: Annotated[int, Field(ge=0, le=30 * 24 * 60 * 60_000)]
    hysteresis: Annotated[float, Field(ge=0, le=100)]

    @model_validator(mode="after")
    def complete_declaration(self) -> Self:
        for values in (self.symbols, self.holdout_start_ms, [item.strategy_id for item in self.candidates]):
            if len(set(values)) != len(values):
                raise ValueError("selector_study_duplicate_declaration")
        return self


class SelectorInputRef(ArchiveModel):
    symbol: TestnetSymbol
    holdout_start_ms: Timestamp
    input_sha256: Digest


def selector_implementation_digest() -> str:
    return artifact_digest(Path(__file__).with_name("strategy_selector.py").read_text(encoding="utf-8"))


def study_implementation_digest() -> str:
    """Pin workspace behavior and its actual native/numeric/parser runtime."""
    return artifact_digest(behavior_dependencies())


class FrozenSelectorStudy(ArchiveModel):
    format_version: Literal[1]
    purpose: Literal["retrospective_selector_research_only"]
    sealed_at_ms: Timestamp
    spec: SelectorStudySpec
    inputs: Annotated[list[SelectorInputRef], Field(min_length=1, max_length=MAX_STUDY_INPUTS)]
    implementation_sha256: Digest
    selector_sha256: Digest
    research_sha256: Digest
    behavior_dependencies: dict[str, str]
    engine_version: str
    defaults_sha256: dict[str, Digest]
    study_sha256: Digest

    @model_validator(mode="after")
    def verify_digest(self) -> Self:
        if artifact_digest(self.model_dump(mode="json", exclude={"study_sha256"})) != self.study_sha256:
            raise ValueError("selector_study_digest_mismatch")
        return self


def study_inputs(spec: SelectorStudySpec, jobs: list[HistoricalInput]) -> dict[tuple[str, int], HistoricalInput]:
    expected = {(symbol, start) for symbol in spec.symbols for start in spec.holdout_start_ms}
    keyed = {
        (job.symbol, job.candles[job.first_replay_index + job.splits.historical_bars].start_ms): job for job in jobs
    }
    if len(jobs) != len(expected) or set(keyed) != expected:
        raise ValueError("selector_study_incomplete_or_substituted_cohort")
    anchor = jobs[0]
    for job in jobs:
        job.require_closed()
        if job.costs != anchor.costs or job.splits != anchor.splits:
            raise ValueError("selector_study_assumptions_mismatch")
        if job.source not in {"bybit_testnet_public", "bybit_demo_archive", "offline_fixture"}:
            raise ValueError("selector_study_source_mismatch")
    for start in spec.holdout_start_ms:
        times = {tuple(row.start_ms for row in keyed[symbol, start].candles) for symbol in spec.symbols}
        if len(times) != 1:
            raise ValueError("selector_study_unaligned_symbols")
    return keyed


def input_references(spec: SelectorStudySpec, jobs: list[HistoricalInput]) -> list[SelectorInputRef]:
    return [
        SelectorInputRef(
            symbol=symbol, holdout_start_ms=start, input_sha256=artifact_digest(job.model_dump(mode="json"))
        )
        for (symbol, start), job in sorted(study_inputs(spec, jobs).items())
    ]


def freeze_selector_study(spec: SelectorStudySpec, jobs: list[HistoricalInput], destination: Path) -> dict[str, object]:
    body = {
        "format_version": 1,
        "purpose": "retrospective_selector_research_only",
        "sealed_at_ms": time_ns() // 1_000_000,
        "spec": spec.model_dump(mode="json"),
        "inputs": [item.model_dump(mode="json") for item in input_references(spec, jobs)],
        "implementation_sha256": implementation_digest(),
        "selector_sha256": selector_implementation_digest(),
        "research_sha256": study_implementation_digest(),
        "behavior_dependencies": behavior_dependencies(),
        "engine_version": version("nautilus_trader"),
        "defaults_sha256": {item.strategy_id: defaults_digest(item.strategy_id) for item in spec.candidates},
    }
    frozen = FrozenSelectorStudy.model_validate(body | {"study_sha256": artifact_digest(body)})
    publish_file_once(destination, (artifact_json(frozen.model_dump(mode="json")) + "\n").encode("ascii"))
    return {"state": "research_only", "study_sha256": frozen.study_sha256, "input_count": len(jobs)}


def research_registry_document() -> dict[str, object]:
    return {
        "authority": "none",
        "registry": "process_local_selector_contract_fixture",
        "qualification": "past_window_only_not_promotion_or_paper_approval",
        "score_units": "after_cost_annualized_hourly_sharpe",
        "regimes": [regime.value for regime in Regime if regime.allows_strategy],
        "limitations": [
            "Retrospective declaration cannot establish a prospective edge.",
            "No account, database, paper receipt, execution grant or venue order is created.",
            "Historical L2 depth and historical instrument-rule changes are unavailable.",
        ],
    }
