"""The collector observes committed strategy phases from its own account generation."""

from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from test_runtime_order_metrics import _database

from quant_data.native_strategy_store import NativeStrategyStore, read_native_strategy_phase
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_store import ReconciliationStore


def test_strategy_phase_tracks_reversal_and_fences_old_generations(tmp_path: Path) -> None:
    database = _database(tmp_path)
    engine = create_engine(f"sqlite:///{database}")
    try:
        sessions = sessionmaker(engine)
        owners = ReconciliationStore(sessions)
        mainnet = ReconciliationStore(sessions, environment=ReconciliationEnvironment.MAINNET)
        owner = owners.open_session("strategy-session", "account-alias", "a" * 64, expected_uid="42")
        mainnet.open_session("mainnet-account", "mainnet-alias", "b" * 64, expected_uid="43")
        queue = NativeStrategyStore(sessions, owner.session_id, reversals=True)

        def phase(generation: int = owner.generation) -> str | None:
            return read_native_strategy_phase(database, owner.session_id, generation)

        assert phase() == "idle"
        assert read_native_strategy_phase(database, "mainnet-account", 0) is None
        assert read_native_strategy_phase(tmp_path / "missing.sqlite", owner.session_id, 0) is None
        assert not (tmp_path / "missing.sqlite").exists()
        queue.enqueue(
            "first-request",
            ("BTCUSDT",),
            grant_id="first-grant",
            grant_digest="c" * 64,
            generation=owner.generation,
            entry_revision=0,
            expires_at_ns=10_000,
            max_attempts=2,
        )
        assert phase() == "queued"
        assert queue.claim(owner.generation) is not None
        assert phase() == "evaluating"
        queue.record_plan("first-request", "{}")
        queue.stage_reversal("first-request", "BTCUSDT", Decimal("0.05"))
        queue.finish("first-request", "awaiting_close", None)
        assert phase() == "awaiting_close"
        queue.record_reverse_plan("first-request", "{}")
        assert phase() == "evaluating_reverse"

        current = owners.begin_generation(owner.session_id, owner.generation)
        assert queue.get("first-request") is not None
        assert phase() is None and phase(current.generation) == "idle"
        assert read_native_strategy_phase(database, "other-session", current.generation) is None
    finally:
        engine.dispose()
