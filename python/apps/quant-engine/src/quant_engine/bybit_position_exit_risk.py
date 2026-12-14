"""Project one position reduction into shared venue and execution risk bounds."""

from dataclasses import dataclass
from decimal import Decimal

from quant_data.commands import OrderCommand, Side
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_native_market import NativeStressMarket
from quant_execution.bybit_projection import InstrumentEvidence
from quant_risk.position_exit import ExitPrices

from .bybit_operator_frame import decimal_string

_MS = 1_000_000
_MAX_EVIDENCE_AGE_NS = 15_000_000_000
_QUOTE_AGE_NS = 3_000_000_000


@dataclass(frozen=True)
class ExitVenueInputs:
    instrument: InstrumentEvidence
    taker_fee: Decimal
    observed_at_ns: int


def exit_prices(
    command: OrderCommand, current: ReconciliationRecord, market: NativeStressMarket, inputs: ExitVenueInputs
) -> tuple[ExitPrices, int]:
    instrument = inputs.instrument
    quote = market.quote
    market.require_exit_executable(command)
    assert command.limit_price is not None
    if (
        (quote.price_tick, quote.quantity_step, quote.min_quantity, quote.min_notional)
        != (
            instrument.tick_size,
            instrument.quantity_step,
            instrument.minimum_quantity,
            instrument.minimum_notional_usdt,
        )
        or instrument.maximum_limit_quantity is None
        or command.quantity > min(instrument.maximum_limit_quantity, quote.max_quantity)
        or command.quantity < instrument.minimum_quantity
        or command.quantity % instrument.quantity_step
        or command.limit_price % instrument.tick_size
    ):
        raise ValueError("operator_exit_instrument_rules")
    wallet = current.wallet
    if not isinstance(wallet, dict) or type(observed := wallet.get("observed_at_ns")) is not int:
        raise ValueError("operator_exit_wallet_unavailable")
    market_observed_at = min(quote.quote_observed_at_ns, market.mark_observed_at_ns)
    if command.trigger_price is not None:
        assert market.last_trade_observed_at_ns is not None
        market_observed_at = min(market_observed_at, market.last_trade_observed_at_ns)
    return (
        ExitPrices(
            quote.bid,
            quote.ask,
            market.mark,
            quote.bid_size if command.side is Side.SELL else quote.ask_size,
            inputs.taker_fee,
            decimal_string(wallet.get("risk_equity_usdt")),
            decimal_string(wallet.get("risk_available_margin_usdt")),
        ),
        min(
            min(observed, inputs.observed_at_ns, instrument.observed_at_ms * _MS) + _MAX_EVIDENCE_AGE_NS,
            market_observed_at + _QUOTE_AGE_NS,
        ),
    )
