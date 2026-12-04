"""Bind native risk decisions to signed balances, positions and durable obligations."""

import re
from dataclasses import dataclass, replace
from decimal import ROUND_FLOOR, Context, Decimal, localcontext

from quant_data.equity_history import EquityCheckpoint, EquitySample
from quant_data.native_risk_book import NativeReservation, NativeRiskBook
from quant_data.native_valuation import reservation_notional
from quant_data.order_report import TERMINAL_ORDER_STATES, WORKING_ORDER_STATES
from quant_data.reconciliation_store import ReconciliationRecord
from quant_portfolio import PositionExposure
from quant_risk.models import EquityLossWindow, Exposure, MarketSnapshot, RiskContext

from .bybit_session import BybitSessionUnavailable

_NUMBER = re.compile(r"[0-9]{1,30}(?:\.[0-9]{1,18})?\Z")
_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT\Z")
_NANOSECONDS_PER_MILLISECOND = 1_000_000
_DISTANCE_PLACES = Decimal("0.000000000000000001")


@dataclass(frozen=True)
class NativeCapital:
    equity: Decimal
    available: Decimal
    loss: EquityLossWindow


@dataclass(frozen=True)
class NativePositionRisk:
    reference: str
    symbol: str
    side: str
    quantity: Decimal
    mark: Decimal
    liquidation: Decimal
    leverage: Decimal
    observed_at_ms: int


def native_capital(book: NativeRiskBook) -> NativeCapital:
    return reconciled_capital(book.reconciliation)


def reconciled_capital(snapshot: ReconciliationRecord) -> NativeCapital:
    wallet = snapshot.wallet
    if not isinstance(wallet, dict):
        raise BybitSessionUnavailable("native_risk_capital_unavailable")
    equity = _amount(wallet.get("risk_equity_usdt"), "native_risk_capital_unavailable", positive=True)
    available = _amount(wallet.get("risk_available_margin_usdt"), "native_risk_capital_unavailable")
    if available > equity:
        raise BybitSessionUnavailable("native_risk_capital_invalid")
    wallet_observed_ms = _stamp(wallet.get("observed_at_ns")) // _NANOSECONDS_PER_MILLISECOND

    with localcontext(Context(prec=100, rounding=ROUND_FLOOR)):
        loss_window = _loss_window(wallet, wallet_observed_ms)
    return NativeCapital(equity, available, loss_window)


def native_position_risks(book: NativeRiskBook) -> tuple[NativePositionRisk, ...]:
    return tuple(_position_facts(row) for row in _reports(book.reconciliation.positions))


def portfolio_positions(snapshot: ReconciliationRecord, now_ms: int) -> tuple[PositionExposure, ...]:
    """Return signed weights from the same account projection, without pending venue orders."""
    equity, facts = portfolio_basis(snapshot, now_ms)
    positions: list[PositionExposure] = []
    with localcontext(Context(prec=100)):
        for item in facts:
            weight = item.quantity * item.mark / equity
            if weight > 1:
                raise BybitSessionUnavailable("strategy_portfolio_leverage_unsupported")
            positions.append(PositionExposure(item.symbol, float(weight if item.side == "BUY" else -weight)))
    return tuple(positions)


def portfolio_basis(snapshot: ReconciliationRecord, now_ms: int) -> tuple[Decimal, tuple[NativePositionRisk, ...]]:
    capital = reconciled_capital(snapshot)
    if not 0 <= now_ms - capital.loss.observed_at_ms <= 30_000 or capital.available <= 0 or not snapshot.complete:
        raise BybitSessionUnavailable("strategy_portfolio_capital_unavailable")
    _verify_order_coverage(snapshot.orders, ())
    positions = tuple(_position_facts(row) for row in _reports(snapshot.positions))
    if any(not 0 <= now_ms - item.observed_at_ms <= 30_000 for item in positions):
        raise BybitSessionUnavailable("strategy_portfolio_position_stale")
    return capital.equity, positions


def native_last_trade_at_ms(book: NativeRiskBook) -> int:
    snapshot = book.reconciliation
    with localcontext(Context(prec=100, rounding=ROUND_FLOOR)):
        last_venue_activity = _verify_order_coverage(snapshot.orders, book.reservations)
        for execution in _reports(snapshot.executions):
            last_venue_activity = max(last_venue_activity, _stamp(execution.get("timestamp_ns")))
    return (
        max(book.last_approved_at_ns, book.last_private_activity_ns, last_venue_activity)
        // _NANOSECONDS_PER_MILLISECOND
    )


def bind_native_context(context: RiskContext, book: NativeRiskBook) -> RiskContext:
    """The evidence source supplies estimates. The ledger owns private capital and exposure coverage."""
    capital = native_capital(book)
    loss_window = capital.loss
    snapshot = book.reconciliation
    last_trade_at_ms = native_last_trade_at_ms(book)
    with localcontext(Context(prec=100, rounding=ROUND_FLOOR)):
        positions = tuple(_position(facts, context.market) for facts in native_position_risks(book))
        reservations = _reservations(book.reservations, context.reservations, context.market)

    return replace(
        context,
        portfolio_at_ms=min(context.portfolio_at_ms, snapshot.observed_at_ns // _NANOSECONDS_PER_MILLISECOND),
        last_trade_at_ms=max(context.last_trade_at_ms, last_trade_at_ms),
        account=replace(
            context.account,
            equity=capital.equity,
            available_margin=capital.available,
            observed_at_ms=loss_window.observed_at_ms,
            daily_start_equity=loss_window.daily_reference,
            daily_loss=loss_window.daily_loss,
            peak_equity=max(capital.equity, loss_window.drawdown_reference),
        ),
        positions=positions,
        reservations=reservations,
        equity_loss_window=loss_window,
    )


def _loss_window(wallet: dict[str, object], observed_at_ms: int) -> EquityLossWindow:
    try:
        checkpoint = EquityCheckpoint.parse(wallet.get("performance_checkpoint"))
        sample = EquitySample.parse(wallet.get("performance_sample"))
    except ValueError:
        raise BybitSessionUnavailable("native_loss_history_unavailable") from None
    if sample.observed_at_ms != observed_at_ms:
        raise BybitSessionUnavailable("native_loss_history_unavailable")
    return EquityLossWindow(
        checkpoint.daily_reference,
        max(Decimal(0), checkpoint.daily_index - checkpoint.index),
        checkpoint.high_water,
        checkpoint.high_water - checkpoint.index,
        observed_at_ms,
    )


def _position_facts(row: dict[str, object]) -> NativePositionRisk:
    reference, symbol, side = row.get("event_id"), row.get("symbol"), row.get("side")
    if (
        not isinstance(reference, str)
        or not isinstance(symbol, str)
        or not isinstance(side, str)
        or _SYMBOL.fullmatch(symbol) is None
        or side not in ("BUY", "SELL")
    ):
        raise BybitSessionUnavailable("native_position_identity_invalid")
    reason = "native_position_risk_unavailable"
    return NativePositionRisk(
        reference,
        symbol,
        side,
        _amount(row.get("quantity"), reason, positive=True),
        _amount(row.get("mark_price"), reason, positive=True),
        _amount(row.get("liquidation_price"), reason, positive=True),
        _amount(row.get("leverage"), reason, positive=True),
        _stamp(row.get("risk_observed_at_ns")) // _NANOSECONDS_PER_MILLISECOND,
    )


def _position(facts: NativePositionRisk, market: MarketSnapshot) -> Exposure:
    notional_price = facts.mark
    reference_price = facts.mark
    observed_at_ms = facts.observed_at_ms
    if facts.symbol == market.symbol:
        notional_price = max(facts.mark, market.ask)
        reference_price = min(facts.mark, market.bid) if facts.side == "BUY" else max(facts.mark, market.ask)
        observed_at_ms = min(observed_at_ms, market.observed_at_ms)
    gap = (reference_price - facts.liquidation) if facts.side == "BUY" else (facts.liquidation - reference_price)
    if gap <= 0 or reference_price <= 0:
        raise BybitSessionUnavailable("native_position_liquidation_threshold")
    distance = min(Decimal(1), gap / reference_price).quantize(_DISTANCE_PLACES)
    return Exposure(
        facts.reference,
        facts.symbol,
        Decimal(reservation_notional(facts.quantity, notional_price)),
        facts.leverage,
        distance,
        observed_at_ms,
    )


def _reservations(
    durable: tuple[NativeReservation, ...], estimates: tuple[Exposure, ...], market: MarketSnapshot
) -> tuple[Exposure, ...]:
    by_id = {entry.reference: entry for entry in estimates}
    if len(by_id) != len(estimates) or set(by_id) != {row.command_id for row in durable}:
        raise BybitSessionUnavailable("native_reservation_estimate_missing")
    result: list[Exposure] = []
    for row in durable:
        estimate = by_id[row.command_id]
        if estimate.symbol != row.symbol:
            raise BybitSessionUnavailable("native_reservation_symbol_mismatch")
        lower_bound = row.notional
        observed_at_ms = estimate.observed_at_ms
        if row.symbol == market.symbol:
            lower_bound = max(lower_bound, Decimal(reservation_notional(row.remaining_quantity, market.ask)))
            observed_at_ms = min(observed_at_ms, market.observed_at_ms)
        result.append(
            replace(
                estimate,
                notional=max(estimate.notional, lower_bound),
                leverage=Decimal(1),
                observed_at_ms=observed_at_ms,
            )
        )
    return tuple(result)


def _verify_order_coverage(orders: object, reservations: tuple[NativeReservation, ...]) -> int:
    active = {row.native_client_order_id: row for row in reservations}
    latest: dict[str, dict[str, object]] = {}
    last_activity = 0
    for row in _reports(orders):
        order_id, status = row.get("venue_order_id"), row.get("status")
        if (
            not isinstance(order_id, str)
            or not isinstance(status, str)
            or status not in WORKING_ORDER_STATES | TERMINAL_ORDER_STATES
        ):
            raise BybitSessionUnavailable("native_order_risk_unresolved")
        timestamp = _stamp(row.get("timestamp_ns"))
        if status in WORKING_ORDER_STATES or status == "FILLED":
            last_activity = max(last_activity, timestamp)
        prior = latest.get(order_id)
        if prior is None or timestamp > _stamp(prior.get("timestamp_ns")):
            latest[order_id] = row
        elif timestamp == _stamp(prior.get("timestamp_ns")) and row != prior:
            raise BybitSessionUnavailable("native_order_risk_unresolved")

    for row in latest.values():
        if row.get("status") in WORKING_ORDER_STATES:
            client = row.get("client_order_id")
            matched = active.pop(client, None) if isinstance(client, str) else None
            if matched is None or row.get("symbol") != matched.symbol or row.get("side") != matched.side.upper():
                raise BybitSessionUnavailable("native_open_order_unreserved")
            remaining = _amount(row.get("quantity"), "native_order_risk_unresolved") - _amount(
                row.get("filled_quantity"), "native_order_risk_unresolved"
            )
            if remaining != matched.remaining_quantity:
                raise BybitSessionUnavailable("native_order_reservation_mismatch")
    return last_activity


def _reports(raw: object) -> tuple[dict[str, object], ...]:
    if not isinstance(raw, (list, tuple)) or any(not isinstance(row, dict) for row in raw):
        raise BybitSessionUnavailable("native_risk_reports_unavailable")
    return tuple(raw)


def _stamp(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise BybitSessionUnavailable("native_risk_report_clock_invalid")
    return value


def _amount(value: object, reason: str, *, positive: bool = False) -> Decimal:
    if not isinstance(value, str) or _NUMBER.fullmatch(value) is None:
        raise BybitSessionUnavailable(reason)
    amount = Decimal(value)
    if positive and amount <= 0:
        raise BybitSessionUnavailable(reason)
    return amount
