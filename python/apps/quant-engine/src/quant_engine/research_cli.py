"""Credential-free research evidence and Testnet deployment review commands."""

import argparse
import asyncio
import hashlib
import json
import signal
import sys
from collections.abc import Awaitable, Callable
from contextlib import nullcontext, redirect_stdout
from dataclasses import asdict
from math import ceil
from pathlib import Path
from time import time_ns

from pydantic import TypeAdapter
from quant_data.migrations import revision_is_at_least
from quant_data.model_evidence_store import MODEL_EVIDENCE_REVISION, MODEL_SCHEDULE_REVISION, ModelEvidenceStore
from quant_data.paper_trial_store import MODEL_PAPER_REVISION, PAPER_TRIAL_REVISION, PaperTrialStore
from quant_data.research_ledger import RESEARCH_REVISION, ResearchLedger, ResearchScope, StrategyApproval
from quant_execution.bybit_paper_market import BybitPaperMarket
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA
from sqlalchemy.orm import sessionmaker

from .bybit_database import POSTGRES_TESTNET_REVISION, open_bybit_database
from .bybit_operator_frame import parse_json_object, require_object
from .bybit_websocket import BybitWebSocketRateLimited
from .paper_config import PostgresPaperTarget
from .research_archive_cli import ARCHIVE_ACTIONS, add_archive_commands, archive_command
from .research_candidate_paper import run_candidate_paper_trial
from .research_candidate_review import candidate_review, replay_candidate, review_json
from .research_cohort import CohortEvidenceError
from .research_cohort_cli import COHORT_ACTIONS, add_cohort_commands, cohort_command
from .research_cpcv import CpcvSpec, run_cpcv
from .research_default_review import paper_review_journal, verify_default_archive, verify_default_paper
from .research_evaluation import (
    Digest,
    EvaluationReport,
    OpaqueRef,
    ReviewRegimes,
    TestnetSymbol,
    defaults_digest,
    implementation_digest,
)
from .research_files import read_file as _read_file
from .research_history import HistoricalInput, ResearchDraft, run_historical_experiment
from .research_model_artifacts import ExperimentFiles, prepare_model_attachment, prepare_model_record
from .research_model_paper import FrozenPaperModel, run_model_paper_trial
from .research_model_review import FrozenReviewSpec, review_model
from .research_model_schedule import ModelScheduleSpec
from .research_model_schedule_cli import add_model_schedule_commands, model_schedule_command
from .research_model_study import ModelStudySpec, run_model_study
from .research_pair_cli import PAIR_ACTIONS, add_pair_commands, pair_command
from .research_paper_trial import PaperTrialSpec, run_paper_trial
from .research_parameter_sensitivity import ParameterGrid, run_parameter_sensitivity
from .research_parquet import historical_bytes
from .research_selector_cli import SELECTOR_STUDY_ACTIONS, add_selector_study_commands, selector_study_command
from .research_venue_cli import VENUE_ACTIONS, add_venue_commands, venue_command
from .strategy_review import read_strategy_review

_MAX_REPORT_BYTES = 65_536
_MAX_MODEL_REPORT_BYTES = 16_777_216
_PAPER_TRIAL_ACTIONS = ("paper-trial", "model-paper-trial", "candidate-paper-trial")
_MODEL_ACTIONS = {
    "model-record",
    "model-attach-cpcv",
    "model-review",
    "model-version",
    "model-versions",
    "model-evidence",
}


def _read_json(path: Path, maximum_bytes: int) -> dict[str, object]:
    return parse_json_object(_read_file(path, maximum_bytes))


def _model_command(args: argparse.Namespace, store: ModelEvidenceStore) -> dict[str, object]:
    if args.action == "model-versions":
        symbol = None if args.symbol is None else TypeAdapter(TestnetSymbol).validate_python(args.symbol)
        return {"state": "research_only", "versions": store.versions(symbol, args.limit)}
    if args.action == "model-evidence":
        return store.evidence(TypeAdapter(Digest).validate_python(args.evidence))
    if args.action == "model-version":
        return store.version(TypeAdapter(Digest).validate_python(args.version))
    if args.action == "model-review":
        key = TypeAdapter(Digest).validate_python(args.version)
        training = TypeAdapter(Digest).validate_python(args.evidence)
        dataset = historical_bytes(args.input)
        evidence = review_model(
            HistoricalInput.model_validate(parse_json_object(dataset)),
            FrozenReviewSpec.model_validate(_read_json(args.spec, _MAX_REPORT_BYTES)),
            store.version(key),
            store.evidence(training),
            hashlib.sha256(dataset).hexdigest(),
        )
        return store.attach(key, evidence, time_ns() // 1_000_000)
    documents = ExperimentFiles(
        historical_bytes(args.input),
        _read_file(args.spec, _MAX_REPORT_BYTES),
        _read_file(args.report, _MAX_MODEL_REPORT_BYTES),
        _read_file(args.isolation_receipt, _MAX_REPORT_BYTES),
    )
    if args.action == "model-record":
        manifest, evidence = prepare_model_record(documents, args.hypothesis)
        return store.record(manifest, evidence, time_ns() // 1_000_000)
    key = TypeAdapter(Digest).validate_python(args.version)
    manifest = require_object(store.version(key)["manifest"])
    evidence = prepare_model_attachment(documents, manifest)
    return store.attach(key, evidence, time_ns() // 1_000_000)


def _status(ledger: ResearchLedger, current: StrategyApproval | None) -> dict[str, object]:
    if current is None:
        return {"state": "unapproved", "revision": 0}
    report = read_strategy_review(ledger.evaluation(current.evaluation_digest))
    return {
        "state": "approved",
        "approval": asdict(current),
        "roster_entry": report.roster_entry(current).model_dump(exclude_none=True),
    }


def _decide(
    args: argparse.Namespace,
    ledger: ResearchLedger,
    scope: ResearchScope,
    symbol: str,
    strategy_id: str,
    now_ms: int,
    paper_journal: PaperTrialStore | None = None,
) -> dict[str, object]:
    review_ref = TypeAdapter(OpaqueRef).validate_python(args.review_ref)
    if review_ref.startswith("fixture-"):
        raise ValueError("strategy_review_identity_invalid")
    restored = None
    document = None
    if args.action == "rollback":
        restored = args.restore_revision
        previous = ledger.approval(scope, symbol, strategy_id, revision=restored)
        if previous is None:
            raise ValueError("strategy_rollback_target_invalid")
        digest = previous.evaluation_digest
    elif args.action == "approve":
        digest = TypeAdapter(Digest).validate_python(args.evaluation)
    else:
        research = args.research_database if args.research_postgres_service is None else args.research_postgres_service
        with open_bybit_database(research) as source:
            report = candidate_review(
                PaperTrialStore(sessionmaker(source.engine), args.paper_session),
                args.archive,
                args.isolated_replay,
                args.isolation_receipt,
                args.confidence,
                TypeAdapter(ReviewRegimes).validate_python(args.regime),
            )
        document = review_json(report.model_dump(mode="json"))
        digest = hashlib.sha256(document.encode("ascii")).hexdigest()
    report = read_strategy_review(ledger.evaluation(digest) if document is None else document)
    report.require_testnet_eligible(now_ms)
    if args.action == "approve":
        if not isinstance(report, EvaluationReport):
            raise ValueError("strategy_default_review_required")
        verify_default_archive(report, args.archive)
        if paper_journal is None:
            raise ValueError("strategy_paper_journal_required")
        verify_default_paper(report, digest, paper_journal)
    if (report.symbol, report.strategy_id) != (symbol, strategy_id):
        raise ValueError("strategy_approval_scope_mismatch")
    approval = ledger.append_approval(
        scope,
        symbol,
        strategy_id,
        digest,
        review_ref,
        now_ms,
        expected_revision=args.expected_revision,
        restored_revision=restored,
        reviewed_report_json=document,
    )
    return _status(ledger, approval)


async def _paper_trial(
    run: Callable[[asyncio.Event], Awaitable[dict[str, object]]],
) -> dict[str, object]:
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    signals = (signal.SIGINT, signal.SIGTERM)
    for signum in signals:
        loop.add_signal_handler(signum, stop.set)
    try:
        return await run(stop)
    finally:
        for signum in signals:
            loop.remove_signal_handler(signum)


def _command(args: argparse.Namespace) -> dict[str, object] | bytes:
    if args.action in SELECTOR_STUDY_ACTIONS:
        return selector_study_command(args)
    if args.action in PAIR_ACTIONS:
        return pair_command(args)
    if args.action in VENUE_ACTIONS:
        return venue_command(args)
    if args.action in ARCHIVE_ACTIONS:
        return archive_command(args)
    if args.action in COHORT_ACTIONS:
        return cohort_command(args)
    if args.action == "candidate-replay":
        return replay_candidate(args.candidate, args.archive)
    if args.action == "schema":
        return EvaluationReport.model_json_schema()
    if args.action == "replay-schema":
        return HistoricalInput.model_json_schema()
    if args.action == "sensitivity-schema":
        return ParameterGrid.model_json_schema()
    if args.action == "model-study-schema":
        return ModelStudySpec.model_json_schema()
    if args.action == "model-cpcv-schema":
        return CpcvSpec.model_json_schema()
    if args.action == "model-review-schema":
        return FrozenReviewSpec.model_json_schema()
    if args.action == "model-schedule-schema":
        return ModelScheduleSpec.model_json_schema()
    if args.action == "model-cpcv":
        job = HistoricalInput.model_validate(parse_json_object(historical_bytes(args.input)))
        spec = CpcvSpec.model_validate(_read_json(args.spec, _MAX_REPORT_BYTES))
        return run_cpcv(job, spec)
    if args.action in {"model-study", "qlib-study"}:
        job = HistoricalInput.model_validate(parse_json_object(historical_bytes(args.input)))
        spec = ModelStudySpec.model_validate(_read_json(args.spec, _MAX_REPORT_BYTES))
        if args.action == "qlib-study":
            from .research_qlib_study import run_qlib_study

            with redirect_stdout(sys.stderr):
                return run_qlib_study(job, spec)
        return run_model_study(job, spec)
    if args.action == "sensitivity":
        job = HistoricalInput.model_validate(parse_json_object(historical_bytes(args.input)))
        grid = ParameterGrid.model_validate(_read_json(args.grid, _MAX_REPORT_BYTES))
        return run_parameter_sensitivity(job, args.strategy_id, grid, vectorbt_shortlist=args.vectorbt_shortlist)
    if args.action == "replay":
        draft_requested = (args.isolation_receipt, args.hypothesis, args.confidence, args.regime)
        if any(value is not None for value in draft_requested) and any(value is None for value in draft_requested):
            raise ValueError("historical_draft_evidence_required")
        draft = (
            None
            if args.isolation_receipt is None
            else ResearchDraft(
                args.hypothesis, _read_json(args.isolation_receipt, _MAX_REPORT_BYTES), args.confidence, args.regime
            )
        )
        data = HistoricalInput.model_validate(parse_json_object(historical_bytes(args.input)))
        return run_historical_experiment(data, args.strategy_id, draft=draft)
    if args.action == "identity":
        if args.strategy_id not in DEFAULT_CONFIGS:
            raise ValueError("strategy_implementation_unavailable")
        definition = next(item for item in STRATEGY_METADATA if item.strategy_id == args.strategy_id)
        return {
            "strategy_id": definition.strategy_id,
            "version": definition.version,
            "source_repository": definition.source_repository,
            "license": definition.license,
            "implementation_sha256": implementation_digest(),
            "defaults_sha256": defaults_digest(definition.strategy_id),
        }
    service: str | None = getattr(args, "postgres_service", None)
    target: Path | str = args.database if service is None else service
    if args.action == "candidate-paper-trial":
        paper_target = target if isinstance(target, Path) else PostgresPaperTarget(target)
        validation = TypeAdapter(Digest).validate_python(args.validation)
        trial = PaperTrialSpec(args.session, validation, args.observations, args.interval_seconds)
        return asyncio.run(
            _paper_trial(lambda stop: run_candidate_paper_trial(paper_target, trial, args.archive, stop))
        )
    with open_bybit_database(
        target, exclusive="testnet" if args.action in {"approve", "approve-candidate", "rollback"} else None
    ) as storage:
        engine = storage.engine
        database = storage.gate
        paper_action = args.action in {"paper-trial", "paper-status", "paper-evidence", "model-paper-trial"}
        schedule_action = args.action == "model-schedule"
        model_action = args.action in _MODEL_ACTIONS
        revision = RESEARCH_REVISION if isinstance(target, Path) else POSTGRES_TESTNET_REVISION
        if paper_action:
            revision = MODEL_PAPER_REVISION if args.action == "model-paper-trial" else PAPER_TRIAL_REVISION
        elif model_action:
            revision = MODEL_EVIDENCE_REVISION
        elif schedule_action:
            revision = MODEL_SCHEDULE_REVISION
        with engine.connect() as connection:
            if not revision_is_at_least(connection, revision):
                raise ValueError("strategy_research_schema_required")
        sessions = sessionmaker(engine)
        if model_action:
            return _model_command(args, ModelEvidenceStore(sessions))
        if schedule_action:
            return model_schedule_command(args, database, ModelEvidenceStore(sessions), _print_json)
        ledger = ResearchLedger(sessions)
        if args.action == "evaluation":
            digest = TypeAdapter(Digest).validate_python(args.evaluation)
            return read_strategy_review(ledger.evaluation(digest)).model_dump(mode="json")
        if paper_action:
            if args.action in {"paper-status", "paper-evidence"}:
                journal = PaperTrialStore(sessions, args.session)
                return journal.status() if args.action == "paper-status" else journal.evidence()
            paper_target = target if isinstance(target, Path) else PostgresPaperTarget(target)
            if args.action == "model-paper-trial":
                versions = ModelEvidenceStore(sessions)
                version_key = TypeAdapter(Digest).validate_python(args.version)
                training = TypeAdapter(Digest).validate_python(args.evidence)
                model = FrozenPaperModel(
                    versions.version(version_key),
                    versions.evidence(training),
                    historical_bytes(args.template),
                )
                spec = PaperTrialSpec(args.session, training, args.observations, args.interval_seconds)
                market = BybitPaperMarket(model.template.symbol)
                return asyncio.run(
                    _paper_trial(lambda stop: run_model_paper_trial(paper_target, spec, market, model, stop))
                )
            digest = TypeAdapter(Digest).validate_python(args.evaluation)
            report = EvaluationReport.model_validate_json(ledger.evaluation(digest))
            spec = PaperTrialSpec(args.session, digest, args.observations, args.interval_seconds)
            market = BybitPaperMarket(report.symbol)
            return asyncio.run(_paper_trial(lambda stop: run_paper_trial(paper_target, spec, market, report, stop)))
        now_ms = time_ns() // 1_000_000
        if args.action == "record":
            report = EvaluationReport.model_validate(_read_json(args.report, _MAX_REPORT_BYTES))
            digest = ledger.record_evaluation(report.canonical_json(), now_ms)
            return {"state": "recorded", "evaluation_sha256": digest}
        scope = ResearchScope(args.session, args.account_ref, args.profile_ref)
        symbol = TypeAdapter(TestnetSymbol).validate_python(args.symbol)
        strategy_id = TypeAdapter(OpaqueRef).validate_python(args.strategy_id)
        if args.action == "status":
            return _status(ledger, ledger.approval(scope, symbol, strategy_id))
        review = nullcontext(sessions) if storage.ownership is None else storage.ownership.bound_sessions()
        paper_source = getattr(args, "paper_database", None) or getattr(args, "paper_postgres_service", None)
        paper_session = args.paper_session if args.action == "approve" else None
        with review as review_sessions, paper_review_journal(paper_source, paper_session, review_sessions) as journal:
            return _decide(args, ResearchLedger(review_sessions), scope, symbol, strategy_id, now_ms, journal)


def _print_json(result: dict[str, object]) -> None:
    print(json.dumps(result, separators=(",", ":"), default=str, allow_nan=False), flush=True)


def _research_storage_argument(parser: argparse.ArgumentParser) -> None:
    storage = parser.add_mutually_exclusive_group(required=True)
    storage.add_argument("--database", type=Path)
    storage.add_argument("--postgres-service", help="libpq service for the migrated research ledger")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    add_archive_commands(commands.add_parser)
    add_cohort_commands(commands.add_parser)
    add_selector_study_commands(commands.add_parser)
    add_pair_commands(commands.add_parser)
    add_venue_commands(commands.add_parser)
    commands.add_parser("schema", help="print the evaluation report JSON Schema")
    commands.add_parser("replay-schema", help="print the historical replay input JSON Schema")
    commands.add_parser("sensitivity-schema", help="print the parameter grid JSON Schema")
    commands.add_parser("model-study-schema", help="print the purged model study JSON Schema")
    commands.add_parser("model-cpcv-schema", help="print the combinatorial validation JSON Schema")
    commands.add_parser("model-review-schema", help="print the frozen model review JSON Schema")
    add_model_schedule_commands(commands.add_parser, _research_storage_argument)
    cpcv = commands.add_parser("model-cpcv", help="replay combinatorial purged development paths")
    cpcv.add_argument("--input", type=Path, required=True)
    cpcv.add_argument("--spec", type=Path, required=True)
    for action in sorted(_MODEL_ACTIONS):
        registry = commands.add_parser(action)
        _research_storage_argument(registry)
        if action in {"model-record", "model-attach-cpcv"}:
            for name in ("input", "spec", "report", "isolation-receipt"):
                registry.add_argument(f"--{name}", type=Path, required=True)
        if action == "model-review":
            registry.add_argument("--version", required=True)
            registry.add_argument("--evidence", required=True)
            registry.add_argument("--input", type=Path, required=True)
            registry.add_argument("--spec", type=Path, required=True)
        elif action in {"model-version", "model-attach-cpcv"}:
            registry.add_argument("--version", required=True)
        elif action == "model-record":
            registry.add_argument("--hypothesis", required=True)
        elif action == "model-evidence":
            registry.add_argument("--evidence", required=True)
        else:
            registry.add_argument("--symbol")
            registry.add_argument("--limit", type=int, default=30)
    for action, description in (
        ("model-study", "fit and validate a model with purged historical labels"),
        ("qlib-study", "run an offline Qlib factor and model study (CPython 3.12 and the qlib extra)"),
    ):
        model = commands.add_parser(action, help=description)
        model.add_argument("--input", type=Path, required=True)
        model.add_argument("--spec", type=Path, required=True)
    sensitivity = commands.add_parser("sensitivity", help="validate a parameter grid on rolling historical windows")
    sensitivity.add_argument("--input", type=Path, required=True)
    sensitivity.add_argument("--strategy-id", required=True)
    sensitivity.add_argument("--grid", type=Path, required=True)
    sensitivity.add_argument(
        "--vectorbt-shortlist", type=int, help="screen with VectorBT and retain this many finalists"
    )
    replay = commands.add_parser("replay", help="run an installed strategy on bounded offline history")
    replay.add_argument("--input", type=Path, required=True)
    replay.add_argument("--strategy-id", required=True)
    replay.add_argument(
        "--isolation-receipt", type=Path, help="attach an earlier isolation receipt to a draft evaluation"
    )
    replay.add_argument("--hypothesis")
    replay.add_argument("--confidence", type=float)
    replay.add_argument("--regime", action="append")
    identity = commands.add_parser("identity", help="inspect the installed strategy and default hashes")
    identity.add_argument("--strategy-id", required=True)
    record = commands.add_parser("record", help="retain a local evaluation report")
    _research_storage_argument(record)
    record.add_argument("--report", required=True, type=Path)
    evaluation = commands.add_parser("evaluation", help="export an evaluation by its recorded digest")
    _research_storage_argument(evaluation)
    evaluation.add_argument("--evaluation", required=True)
    for name in (*_PAPER_TRIAL_ACTIONS, "paper-status", "paper-evidence"):
        command = commands.add_parser(name)
        _research_storage_argument(command)
        command.add_argument("--session", required=True)
        if name == "paper-trial":
            command.add_argument("--evaluation", required=True)
        if name == "model-paper-trial":
            command.add_argument("--version", required=True)
            command.add_argument("--evidence", required=True)
            command.add_argument("--template", type=Path, required=True)
        if name == "candidate-paper-trial":
            command.add_argument("--validation", required=True)
            command.add_argument("--archive", type=Path, required=True)
        if name in _PAPER_TRIAL_ACTIONS:
            command.add_argument("--observations", type=int, default=3)
            command.add_argument("--interval-seconds", type=int, default=60)
    replay_candidate_parser = commands.add_parser("candidate-replay", help="reproduce a retained candidate comparison")
    replay_candidate_parser.add_argument("--candidate", required=True, type=Path)
    replay_candidate_parser.add_argument("--archive", required=True, type=Path)
    for action in ("status", "approve", "approve-candidate", "rollback"):
        command = commands.add_parser(action)
        _research_storage_argument(command)
        for argument in ("session", "account-ref", "profile-ref", "symbol", "strategy-id"):
            command.add_argument(f"--{argument}", required=True)
        if action != "status":
            command.add_argument("--review-ref", required=True)
            command.add_argument("--expected-revision", required=True, type=int)
            if action == "approve":
                command.add_argument("--evaluation", required=True)
                command.add_argument("--archive", required=True, type=Path)
                command.add_argument("--paper-session", required=True)
                proof = command.add_mutually_exclusive_group()
                proof.add_argument("--paper-database", type=Path)
                proof.add_argument("--paper-postgres-service")
            elif action == "approve-candidate":
                research = command.add_mutually_exclusive_group(required=True)
                research.add_argument("--research-database", type=Path)
                research.add_argument("--research-postgres-service")
                command.add_argument("--paper-session", required=True)
                command.add_argument("--archive", required=True, type=Path)
                command.add_argument("--isolated-replay", required=True, type=Path)
                command.add_argument("--isolation-receipt", required=True, type=Path)
                command.add_argument("--confidence", required=True, type=float)
                command.add_argument("--regime", required=True, action="append")
            else:
                command.add_argument("--restore-revision", required=True, type=int)
    try:
        args = parser.parse_args()
        result = _command(args)
        if isinstance(result, bytes):
            sys.stdout.buffer.write(result)
            sys.stdout.buffer.flush()
            return
        _print_json(result)
        if args.action in _PAPER_TRIAL_ACTIONS and result.get("state") != "complete":
            raise SystemExit(1)
    except CohortEvidenceError as error:
        print(f"Strategy research command refused ({error})", file=sys.stderr, flush=True)
        raise SystemExit(1) from None
    except BybitWebSocketRateLimited as error:
        seconds = ceil(error.delay_seconds)
        print(
            f"Strategy research command refused (bybit_websocket_rate_limited, retry in {seconds} seconds)",
            file=sys.stderr,
            flush=True,
        )
        raise SystemExit(1) from None
    except Exception:  # noqa: BLE001 - evaluation contents and local paths never belong in the CLI failure response
        print("Strategy research command refused", file=sys.stderr, flush=True)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
