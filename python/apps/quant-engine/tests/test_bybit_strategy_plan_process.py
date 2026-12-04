"""Test strategy allocation through the native owner process and installed wire shapes."""

import asyncio
import json
import os
import subprocess
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from alembic import command
from quant_data.migrations import migration_config, upgrade_sqlite
from quant_data.models import AccountSession
from quant_data.native_strategy_activation import STRATEGY_ACTIVATION_REVISION, StrategyFocus
from quant_data.native_strategy_store import NativeStrategyStore
from quant_data.reconciliation_store import ReconciliationRecord, ReconciliationStore
from quant_engine.bybit_owner_bootstrap import main
from quant_engine.bybit_strategy_plan import StrategyPlanUnavailable, closed_candle_snapshot
from quant_engine.bybit_strategy_plan import TestnetStrategyPlan as StrategyPlan
from quant_engine.bybit_strategy_plan import TestnetStrategyPlanner as StrategyPlanner
from quant_engine.bybit_strategy_policy import TestnetStrategyPolicy as StrategyPolicy
from quant_engine.research_evaluation import defaults_digest
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, CredentialResolver
from quant_execution.bybit_klines import HOUR_MS, KLINE_PATH, WINDOW, parse_closed_klines
from quant_execution.bybit_native_market import NativeStressMarket
from quant_execution.bybit_preflight import ProviderUnavailable
from sqlalchemy import create_engine, text, update
from sqlalchemy.orm import sessionmaker
from test_bybit_emergency_control import _control, _state
from test_bybit_operator_order import _create_runtime, _create_stream, _OrderTransport
from test_bybit_owner_process import _COLD_START_TIMEOUT_SECONDS, _database, _drain_until_shutdown, _process, _until
from test_paper_capability_process import fetch_capability, free_port

_SESSION = "owner-fixture-session"
_PLAN = "/api/v1/testnet/strategy-plan"
_DEFAULTS_SHA = "5ec49f9c74fba458decb1389b6bd10af00a185d1a1584614b109aa0be55efa50"


def _window(end_ms: int) -> list[list[str]]:
    rows = []
    for offset in range(WINDOW):
        opened = 9_000 + offset * 2
        stamp = end_ms - (WINDOW - offset) * HOUR_MS
        rows.append([str(stamp), str(opened), str(opened + 2), str(opened - 1), str(opened + 1), "1.0", "9000"])
    return list(reversed(rows))


class _StrategyTransport(_OrderTransport):
    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        if not url.endswith(KLINE_PATH):
            return super().get(url, query, headers, timeout_seconds)
        assert url == "https://api-testnet.bybit.com" + KLINE_PATH and not headers and timeout_seconds <= 3
        params = parse_qs(query)
        assert params["category"] == ["linear"] and params["symbol"] == ["BTCUSDT"]
        assert params["interval"] == ["60"] and params["limit"] == [str(WINDOW)]
        end = int(params["end"][0]) + 1
        assert int(params["start"][0]) == end - HOUR_MS * WINDOW
        result = {"category": "linear", "symbol": "BTCUSDT", "list": _window(end)}
        return json.dumps({"retCode": 0, "result": result}).encode()


def _provider(resolver: CredentialResolver) -> BybitReadOnlyProvider:
    return BybitReadOnlyProvider(resolver, _StrategyTransport())


def _policy(**strategy_overrides: object) -> dict[str, object]:
    return {
        "environment": "testnet",
        "session_id": _SESSION,
        "profile_ref": "fixture-profile",
        "account_ref": "fixture-account",
        "format_version": 1,
        "max_gross_exposure": 0.25,
        "max_single_exposure": 0.1,
        "minimum_confidence": 0.8,
        "max_turnover": 0.12,
        "strategies": [
            {
                "symbol": "BTCUSDT",
                "strategy_id": "sma_cross",
                "version": "0.1.0",
                "approval_ref": "sandbox-review",
                "defaults_sha256": _DEFAULTS_SHA,
                "evaluation_sha256": "a" * 64,
                "evaluated_at_ms": time.time_ns() // 1_000_000,
                "oos_score": 0.5,
                "confidence": 0.9,
                "expected_cost_bps": 25.0,
                "out_of_sample_samples": 160,
                "regimes": ["trend_up"],
                **strategy_overrides,
            }
        ],
    }


@pytest.mark.parametrize(
    "strategy, error",
    [
        ({"defaults_sha256": "0" * 64}, "configuration_mismatch"),
        ({"version": "0.0.1"}, "scope_invalid"),
        ({"symbol": "ETHUSDT"}, "scope_invalid"),
        ({"approval_ref": "fixture-approval:synthetic"}, "scope_invalid"),
    ],
)
def test_policy_rejects_versions_and_configurations_outside_the_launcher_scope(
    strategy: dict[str, object], error: str
) -> None:
    with pytest.raises(ValueError, match=error):
        StrategyPolicy.from_launcher(
            json.dumps(_policy(**strategy)).encode(),
            session_id=_SESSION,
            account_ref="fixture-account",
            profile_ref="fixture-profile",
            native_symbols=("BTCUSDT",),
        )


def test_strategy_plan_binds_operator_roster_public_closes_reconciliation_and_entry_latch(tmp_path: Path) -> None:
    database = _database(tmp_path)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bqsp-", dir=Path("/tmp").resolve()) as directory:
        endpoint = Path(directory) / "private" / "testnet.sock"
        with (
            _process(
                database,
                "--native-symbol",
                "BTCUSDT",
                "--status-capability-socket",
                str(endpoint),
                "--status-port",
                str(port),
                order=_policy(),
                action_flag="--strategy-policy-fd",
                script=__file__,
            ) as worker,
            httpx.Client(base_url=origin, trust_env=False, timeout=2) as client,
        ):
            _until(
                worker,
                lambda row: row.get("equity_history_ready") is True and row.get("native_node_state") == "connected",
                timeout=_COLD_START_TIMEOUT_SECONDS,
            )
            capability = fetch_capability(endpoint, _SESSION, origin, environment="testnet")
            headers = {"Authorization": "Bearer " + capability}
            with _drain_until_shutdown(worker) as captured:
                assert client.get(_PLAN, params={"symbol": "BTCUSDT"}).status_code == 401
                assert (
                    client.get(_PLAN, params={"symbol": "BTCUSDT"}, headers={**headers, "Origin": origin}).status_code
                    == 403
                )
                assert client.get(_PLAN, params={"symbol": "ETHUSDT"}, headers=headers).status_code == 503
                response = client.get(_PLAN, params={"symbol": "BTCUSDT"}, headers=headers)
                assert response.status_code == 200
                plan = response.json()
                assert plan["session_id"] == _SESSION and plan["entry_revision"] == 0
                assert plan["gross_exposure"] == 0.1 and plan["turnover"] == 0.1
                assert plan["choices"][0]["strategy_id"] == "sma_cross"
                assert plan["choices"][0]["regime"] == "trend_up"
                assert plan["choices"][0]["evaluation_ref"] == "sha256:" + "a" * 64
                assert "adjustment" not in plan["choices"][0]
                regime = plan["choices"][0]["regime_evidence"]
                assert regime["candle_sha256"] == plan["choices"][0]["candle_sha256"]
                assert regime["window_end_ms"] == plan["choices"][0]["window_end_ms"]
                assert 0 <= plan["as_of_ms"] - regime["quote_observed_at_ms"] <= 3_000
                assert 0 <= regime["spread_bps"] < 1 and regime["top_of_book_minimum_multiple"] > 1
                assert plan["changes"][0]["steps"] == [
                    {"target_exposure": 0.1, "delta_exposure": 0.1, "phase": "increase"}
                ]
                selection = "/api/v1/strategies/select"
                body = {"symbols": ["BTCUSDT"]}
                assert client.post(selection, json=body).status_code == 401
                assert (
                    client.post(selection, json={"symbols": ["BTCUSDT", "BTCUSDT"]}, headers=headers).status_code == 422
                )
                selected = client.post(selection, json=body, headers=headers)
                assert selected.status_code == 200
                assert selected.json()["choices"][0]["evaluation_ref"] == plan["choices"][0]["evaluation_ref"]
                _host_read(origin, endpoint, "strategy")
                _state(_control(database, "freeze", "--request-id", "strategy-fixture-freeze"), "freeze")
                assert client.get(_PLAN, params={"symbol": "BTCUSDT"}, headers=headers).status_code == 503
                assert client.post(selection, json=body, headers=headers).status_code == 503
                _host_read(origin, endpoint, "strategy-frozen")
            output, errors = captured.result()
            assert worker.returncode == 0 and not errors and capability.encode() not in output
        assert not endpoint.exists()


def _host_read(origin: str, endpoint: Path, mode: str) -> None:
    if os.environ.get("BYBIT_QUANT_TESTNET_HOST_PROBE") != "1":
        return
    result = subprocess.run(
        ["node", "apps/dsh-plugin/test/testnet-observation-process.ts", origin, str(endpoint), _SESSION, mode],
        cwd=Path(__file__).resolve().parents[4],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode()


def test_native_strategy_plan_restores_the_incumbent_and_filters_low_confidence(tmp_path: Path) -> None:
    database = _database(tmp_path)
    engine = create_engine(f"sqlite:///{database}")
    sessions = sessionmaker(engine)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    initial_plan: StrategyPlan | None = None
    with tempfile.TemporaryDirectory(prefix="bqsr-", dir=Path("/tmp").resolve()) as directory:
        endpoint = Path(directory) / "private" / "testnet.sock"
        for confidence in (0.7, 0.95):
            roster = _policy()
            strategies = roster["strategies"]
            assert isinstance(strategies, list)
            challenger = _policy(
                strategy_id="ema_cross",
                defaults_sha256=defaults_digest("ema_cross"),
                evaluation_sha256="b" * 64,
                oos_score=0.9,
                confidence=confidence,
            )["strategies"]
            assert isinstance(challenger, list)
            strategies.extend(challenger)
            with (
                _process(
                    database,
                    "--native-symbol",
                    "BTCUSDT",
                    "--status-capability-socket",
                    str(endpoint),
                    "--status-port",
                    str(port),
                    order=roster,
                    action_flag="--strategy-policy-fd",
                    script=__file__,
                ) as worker,
                httpx.Client(base_url=origin, trust_env=False, timeout=2) as client,
            ):
                _until(
                    worker,
                    lambda row: row.get("equity_history_ready") is True and row.get("native_node_state") == "connected",
                    timeout=_COLD_START_TIMEOUT_SECONDS,
                )
                with _drain_until_shutdown(worker) as captured:
                    capability = fetch_capability(endpoint, _SESSION, origin, environment="testnet")
                    response = client.post(
                        "/api/v1/strategies/select",
                        json={"symbols": ["BTCUSDT"]},
                        headers={"Authorization": "Bearer " + capability},
                    )
                    assert response.status_code == 200
                    plan = StrategyPlan.model_validate_json(response.content)
                    assert plan.choices[0].strategy_id == "sma_cross"
                _, errors = captured.result()
                assert worker.returncode == 0 and not errors
            if initial_plan is None:
                # Only the current schema runs an owner. Build the legacy ledger as data,
                # then upgrade and restart that same ledger to test real restoration.
                binding = ReconciliationStore(sessions).account_session(_SESSION)
                engine.dispose()
                database = tmp_path / "legacy-selection.sqlite"
                engine = create_engine(f"sqlite:///{database}")
                with engine.connect() as connection:
                    config = migration_config()
                    config.attributes["connection"] = connection
                    command.upgrade(config, STRATEGY_ACTIVATION_REVISION)
                sessions = sessionmaker(engine)
                ReconciliationStore(sessions).open_session(
                    _SESSION,
                    binding.account_ref,
                    binding.config_fingerprint,
                    expected_uid=binding.expected_uid,
                )
                with engine.begin() as connection:
                    connection.execute(
                        update(AccountSession)
                        .where(AccountSession.id == _SESSION)
                        .values(generation=plan.generation, reconciliation_revision=plan.reconciliation_revision)
                    )
                native = NativeStrategyStore(sessions, _SESSION)
                native.enqueue(
                    "retained-plan",
                    ("BTCUSDT",),
                    grant_id="previous-sandbox-grant",
                    grant_digest="a" * 64,
                    generation=plan.generation,
                    entry_revision=plan.entry_revision,
                    expires_at_ns=time.time_ns() + 1_000_000_000,
                    max_attempts=1,
                )
                assert native.claim(plan.generation) is not None
                legacy = plan.model_dump_json(exclude={"choices": {"__all__": {"regime_evidence"}}})
                assert StrategyPlan.model_validate_json(legacy).choices[0].regime_evidence is None
                native.record_plan("retained-plan", legacy)
                native.finish("retained-plan", "refused", "strategy_no_eligible_transition")
                initial_plan = plan
                engine.dispose()
                upgrade_sqlite(database)
                with engine.connect() as connection:
                    assert connection.scalar(text("SELECT plan_json FROM native_strategy_requests")) == legacy
                    assert connection.scalar(text("SELECT generation FROM native_strategy_requests")) == plan.generation
                    assert connection.scalar(text("SELECT count(*) FROM native_protection_events")) == 0
            else:
                assert plan.generation > initial_plan.generation
                assert plan.choices[0].reason == "cooldown_or_hysteresis"
    assert initial_plan is not None
    with engine.connect() as db:
        assert db.execute(text("SELECT strategy_id, selected_at_ms FROM native_strategy_selections")).one() == (
            "sma_cross",
            initial_plan.as_of_ms,
        )
        assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 0
    engine.dispose()


def test_candle_digest_is_canonical_and_shifted_open_window_is_rejected() -> None:
    end = 450_000 * HOUR_MS
    rows = _window(end)
    envelope = {"category": "linear", "symbol": "BTCUSDT", "list": rows}
    digest = parse_closed_klines(envelope, "BTCUSDT", end).digest
    rows[0][5] = "1.00"
    assert parse_closed_klines(envelope, "BTCUSDT", end).digest == digest
    rows[0][0] = str(end)
    with pytest.raises(ProviderUnavailable, match="unaligned"):
        parse_closed_klines(envelope, "BTCUSDT", end)


def test_planner_cannot_complete_after_freeze_and_resume_during_market_read() -> None:
    class Unused:
        def resolve(self, profile_ref: str) -> None:
            raise AssertionError("public candle read accessed credentials")

        def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket:
            raise AssertionError("superseded cycle reached native planning")

    policy = StrategyPolicy.from_launcher(
        json.dumps(_policy()).encode(),
        session_id=_SESSION,
        account_ref="fixture-account",
        profile_ref="fixture-profile",
        native_symbols=("BTCUSDT",),
    )
    planner = StrategyPlanner(policy, _provider(Unused()), Unused())
    snapshot = ReconciliationRecord(_SESSION, 1, 1, "a" * 64, {}, (), (), (), True, None, time.time_ns())
    revisions = iter((0, 2))
    with pytest.raises(StrategyPlanUnavailable, match="fence_changed"):
        asyncio.run(planner.plan(("BTCUSDT",), lambda: (next(revisions), snapshot)))


def test_explicit_activation_filters_exact_evaluation_without_falling_back() -> None:
    policy = StrategyPolicy.from_launcher(
        json.dumps(_policy()).encode(),
        session_id=_SESSION,
        account_ref="fixture-account",
        profile_ref="fixture-profile",
        native_symbols=("BTCUSDT",),
    )
    now_ms = time.time_ns() // 1_000_000
    end = now_ms // HOUR_MS * HOUR_MS
    window = parse_closed_klines({"category": "linear", "symbol": "BTCUSDT", "list": _window(end)}, "BTCUSDT", end)
    market = closed_candle_snapshot(window, 0.0)
    approved = StrategyFocus("sma_cross", "0.1.0", "a" * 64)
    assert policy.select("BTCUSDT", market, now_ms, focus=approved).strategy_id == "sma_cross"
    expired_evidence = StrategyFocus("sma_cross", "0.1.0", "f" * 64)
    result = policy.select("BTCUSDT", market, now_ms, focus=expired_evidence)
    assert result.strategy_id is None and result.signal is None


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_create_runtime)
