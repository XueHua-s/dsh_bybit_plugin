"""Native risk uses the signed account book even if proposed estimates omit exposure."""

from dataclasses import replace
from decimal import Decimal

import pytest
from quant_data.commands import LedgerConflict
from quant_data.native_risk_book import NativeReservation, NativeRiskBook
from quant_data.reconciliation_contracts import AccountSessionRecord, ReconciliationEnvironment, ReconciliationRecord
from quant_data.risk_observation import ObservedRiskEvent
from quant_engine import native_risk_observation
from quant_engine.bybit_session import BybitAccountSession, BybitSessionUnavailable
from quant_engine.native_risk_context import bind_native_context
from quant_engine.native_risk_observation import _exposure, native_risk_view
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding
from quant_risk.models import AccountSnapshot, Exposure, MarketSnapshot, OrderIntent, RiskContext
from sqlalchemy.orm import sessionmaker

_NOW_NS = 10_000_000_000
_NOW_MS = 10_000
_D = Decimal


def _context() -> RiskContext:
    intent = OrderIntent("request", "BTCUSDT", "BUY", _D(1), _D(101), _D(1))
    market = MarketSnapshot(
        "BTCUSDT",
        intent,
        _NOW_MS,
        _D(95),
        _D(101),
        _D(101),
        _D(1000),
        _D(0),
        _D("0.5"),
        _D("0.01"),
        _D(1),
        _D("0.01"),
        _D(25),
        _D(5),
    )
    return RiskContext(
        "session:0:1",
        _NOW_MS,
        _NOW_MS,
        _NOW_MS,
        0,
        AccountSnapshot("account", "testnet", _NOW_MS, _D(999), _D(998), _D(1000), _D(0), _D(1000), True, True, True),
        market,
        (),
        (),
        (),
        False,
    )


def _book(*, reservation: bool = False) -> NativeRiskBook:
    positions = [
        {
            "event_id": "position-long",
            "symbol": "BTCUSDT",
            "side": "BUY",
            "quantity": "1",
            "mark_price": "110",
            "liquidation_price": "47.5",
            "leverage": "2",
            "risk_observed_at_ns": _NOW_NS - 1_000_000,
        }
    ]
    wallet = {
        "risk_equity_usdt": "500",
        "risk_available_margin_usdt": "25",
        "observed_at_ns": _NOW_NS - 2_000_000,
        "performance_sample": {"observed_at_ms": _NOW_MS - 2, "cash_usdt": "490", "equity_usdt": "500"},
        "performance_checkpoint": {
            "index_usdt": "110",
            "high_water_usdt": "125",
            "daily_index_usdt": "120",
            "daily_reference_usdt": "200",
        },
    }
    reservations: tuple[NativeReservation, ...] = ()
    orders: list[dict[str, object]] = []
    if reservation:
        reservations = (NativeReservation("reserved", "test-client", "BTCUSDT", "buy", _D("1.5"), _D(100), _NOW_NS),)
        orders.append(
            {
                "client_order_id": "test-client",
                "venue_order_id": "test-order",
                "status": "PARTIALLY_FILLED",
                "symbol": "BTCUSDT",
                "side": "BUY",
                "quantity": "2",
                "filled_quantity": "0.5",
                "timestamp_ns": _NOW_NS - 1_000_000,
            }
        )
    snapshot = ReconciliationRecord("session", 0, 1, "c" * 64, wallet, positions, orders, [], True, None, _NOW_NS)
    return NativeRiskBook(snapshot, reservations, _NOW_NS - 5_000_000, "d" * 64)


def test_signed_positions_and_cash_replace_unbound_estimates() -> None:
    book = _book(reservation=True)
    signed_long = book.reconciliation.positions
    assert isinstance(signed_long, list)
    short = {
        **signed_long[0],
        "event_id": "position-short",
        "side": "SELL",
        "mark_price": "100",
        "liquidation_price": "202",
    }
    book = replace(book, reconciliation=replace(book.reconciliation, positions=[*signed_long, short]))
    context = replace(
        _context(),
        reservations=(Exposure("reserved", "BTCUSDT", _D(1), _D(5), _D("0.4"), _NOW_MS),),
    )
    bound = bind_native_context(context, book)
    assert (bound.account.equity, bound.account.available_margin, bound.account.observed_at_ms) == (
        _D(500),
        _D(25),
        9998,
    )
    assert bound.positions == (
        Exposure("position-long", "BTCUSDT", _D(110), _D(2), _D("0.5"), 9999),
        Exposure("position-short", "BTCUSDT", _D(101), _D(2), _D(1), 9999),
    )
    assert bound.reservations == (Exposure("reserved", "BTCUSDT", _D("151.5"), _D(1), _D("0.4"), _NOW_MS),)
    assert bound.last_trade_at_ms == 9999
    assert bound.equity_loss_window is not None
    assert bound.equity_loss_window.daily_loss == _D(10)
    assert bound.equity_loss_window.drawdown_loss == _D(15)


@pytest.mark.parametrize("status", ["PARTIALLY_FILLED", "UNTRIGGERED", "TRIGGERED"])
def test_unmanaged_venue_order_blocks_admission(status: str) -> None:
    booked = _book(reservation=True)
    reports = booked.reconciliation.orders
    assert isinstance(reports, list)
    current = replace(booked.reconciliation, orders=[{**reports[0], "status": status}])
    with pytest.raises(BybitSessionUnavailable, match="native_open_order_unreserved"):
        bind_native_context(_context(), replace(booked, reservations=(), reconciliation=current))


def test_risk_display_keeps_signed_exposure_and_loss_evidence() -> None:
    snapshot = _book().reconciliation
    positions = snapshot.positions
    assert isinstance(positions, list)
    hedge = {**positions[0], "side": "SELL", "quantity": "0.011", "mark_price": "12.3456789"}
    exposure = _exposure(replace(snapshot, positions=[*positions, hedge]), _D("1.01"), now_ns=_NOW_NS)
    assert exposure is not None
    assert exposure.gross_position_usdt == "110.1358024679"
    assert exposure.net_position_usdt == "109.8641975321"
    assert (exposure.equity_usdt, exposure.daily_loss_usdt, exposure.drawdown_usdt, exposure.reserved_usdt) == (
        "500",
        "10",
        "15",
        "1.01",
    )
    assert _exposure(replace(snapshot, positions=[{**positions[0], "mark_price": None}]), None, now_ns=_NOW_NS) is None
    assert _exposure(snapshot, None, now_ns=_NOW_NS + 30_000_000_000) is None
    unavailable = _exposure(replace(snapshot, wallet=None), None, now_ns=_NOW_NS)
    assert unavailable is not None and unavailable.gross_position_usdt == "110" and unavailable.equity_usdt is None


def test_risk_display_withholds_exposure_if_reconciliation_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    session = BybitAccountSession(
        sessionmaker(),
        session_id="session",
        account_ref="account",
        binding=ProfileBinding("profile", "101", None, "testnet", "linear", BybitRestEndpoint.TESTNET.value),
        config_fingerprint="b" * 64,
        environment=ReconciliationEnvironment.TESTNET,
    )
    account = AccountSessionRecord(
        "session", "testnet", "account", "101", "linear", 0, "ready", False, None, 1, "b" * 64
    )

    def activity(record: ReconciliationRecord | None) -> tuple[tuple[ObservedRiskEvent, ...], Decimal | None]:
        if record is not None:
            raise LedgerConflict("risk observation changed")
        return (ObservedRiskEvent(_NOW_NS, "emergency", "freeze_new"),), None

    monkeypatch.setattr(native_risk_observation, "time_ns", lambda: _NOW_NS)
    monkeypatch.setattr(session, "risk_activity", activity)
    monkeypatch.setattr(session, "snapshot", lambda: replace(account, reconciliation_revision=2))
    view = native_risk_view(session, account, _book().reconciliation, protected=False, policy=None)
    assert view.reconciliation_revision == 2
    assert view.protected and not view.reconciliation_complete
    assert view.exposure is None and view.valuation_time_ms is None
    assert [event.code for event in view.events] == ["freeze_new"]


def test_booked_order_remainder_must_match_joined_report() -> None:
    booked = _book(reservation=True)
    wrong = replace(booked.reservations[0], remaining_quantity=_D(2))
    with pytest.raises(BybitSessionUnavailable, match="native_order_reservation_mismatch"):
        bind_native_context(_context(), replace(booked, reservations=(wrong,)))


def test_known_pending_order_requires_a_risk_estimate() -> None:
    with pytest.raises(BybitSessionUnavailable, match="native_reservation_estimate_missing"):
        bind_native_context(_context(), _book(reservation=True))


def test_existing_position_without_liquidation_evidence_cannot_be_ignored() -> None:
    booked = _book()
    unvalued = {"event_id": "existing", "symbol": "BTCUSDT", "side": "BUY", "quantity": "1"}
    with pytest.raises(BybitSessionUnavailable, match="native_position_risk_unavailable"):
        bind_native_context(
            _context(), replace(booked, reconciliation=replace(booked.reconciliation, positions=[unvalued]))
        )


def test_available_usd_alone_does_not_supply_usdt_risk_capital() -> None:
    booked = _book()
    wallet = {"total_equity_usd": "1000", "available_margin_usd": "900", "observed_at_ns": _NOW_NS}
    with pytest.raises(BybitSessionUnavailable, match="native_risk_capital_unavailable"):
        bind_native_context(_context(), replace(booked, reconciliation=replace(booked.reconciliation, wallet=wallet)))


def test_signed_capital_alone_does_not_supply_loss_history() -> None:
    booked = _book()
    wallet = {"risk_equity_usdt": "1000", "risk_available_margin_usdt": "900", "observed_at_ns": _NOW_NS}
    with pytest.raises(BybitSessionUnavailable, match="native_loss_history_unavailable"):
        bind_native_context(_context(), replace(booked, reconciliation=replace(booked.reconciliation, wallet=wallet)))
