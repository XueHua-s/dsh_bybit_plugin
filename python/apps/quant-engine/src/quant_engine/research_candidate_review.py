"""Reproduce and verify the stored artifacts that an operator reviews for Testnet."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from quant_data.paper_trial_store import PaperTrialStore

from .bybit_operator_frame import parse_json_object
from .research_candidate_paper import FrozenPaperCandidate
from .research_candidate_validation import validate_candidate
from .research_files import read_file
from .research_lab_models import CandidateRecord, CandidateValidationSummary
from .research_strategy_api import load_strategy_datasets
from .strategy_regime import ReviewRegime
from .strategy_review import CandidateIsolation, CandidatePaperProof, CandidateReview, CandidateTiming


def review_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def replay_candidate(candidate: Path, archive: Path) -> dict[str, object]:
    record = CandidateRecord.model_validate_json(read_file(candidate, 65_536))
    document = review_json({"summary": record.summary.model_dump(mode="json")})
    if hashlib.sha256(("strategy_candidate:" + document).encode("ascii")).hexdigest() != record.report_sha256:
        raise ValueError("candidate_export_digest_mismatch")
    ((job, manifest),) = load_strategy_datasets([archive])
    return validate_candidate(job, manifest, record.report_sha256, record.summary)


def positive_paper_fills(rows: list[object]) -> dict[str, Decimal]:
    fills = {}
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != 3 or row[0] != "sample":
            continue
        sample = json.loads(row[2])
        quantity = Decimal(sample["filled_quantity"])
        if quantity <= 0:
            continue
        key = sample["command_id"]
        if not isinstance(key, str) or key in fills:
            raise ValueError("candidate_review_fill_scope_invalid")
        fills[key] = quantity
    return fills


def candidate_review(
    journal: PaperTrialStore,
    archive: Path,
    replay: Path,
    isolation_path: Path,
    confidence: float,
    regimes: list[ReviewRegime],
) -> CandidateReview:
    status = journal.status()
    if status["state"] != "complete":
        raise ValueError("candidate_review_paper_incomplete")
    paper = CandidatePaperProof.model_validate({key: status[key] for key in CandidatePaperProof.model_fields})
    source, comparison = journal.candidate_sources(paper.candidate_validation_sha256)
    frozen = FrozenPaperCandidate(source, comparison, archive)
    if source.digest != paper.source_candidate_sha256:
        raise ValueError("candidate_review_paper_mismatch")
    evidence = journal.evidence()
    rows = evidence["events"]
    if not isinstance(rows, list) or not rows or rows[0][0] != "started":
        raise ValueError("candidate_review_journal_invalid")
    binding = json.loads(rows[0][2])
    fills = positive_paper_fills(rows)
    if (
        any(binding.get(key) != value for key, value in frozen.binding().items())
        or len(fills) != paper.simulated_filled_orders
        or not journal.candidate_fills(fills)
    ):
        raise ValueError("candidate_review_paper_mismatch")

    isolated_output = read_file(replay, 4_194_304)
    attestation = CandidateIsolation.model_validate_json(read_file(isolation_path, 65_536))
    if (
        hashlib.sha256(isolated_output).hexdigest() != attestation.replay_bytes_sha256
        or review_json(parse_json_object(isolated_output)) != comparison.document_json
    ):
        raise ValueError("candidate_review_isolation_mismatch")
    validation = CandidateValidationSummary.model_validate(parse_json_object(isolated_output)["summary"])
    ((job, _),) = load_strategy_datasets([archive])
    # The attestation binds bytes; reproducing the native comparison also rejects
    # self-consistent forged metrics/controls supplied through ordinary Lab paths.
    reproduced = validate_candidate(job, validation.dataset, source.digest, frozen.manifest)
    if review_json(reproduced) != comparison.document_json:
        raise ValueError("candidate_review_native_replay_mismatch")
    costs = job.costs
    return CandidateReview(
        candidate=frozen.manifest,
        validation=validation,
        paper=paper,
        isolation=attestation,
        timing=CandidateTiming(delay_hours=costs.delay_hours, funding_interval_hours=job.funding_interval_hours),
        exposure_fraction=float(costs.exposure_fraction),
        expected_cost_bps=float(
            costs.taker_fee_bps + costs.half_spread_bps + costs.slippage_bps + costs.market_impact_bps
        ),
        confidence=confidence,
        regimes=regimes,
    )
