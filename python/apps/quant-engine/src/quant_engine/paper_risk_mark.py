"""Reconcile and value the synthetic book using one native snapshot."""

from dataclasses import dataclass
from decimal import Decimal

from quant_data.admission_contracts import SessionSnapshot
from quant_data.paper_equity import UTC_DAY_MS, PaperEquityReference
from quant_execution.paper_models import PaperSnapshot
from quant_risk.models import EquityLossWindow, Exposure

from .paper_config import PaperConfig

MS = 1_000_000
ZERO = Decimal(0)
_NATIVE_ROUNDING = Decimal("0.00000001")


def native_running(native: PaperSnapshot) -> bool:
    return (
        native.process_alive
        and native.status == "running"
        and native.event_stream_complete
        and native.failure_reason is None
    )


def reconciled(config: PaperConfig, durable: SessionSnapshot, native: PaperSnapshot) -> bool:
    return (
        native_running(native)
        and native.account_id == config.policy.account_id
        and len(native.instruments) == len(config.fixtures)
        and {item.symbol for item in native.instruments} == {item.instrument.symbol for item in config.fixtures}
        and {item.symbol: item.quantity for item in durable.positions if item.quantity}
        == {item.symbol: item.position_quantity for item in native.instruments if item.position_quantity}
        and abs(durable.balance - native.balance_total) <= _NATIVE_ROUNDING
        and abs(durable.realized_pnl - durable.cumulative_fee - native.realized_pnl) <= _NATIVE_ROUNDING
    )


@dataclass(frozen=True)
class PaperRiskMark:
    equity: Decimal
    available_margin: Decimal
    net_position: Decimal
    positions: tuple[Exposure, ...]
    reservations: tuple[Exposure, ...]
    observed_at_ms: int
    valuation_time_ms: int
    fresh: bool

    def loss_window(self, reference: PaperEquityReference | None) -> EquityLossWindow | None:
        if reference is None or not self.fresh or reference.daily_reference <= 0 or reference.peak_equity <= 0:
            return None
        return EquityLossWindow(
            reference.daily_reference,
            reference.daily_loss,
            reference.peak_equity,
            reference.drawdown,
            self.valuation_time_ms,
        )


def mark_book(config: PaperConfig, durable: SessionSnapshot, native: PaperSnapshot, now_ns: int) -> PaperRiskMark:
    quotes = {item.symbol: item for item in native.instruments}
    active = {item.symbol for item in durable.positions if item.quantity} | {
        item.symbol for item in durable.reservations
    }
    observed_ns = native.snapshot_timestamp_ns
    quote_times = tuple(quotes[symbol].market_timestamp_ns for symbol in active) or (native.market_timestamp_ns,)
    oldest_ns = min(observed_ns, *quote_times)
    fresh = oldest_ns > 0 and all(
        0 <= now_ns - observed <= config.policy.snapshot_ttl_ms * MS for observed in (observed_ns, *quote_times)
    )
    equity = durable.balance
    net = ZERO
    positions = []
    for row in durable.positions:
        if not row.quantity:
            continue
        quote = quotes[row.symbol]
        exit_price = quote.bid if row.quantity > 0 else quote.ask
        equity += row.quantity * (exit_price - row.average_entry_price)
        signed = row.quantity * max(quote.bid, quote.ask)
        net += signed
        positions.append(
            Exposure(
                f"position:{row.symbol}",
                row.symbol,
                abs(signed),
                Decimal(1),
                Decimal(1),
                quote.market_timestamp_ns // MS,
            )
        )
    reservations = tuple(
        Exposure(
            row.command_id,
            row.symbol,
            row.remaining_quantity * max(row.price, quotes[row.symbol].ask),
            Decimal(1),
            Decimal(1),
            quotes[row.symbol].market_timestamp_ns // MS,
        )
        for row in durable.reservations
    )
    return PaperRiskMark(
        min(equity, native.equity),
        max(ZERO, min(equity, native.available_equity)),
        net,
        tuple(positions),
        reservations,
        observed_ns // MS,
        oldest_ns // MS,
        fresh,
    )


def economic_sample(native: PaperSnapshot) -> tuple[object, ...]:
    return (
        native.balance_total,
        native.equity,
        native.realized_pnl,
        native.instruments,
        native.snapshot_timestamp_ns // MS // UTC_DAY_MS,
    )
