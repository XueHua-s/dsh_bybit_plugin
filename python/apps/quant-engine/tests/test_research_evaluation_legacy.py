"""Frozen original v1 canonical bytes survive schema additions and ledger round trips.

Fixtures use EvaluationReport and the process-test producer from commit
127aabcea97d321bf2f6fa9aa5fbe8e2b2767cd8, at 2026-12-02 00:00 UTC.
They are intentionally synthetic research evidence, never eligible for routing.
"""

import json
from hashlib import sha256
from pathlib import Path
from time import time_ns

import pytest
from quant_data.research_ledger import ResearchLedger
from quant_engine.bybit_strategy_policy import TestnetStrategyPolicy as StrategyPolicy
from quant_engine.research_evaluation import EvaluationReport
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from test_bybit_owner_process import _database
from test_bybit_strategy_plan_process import _policy
from test_research_approval_process import _SCOPE, _receipt, _review, _scope_args

_FIXTURES = Path(__file__).with_name("fixtures")


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("complete", "5943fae581141f6c18b3addfb34abcea15c596347a9e7a8043b89f0f74a7776f"),
        ("draft", "e301dae06092590f1f2050493ebb02e999fd47be3210b94a5c3e64a7223fbd49"),
    ],
)
def test_original_v1_canonical_bytes_and_ledger_content_addresses_are_preserved(
    tmp_path: Path,
    kind: str,
    expected: str,
) -> None:
    fixture = _FIXTURES / f"legacy_strategy_evaluation_v1_{kind}.json"
    original = fixture.read_bytes()
    assert sha256(original).hexdigest() == expected
    report = EvaluationReport.model_validate_json(original)
    assert report.canonical_json().encode("ascii") == original
    assert report.economics is None
    database = _database(tmp_path)
    recorded = _receipt(_review("record", "--database", str(database), "--report", str(fixture)))
    assert recorded["evaluation_sha256"] == expected
    exported = _receipt(_review("evaluation", "--database", str(database), "--evaluation", expected))
    expanded = tmp_path / "expanded.json"
    expanded.write_text(json.dumps(exported))
    assert _receipt(_review("record", "--database", str(database), "--report", str(expanded))) == recorded
    engine = create_engine(URL.create("sqlite", database=str(database)))
    try:
        ledger = ResearchLedger(sessionmaker(engine))
        assert ledger.evaluation(expected).encode("ascii") == original
        if kind == "draft":
            # Existing optional fields were explicitly null in the old format.
            assert json.loads(report.canonical_json())["paper"] is None
            assert json.loads(report.canonical_json())["out_of_sample"] is None
            return
        approval = ledger.append_approval(
            _SCOPE,
            "BTCUSDT",
            "sma_cross",
            expected,
            "sandbox-legacy-approved",
            time_ns() // 1_000_000,
            expected_revision=0,
        )
        status = _receipt(_review("status", *_scope_args(database)))
        assert status["state"] == "approved" and status["roster_entry"] == report.roster_entry(approval).model_dump(
            exclude_none=True
        )
        policy = StrategyPolicy.from_launcher(
            json.dumps(_policy() | {"strategies": [status["roster_entry"]]}).encode(),
            session_id=_SCOPE.session_id,
            account_ref=_SCOPE.account_ref,
            profile_ref=_SCOPE.profile_ref,
            native_symbols=("BTCUSDT",),
        )
        with pytest.raises(ValueError, match="strategy_economics_missing|strategy_evaluation_implementation_mismatch"):
            policy.require_execution_approvals(ledger, _SCOPE, ("BTCUSDT",), time_ns() // 1_000_000)
    finally:
        engine.dispose()
