"""Exercise launcher-bound adaptation through the real native Testnet sandbox."""

import asyncio
import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time_ns

import httpx
import pytest
from quant_data.model_evidence_store import ModelEvidenceDocument, ModelEvidenceStore
from quant_engine.bybit_database import open_read_only_research
from quant_engine.bybit_owner_bootstrap import main
from quant_engine.bybit_strategy_plan import TestnetStrategyPlan as _Plan
from quant_engine.research_candidate_paper import run_candidate_paper_trial
from quant_engine.research_history import artifact_digest, artifact_json
from quant_engine.research_paper_trial import PaperTrialSpec
from quant_engine.research_testnet_feedback import TestnetFeedbackPolicy as _FeedbackPolicy
from quant_engine.research_testnet_feedback import attach_testnet_feedback
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.bybit_paper_market import BybitPaperMarket
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker
from test_bybit_operator_order import _create_runtime, _create_stream
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _database, _drain_until_shutdown, _process, _until
from test_bybit_strategy_execution_process import _ACTIVATE, _STRATEGY, _grant, _headers, _wait_filled
from test_bybit_strategy_plan_process import _PLAN, _policy
from test_candidate_strategy_approval import _provider
from test_paper_capability_process import free_port
from test_research_approval_process import _SCOPE, _approved_policy, _receipt, _review, _scope_args
from test_research_candidate_paper import _candidate_fixture, _PublicCandidateMarket
from test_research_testnet_feedback import _position, _window

_SYMBOL = "BTCUSDT"
_SESSION = _SCOPE.session_id
_HISTORY = "/api/v1/testnet/strategy-history"


def _publish_feedback(engine: Engine, evaluation: str, *, age_hours: int = 0) -> str:
    store = ModelEvidenceStore(sessionmaker(engine))
    now = time_ns() // 1_000_000
    policy = _FeedbackPolicy(session_id=_SESSION, minimum_closed_positions=2)
    dataset = b"fixture historical market window"
    dataset_sha = hashlib.sha256(dataset).hexdigest()
    registration = store.record(
        {"symbol": _SYMBOL}, ModelEvidenceDocument("purged_model", "c" * 64, "{}", {}), now - 4 * HOUR_MS
    )
    current_end = now // HOUR_MS * HOUR_MS - (age_hours + 1) * HOUR_MS
    schedule = {
        "format_version": 1,
        "model_version_sha256": registration["version_sha256"],
        "training_evidence_sha256": registration["evidence_sha256"],
        "first_end_ms": current_end - HOUR_MS,
        "cadence_hours": 1,
        "testnet_feedback": policy.model_dump(mode="json", exclude_defaults=True),
    }
    prior: dict[str, object] = {}
    for end, pnl in ((current_end - HOUR_MS, "0.30"), (current_end, "-0.10")):
        start = end - HOUR_MS
        artifact = {
            "purpose": "research_frozen_model_review",
            "symbol": _SYMBOL,
            "version_sha256": registration["version_sha256"],
            "training_evidence_sha256": registration["evidence_sha256"],
            "dataset_bytes_sha256": dataset_sha,
            "spec": {"end_ms": end},
        }
        provisional = ModelEvidenceDocument(
            "frozen_review",
            artifact_digest(artifact),
            artifact_json(artifact | {"artifact_sha256": artifact_digest(artifact)}),
            {},
        )
        window = _window(
            start,
            end,
            [_position(start, i, pnl, evaluation=f"sha256:{evaluation}") for i in (10, 20)],
            session_id=_SESSION,
            opened_since_ms=policy.opening_start(start),
        )
        document = attach_testnet_feedback(provisional, prior, (window,), policy, _SYMBOL, end)
        prior = json.loads(document.report_text)
        # The strategy owner must rederive the decline rather than execute a recommendation.
        feedback = prior["testnet_feedback"]
        assert isinstance(feedback, dict)
        cohorts = feedback["cohorts"]
        assert isinstance(cohorts, list) and isinstance(cohorts[0], dict)
        cohorts[0].update(
            {"stability": "within_tolerance", "research_action": "continue_observing", "change_bps": None}
        )
        body = {key: value for key, value in prior.items() if key != "artifact_sha256"}
        sha = artifact_digest(body)
        store.record_scheduled_review(
            schedule,
            end,
            dataset,
            ModelEvidenceDocument("frozen_review", sha, artifact_json(body | {"artifact_sha256": sha}), {}),
            end + 1000,
        )
    return artifact_digest(schedule)


@contextmanager
def _run(
    database: Path | str,
    roster: dict[str, object] | None,
    grant: dict[str, object] | None,
    source: Path | str | None = None,
) -> Iterator[tuple[httpx.Client, dict[str, str], dict[str, str], dict[str, str]]]:
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="bqad-", dir="/tmp") as directory:
        observe = Path(directory).resolve() / "private" / "observe.sock"
        proposal, control = observe.with_name("proposal.sock"), observe.with_name("control.sock")
        frames: list[tuple[str, dict[str, object]]] = []
        args = ["--status-capability-socket", str(observe), "--status-port", str(port)]
        if roster is not None:
            frames.append(("--strategy-policy-fd", roster))
            args.extend(("--native-symbol", _SYMBOL))
        if grant is not None:
            frames.append(("--strategy-execution-fd", grant))
            args.extend(("--strategy-proposal-socket", str(proposal), "--entry-control-socket", str(control)))
        if source is not None:
            args.extend(
                (
                    "--strategy-feedback-database"
                    if isinstance(source, Path)
                    else "--strategy-feedback-postgres-service",
                    str(source),
                )
            )
        with (
            _process(database, *args, script=__file__, extra_frames=tuple(frames)) as worker,
            httpx.Client(base_url=origin, trust_env=False, timeout=5) as client,
        ):
            ready = _until(
                worker,
                lambda row: (
                    row.get("equity_history_ready") is True
                    and (roster is None or row.get("native_node_state") == "connected")
                ),
                timeout=_COLD_START_TIMEOUT_SECONDS,
            )
            assert ready
            with _drain_until_shutdown(worker) as captured:
                yield (
                    client,
                    _headers(observe, origin),
                    {} if grant is None else _headers(proposal, origin),
                    {} if grant is None else _headers(control, origin),
                )
            _, diagnostics = captured.result()
            assert worker.returncode == 0 and not diagnostics


def _plan(client: httpx.Client, observation: dict[str, str]) -> _Plan:
    response = client.get(_PLAN, params={"symbol": _SYMBOL}, headers=observation)
    assert response.status_code == 200, response.text
    return _Plan.model_validate_json(response.content)


def test_adjusted_weight_reaches_native_fill_and_recovers_the_authorized_plan(
    venue_storage: tuple[Path | str, Engine],
    tmp_path: Path,
) -> None:
    database, engine = venue_storage
    roster = _approved_policy(database) | {"max_single_exposure": 0.2, "max_turnover": 0.25}
    entries = roster["strategies"]
    assert isinstance(entries, list)
    evaluation = entries[0]["evaluation_sha256"]
    if isinstance(database, Path):
        directory = tmp_path / "独立研究 #?%"
        directory.mkdir()
        source: Path | str = _database(directory)
        feedback_engine = create_engine(URL.create("sqlite", database=str(source)))
    else:
        source, feedback_engine = database, engine
    try:
        schedule = _publish_feedback(feedback_engine, evaluation)
        with open_read_only_research(source) as read_only:
            assert read_only is not None
            with read_only.connect() as connection:
                if isinstance(source, str):
                    assert connection.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "on"
                with pytest.raises(DBAPIError, match="readonly|read-only"):
                    connection.exec_driver_sql("CREATE TABLE reject_research_writer (id integer)")
        rule = {
            "symbol": _SYMBOL,
            "strategy_id": "sma_cross",
            "schedule_sha256": schedule,
            "baseline": {"revision": 1, "evaluation_sha256": evaluation},
            "max_feedback_age_hours": 3,
            "increase_scale_bps": 5000,
        }
        request = "sandbox-adaptive-weight"
        with _run(database, roster, _grant(adjustments=[rule]), source) as (client, observe, propose, control):
            planned = _plan(client, observe)
            (choice,) = planned.choices
            assert choice.adjustment is not None
            assert choice.adjustment.reason == "applied" and choice.adjustment.change_bps == "-40"
            assert choice.adjustment.baseline_target_exposure == pytest.approx(0.2)
            assert planned.changes[0].target_exposure == pytest.approx(0.1)
            pin = {
                "environment": "testnet",
                "session_id": _SESSION,
                "generation": planned.generation,
                "entry_revision": planned.entry_revision,
                "symbol": _SYMBOL,
                "request_id": "manual-pin",
                "strategy": {"strategy_id": "sma_cross", "version": "0.1.0", "evaluation_sha256": evaluation},
            }
            assert client.post(_ACTIVATE, json=pin, headers=control).status_code == 200
            pinned = _plan(client, observe)
            assert pinned.choices[0].adjustment is not None
            assert pinned.choices[0].adjustment.reason == "operator_selection"
            assert pinned.changes[0].target_exposure == pytest.approx(0.2)
            assert (
                client.post(
                    _ACTIVATE,
                    json={**pin, "strategy": None, "request_id": "manual-release"},
                    headers=control,
                ).status_code
                == 200
            )
            payload = {"request_id": request, "symbols": [_SYMBOL], "entry_revision": planned.entry_revision}
            assert client.post(_STRATEGY, json=payload, headers=observe).status_code == 401
            assert client.post(_STRATEGY, json=payload, headers=propose).status_code == 202
            filled = _wait_filled(client, {"request_id": request}, observe)
            assert filled["cumulative_filled"] == "0.001"
            history = client.get(_HISTORY, headers=observe).json()
            (_, history_target) = next(
                (row["receipt"], row["initial"]["targets"][0])
                for row in history["transitions"]
                if row["receipt"]["request_id"] == request
            )
            assert (
                history_target["adjustment"]["feedback_evidence_sha256"] == choice.adjustment.feedback_evidence_sha256
            )

        with _run(database, None, None) as (client, observe, _, _):
            historical = client.get(_HISTORY, headers=observe).json()
            assert not historical["strategy_grant_active"]
            assert historical["transitions"][0]["initial"]["targets"][0] == history_target
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM execution_commands")) == 1
            assert connection.scalar(text("SELECT count(*) FROM testnet_strategy_approvals")) == 1
    finally:
        if feedback_engine is not engine:
            feedback_engine.dispose()


def _approve_candidate(target: Path | str, folder: Path, fast: int, previous_revision: int) -> dict[str, object]:
    folder.mkdir()
    source = _database(folder)
    _, archive, candidate, validation = _candidate_fixture(folder, source, fast=fast, economic=True)
    paper = asyncio.run(
        run_candidate_paper_trial(
            source,
            PaperTrialSpec(f"forward-{fast}", validation.report_sha256, 2, 1),
            archive,
            asyncio.Event(),
            market=BybitPaperMarket(_SYMBOL, _PublicCandidateMarket(), signal_delay_hours=1),
        )
    )
    assert paper["state"] == "complete" and paper["simulated_filled_orders"] == 1
    exported, replay, isolation = (folder / name for name in ("candidate.json", "replay.json", "isolation.json"))
    exported.write_text(candidate.model_dump_json(include={"report_sha256", "created_at_ms", "summary"}))
    comparison = _review("candidate-replay", "--candidate", str(exported), "--archive", str(archive))
    _receipt(comparison)
    replay.write_bytes(comparison.stdout)
    isolation.write_text(
        artifact_json(
            {
                "runtime_sha256": "e" * 64,
                "replay_bytes_sha256": hashlib.sha256(comparison.stdout).hexdigest(),
                "network_disabled": True,
                "credential_free": True,
            }
        )
    )
    receipt = _receipt(
        _review(
            "approve-candidate",
            *_scope_args(target),
            "--review-ref",
            f"sandbox-approved-fast-{fast}",
            "--expected-revision",
            str(previous_revision),
            "--research-database",
            str(source),
            "--paper-session",
            f"forward-{fast}",
            "--archive",
            str(archive),
            "--isolated-replay",
            str(replay),
            "--isolation-receipt",
            str(isolation),
            "--confidence",
            "0.9",
            "--regime",
            "trend_up",
        )
    )
    entry = receipt["roster_entry"]
    assert isinstance(entry, dict)
    return entry


def test_parameter_variant_uses_approved_configuration_and_old_pin_is_refused_after_rollback(
    venue_storage: tuple[Path | str, Engine],
    tmp_path: Path,
) -> None:
    database, engine = venue_storage
    variant = _approve_candidate(database, tmp_path / "variant", 2, 0)
    base = _approve_candidate(database, tmp_path / "baseline", 3, 1)
    roster = _policy() | {"strategies": [base]}
    schedule = _publish_feedback(engine, str(base["evaluation_sha256"]))
    rule = {
        "symbol": _SYMBOL,
        "strategy_id": "sma_cross",
        "schedule_sha256": schedule,
        "max_feedback_age_hours": 3,
        "baseline": {"revision": 2, "evaluation_sha256": base["evaluation_sha256"]},
        "parameter_variant": {"revision": 1, "evaluation_sha256": variant["evaluation_sha256"]},
    }
    with _run(database, roster, _grant(adjustments=[rule])) as (client, observe, _, _):
        plan = _plan(client, observe)
        (choice,) = plan.choices
        assert choice.adjustment is not None and choice.adjustment.reason == "applied"
        assert choice.adjustment.parameter_variant is not None and choice.adjustment.parameter_variant.revision == 1
        assert choice.adjustment.baseline_target_exposure > 0
        assert choice.evaluation_ref == f"sha256:{variant['evaluation_sha256']}"
        assert choice.signal_exposure is not None and choice.signal_exposure < 0
        assert plan.changes[0].target_exposure == 0 and plan.changes[0].steps[0].phase == "hold"
    restored = _receipt(
        _review(
            "rollback",
            *_scope_args(database),
            "--expected-revision",
            "2",
            "--restore-revision",
            "1",
            "--review-ref",
            "sandbox-restore-parameter-revision",
        )
    )["roster_entry"]
    next_roster = _policy() | {"strategies": [restored]}
    with _process(
        database,
        "--native-symbol",
        _SYMBOL,
        "--status-capability-socket",
        str(tmp_path / "refused.sock"),
        "--strategy-proposal-socket",
        str(tmp_path / "proposal.sock"),
        script=__file__,
        extra_frames=(
            ("--strategy-policy-fd", next_roster),
            ("--strategy-execution-fd", _grant(adjustments=[rule])),
        ),
    ) as worker:
        stdout, stderr = worker.communicate(timeout=15)
        assert worker.returncode == 1 and not stdout and stderr == b"Testnet reconciliation worker failed\n"
    with _run(database, next_roster, _grant()) as (client, observe, _, _):
        choice = _plan(client, observe).choices[0]
        assert choice.adjustment is None and choice.evaluation_ref == f"sha256:{variant['evaluation_sha256']}"
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM execution_commands")) == 0
        assert connection.scalar(text("SELECT count(*) FROM testnet_strategy_approvals")) == 3


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_create_runtime)
