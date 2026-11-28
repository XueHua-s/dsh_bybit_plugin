"""Native admission and observer-only paper dashboard evidence."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from time import time_ns

import pytest
from fastapi.testclient import TestClient
from quant_data.admission_contracts import PositionSnapshot, ReservationSnapshot, SessionSnapshot
from quant_data.commands import Side
from quant_data.paper_equity import UTC_DAY_MS, PaperEquityReference
from quant_engine import paper_risk_read
from quant_engine.paper_admission import PaperAdmission
from quant_engine.paper_api import create_paper_app
from quant_engine.paper_config import Capability
from quant_engine.paper_context import risk_context
from quant_engine.paper_risk_mark import MS, mark_book
from quant_execution.paper_models import InstrumentSnapshot, PaperSnapshot
from quant_risk.evaluator import evaluate
from quant_risk.models import OrderIntent
from test_admission import config_at, proposal, settled

RISK = "/api/v1/trading/risk"


def test_observe_scope_reads_live_risk_and_protected_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = config_at(tmp_path)
    capability = Capability(b"fixture-observer-capability-00001", config.session_id, frozenset({"observe"}))
    headers = {"Authorization": "Bearer " + capability.token.decode()}
    service = PaperAdmission(config)
    with TestClient(create_paper_app(config, capability, service=service)) as client:
        assert client.get(RISK).status_code == 401
        assert client.get(RISK, headers={**headers, "Origin": "http://localhost"}).status_code == 403
        session = {"environment": "internal_paper", "session_id": config.session_id}
        assert client.post("/api/v1/trading/start", headers=headers, json=session).status_code == 403
        empty = client.get(RISK, headers=headers).json()
        assert empty["source"] == "synthetic_native"
        assert empty["exposure"] is None
        assert empty["reference"]["peak_equity_usdt"] == "10000"

        assert client.portal is not None and client.portal.call(service.start).ready
        first = client.portal.call(service.submit, proposal("filled"))
        assert client.portal.call(settled, service, first.id).state.value == "filled"
        rejected = client.portal.call(service.submit, proposal("rejected", quantity="0.1"))
        assert rejected.state.value == "risk_rejected"
        risk = client.get(RISK, headers=headers).json()
        assert risk["reconciliation_complete"]
        assert risk["limits"]["max_daily_loss_fraction"] == "0.05"
        assert risk["exposure"]["position_count"] == 1
        assert risk["exposure"]["gross_position_usdt"] == risk["exposure"]["net_position_usdt"] == "50"
        assert Decimal(risk["exposure"]["daily_loss_usdt"]) > 0
        assert risk["exposure"]["daily_loss_usdt"] == risk["exposure"]["drawdown_usdt"]
        assert risk["events"][0]["kind"] == "risk_rejection"
        assert risk["events"][0]["symbol"] == "BTCUSDT"
        assert "max_order_size" in risk["events"][0]["reasons"]

        with monkeypatch.context() as simulated_clock:
            simulated_clock.setattr(
                paper_risk_read, "time_ns", lambda: time_ns() + 2 * config.policy.snapshot_ttl_ms * MS
            )
            stale = client.get(RISK, headers=headers).json()
        assert stale["valuation_time_ms"] is None
        assert stale["exposure"] is None
        assert stale["reference"] == risk["reference"]
        assert stale["events"] == risk["events"]

    with TestClient(create_paper_app(config, capability)) as client:
        protected = client.get(RISK, headers=headers).json()
        assert protected["protected"] and protected["exposure"] is None
        assert protected["reference"] == risk["reference"]
        assert protected["events"][0]["kind"] == "protection"
        assert protected["events"][0]["at_ms"] is None
        assert protected["events"][0]["code"] == "restart_requires_reconciliation"


def test_conservative_mark_includes_reservations_and_requires_each_active_quote(tmp_path: Path) -> None:
    config = config_at(tmp_path)
    now = UTC_DAY_MS * 20_000 * MS
    bid, ask = Decimal("49999.9"), Decimal(50000)
    quantity = Decimal("0.001")
    depth = Decimal("0.1")
    native = PaperSnapshot(
        "running",
        "SIM-001",
        Decimal(10000),
        Decimal(10000),
        -quantity,
        (),
        True,
        1,
        False,
        "probe",
        now,
        bid,
        ask,
        depth,
        depth,
        equity=Decimal(10000),
        available_equity=Decimal(10000),
        snapshot_timestamp_ns=now,
        instruments=(InstrumentSnapshot("BTCUSDT", now, bid, ask, depth, depth, -quantity),),
    )
    durable = SessionSnapshot(
        config.session_id,
        config.session_id,
        "test-owner",
        0,
        False,
        None,
        Decimal(10000),
        (PositionSnapshot("BTCUSDT", -quantity, Decimal(49000)),),
        (ReservationSnapshot("command", "BTCUSDT", Side.BUY, quantity, Decimal(51000)),),
        None,
    )
    mark = mark_book(config, durable, native, now)
    assert mark.fresh and mark.equity == 9999 and mark.net_position == -50
    assert mark.positions[0].notional == 50 and mark.reservations[0].notional == 51
    stale = replace(native.instruments[0], market_timestamp_ns=now - (config.policy.snapshot_ttl_ms + 1) * MS)
    assert not mark_book(config, durable, replace(native, instruments=(stale,)), now).fresh

    intent = OrderIntent("next", "BTCUSDT", "BUY", quantity, ask, Decimal(1))
    policy = replace(config.policy, max_daily_loss_fraction=Decimal("0.01"), max_drawdown_fraction=Decimal("0.01"))
    day = native.snapshot_timestamp_ns // MS
    stressed = replace(mark, equity=Decimal(9800), available_margin=Decimal(9800))
    previous = PaperEquityReference(day - 1, Decimal(10100), Decimal(10100), Decimal(9900))
    reference = previous.advance(stressed.equity, day)
    context = risk_context(config, durable, native, intent, day, Decimal(0), Decimal(0), stressed, reference)
    assert context.equity_loss_window is not None
    assert context.equity_loss_window.daily_reference == 9900
    assert {"max_daily_loss", "max_drawdown"} <= set(evaluate(intent, context, policy).reasons)
    missing = risk_context(config, durable, native, intent, day, Decimal(0), Decimal(0), stressed, None)
    assert "reconciliation_required" in evaluate(intent, missing, policy).reasons
