"""Approve measured candidate evidence, run the Testnet fixture owner, and restore the prior review."""

import asyncio
import json
import tempfile
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from time import time_ns
from urllib.parse import parse_qs

import httpx
import pytest
from quant_data.research_ledger import ResearchLedger
from quant_engine.bybit_owner_bootstrap import main
from quant_engine.bybit_strategy_plan import TestnetStrategyPlan as StrategyPlan
from quant_engine.bybit_strategy_policy import TestnetStrategyPolicy as StrategyPolicy
from quant_engine.research_candidate_paper import run_candidate_paper_trial
from quant_engine.research_evaluation import defaults_digest
from quant_engine.research_paper_trial import PaperTrialSpec
from quant_execution.bybit_http_provider import PUBLIC_FUNDING_HISTORY_PATH, BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_klines import HOUR_MS, KLINE_PATH
from quant_execution.bybit_paper_market import BybitPaperMarket
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from test_bybit_operator_order import _create_runtime, _create_stream
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _database, _drain_until_shutdown, _process, _until
from test_bybit_strategy_plan_process import _PLAN, _policy, _StrategyTransport, _window
from test_paper_capability_process import fetch_capability, free_port
from test_research_approval_process import _SCOPE, _approved_policy, _receipt, _review, _scope_args


class _DelayedTransport(_StrategyTransport):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        if url.endswith(PUBLIC_FUNDING_HISTORY_PATH):
            assert not headers
            params = parse_qs(query)
            result = {
                "category": "linear",
                "list": [
                    {"symbol": "BTCUSDT", "fundingRateTimestamp": params["endTime"][0], "fundingRate": "-0.00017"}
                ],
            }
            return json.dumps({"retCode": 0, "result": result}).encode()
        if url.endswith(KLINE_PATH):
            end = int(parse_qs(query)["end"][0]) + 1
            if end < time_ns() // 1_000_000 // HOUR_MS * HOUR_MS:
                assert not headers
                rows = _window(end)
                prices = ["9990"] * 2 + ["10100"] + ["10000"] * (len(rows) - 3)
                for row, price in zip(rows, prices, strict=True):
                    row[1:5] = [price] * 4
                result = {"category": "linear", "symbol": "BTCUSDT", "list": rows}
                return json.dumps({"retCode": 0, "result": result}).encode()
        return super().get(url, query, headers, timeout_seconds)


def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _DelayedTransport(), timeout_seconds=2)


def _owner_plan(database: Path | str, roster: dict[str, object], *, execute: bool = False) -> StrategyPlan:
    from test_bybit_strategy_execution_process import _STRATEGY, _grant, _wait_filled

    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bqcr-", dir=Path("/tmp").resolve()) as directory:
        endpoint = Path(directory) / "private" / "testnet.sock"
        proposal = endpoint.with_name("proposal.sock")
        submit_args = ("--strategy-proposal-socket", str(proposal)) if execute else ()
        frames = (("--strategy-execution-fd", _grant()),) if execute else ()
        with (
            _process(
                database,
                "--native-symbol",
                "BTCUSDT",
                "--status-capability-socket",
                str(endpoint),
                "--status-port",
                str(port),
                *submit_args,
                extra_frames=frames,
                order=roster,
                action_flag="--strategy-policy-fd",
                script=__file__,
            ) as worker,
            httpx.Client(base_url=origin, trust_env=False, timeout=5) as client,
        ):
            _until(
                worker,
                lambda row: row.get("equity_history_ready") is True and row.get("native_node_state") == "connected",
                timeout=_COLD_START_TIMEOUT_SECONDS,
            )
            with _drain_until_shutdown(worker) as captured:
                capability = fetch_capability(endpoint, _SCOPE.session_id, origin, environment="testnet")
                headers = {"Authorization": "Bearer " + capability}
                response = client.get(_PLAN, params={"symbol": "BTCUSDT"}, headers=headers)
                assert response.status_code == 200, response.text
                plan = StrategyPlan.model_validate_json(response.content)
                if execute:
                    submit = fetch_capability(proposal, _SCOPE.session_id, origin, environment="testnet")
                    request_id = "sandbox-approved-candidate"
                    response = client.post(
                        _STRATEGY,
                        json={"request_id": request_id, "symbols": ["BTCUSDT"], "entry_revision": plan.entry_revision},
                        headers={"Authorization": "Bearer " + submit},
                    )
                    assert response.status_code == 202, response.text
                    receipt = _wait_filled(client, {"request_id": request_id}, headers)
                    assert receipt["cumulative_filled"] == "0.001"
            output, errors = captured.result()
            assert worker.returncode == 0 and not errors and capability.encode() not in output
            return plan


@pytest.mark.parametrize("venue_storage", ["sqlite", "postgres"], indirect=True)
def test_candidate_review_resolves_delayed_approved_settings_and_rolls_back(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    from test_research_candidate_paper import _candidate_fixture, _PublicCandidateMarket

    target, engine = venue_storage
    research_root = tmp_path / "research"
    research_root.mkdir()
    research = _database(research_root)
    _, archive, candidate, validation = _candidate_fixture(research_root, research, fast=3, economic=True)
    paper = asyncio.run(
        run_candidate_paper_trial(
            research,
            PaperTrialSpec("reviewed-forward", validation.report_sha256, 2, 1),
            archive,
            asyncio.Event(),
            market=BybitPaperMarket("BTCUSDT", _PublicCandidateMarket(), signal_delay_hours=1),
        )
    )
    assert paper["state"] == "complete" and paper["simulated_filled_orders"] == 1
    exported = research_root / "candidate.json"
    exported.write_text(candidate.model_dump_json(include={"report_sha256", "created_at_ms", "summary"}))
    isolated = _review("candidate-replay", "--candidate", str(exported), "--archive", str(archive))
    _receipt(isolated)
    replay = research_root / "isolated-replay.json"
    receipt = research_root / "isolation.json"
    original = isolated.stdout

    def attest(document: bytes) -> None:
        # The subprocess is a CI fixture. The operator path uses the pinned isolated replay.
        replay.write_bytes(document)
        receipt.write_text(
            json.dumps(
                {
                    "runtime_sha256": "b" * 64,
                    "replay_bytes_sha256": sha256(document).hexdigest(),
                    "network_disabled": True,
                    "credential_free": True,
                }
            )
        )

    prior = _approved_policy(target)
    scope = _scope_args(target)
    approve = (
        "approve-candidate",
        *scope,
        "--expected-revision",
        "1",
        "--review-ref",
        "sandbox-candidate-review",
        "--research-database",
        str(research),
        "--paper-session",
        "reviewed-forward",
        "--archive",
        str(archive),
        "--isolated-replay",
        str(replay),
        "--isolation-receipt",
        str(receipt),
        "--confidence",
        "0.9",
        "--regime",
        "trend_up",
    )
    attest(b'{"changed":true}')
    assert _review(*approve).returncode == 1
    original_entries = prior["strategies"]
    assert isinstance(original_entries, list)
    assert _receipt(_review("status", *scope))["roster_entry"] == original_entries[0]
    attest(original)
    approved = _receipt(_review(*approve))
    entry = approved["roster_entry"]
    assert isinstance(entry, dict) and entry["candidate_sha256"] == candidate.report_sha256
    assert _review(*approve).returncode == 1

    roster = _policy() | {"strategies": [entry]}
    policy = StrategyPolicy.from_launcher(
        json.dumps(roster).encode(),
        session_id=_SCOPE.session_id,
        account_ref=_SCOPE.account_ref,
        profile_ref=_SCOPE.profile_ref,
        native_symbols=("BTCUSDT",),
    )
    ledger = ResearchLedger(sessionmaker(engine))
    policy.require_execution_approvals(ledger, _SCOPE, ("BTCUSDT",), time_ns() // 1_000_000)
    assert policy.timings("BTCUSDT")[0].delay_hours == 1
    peer_roster = _policy(strategy_id="ts_momentum", defaults_sha256=defaults_digest("ts_momentum"), oos_score=0.01)
    peer_rows = peer_roster["strategies"]
    assert isinstance(peer_rows, list)
    plan = _owner_plan(target, roster | {"strategies": [entry, peer_rows[0]]})
    choice = plan.choices[0]
    assert choice.signal_exposure == 0.5, plan
    assert choice.funding_rate == -0.00017
    assert choice.window_end_ms == (plan.as_of_ms // HOUR_MS - 1) * HOUR_MS
    assert choice.evaluation_ref == f"sha256:{entry['evaluation_sha256']}"
    _owner_plan(target, roster, execute=True)

    restored = _receipt(
        _review(
            "rollback",
            *scope,
            "--expected-revision",
            "2",
            "--restore-revision",
            "1",
            "--review-ref",
            "sandbox-candidate-rollback",
        )
    )
    restored_entry = restored["roster_entry"]
    assert isinstance(restored_entry, dict) and "candidate_sha256" not in restored_entry
    with pytest.raises(ValueError, match="strategy_approval_unavailable"):
        policy.require_execution_approvals(ledger, _SCOPE, ("BTCUSDT",), time_ns() // 1_000_000)
    original_plan = _owner_plan(target, _policy() | {"strategies": [restored_entry]})
    assert original_plan.choices[0].signal_exposure == 1
    with engine.connect() as database:
        assert database.scalar(text("SELECT count(*) FROM testnet_strategy_approvals")) == 3
        assert database.scalar(text("SELECT count(*) FROM execution_commands WHERE state='filled'")) == 1


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_create_runtime)
