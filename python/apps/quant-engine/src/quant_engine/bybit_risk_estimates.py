"""Build a native risk context from a read-only reference and owner-loop market cache."""

import asyncio
from decimal import Context, Decimal, localcontext
from typing import Protocol

from quant_data.commands import OrderCommand, Side
from quant_data.native_risk_book import NativeRiskBook
from quant_execution.bybit_http_provider import BybitReconciliationReader
from quant_execution.bybit_native_market import NativeStressMarket
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.bybit_risk_reference import CrossRiskReference, SymbolRiskReference
from quant_risk.models import AccountSnapshot, Exposure, MarketSnapshot, RiskContext

from .bybit_session import BybitAccountSession, BybitSessionUnavailable, order_intent
from .native_margin_stress import StressLeg, covered_adverse_move
from .native_mark_correlation import mark_correlations
from .native_risk_context import native_capital, native_position_risks

_NANOSECONDS_PER_MILLISECOND = 1_000_000
_REFERENCE_AGE_MS = 60_000


class NativeMarketSource(Protocol):
    def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket: ...


class BybitRiskEstimates:
    """Synchronous evidence composition on the same loop that owns Nautilus."""

    def __init__(self, session: BybitAccountSession, reference: CrossRiskReference, market: NativeMarketSource) -> None:
        if session.binding() != reference.profile:
            raise BybitSessionUnavailable("native_risk_reference_account_mismatch")
        self._session = session
        self._reference_at_ms = reference.observed_at_ms
        self._references = {item.symbol: item for item in reference.symbols}
        if len(self._references) != len(reference.symbols):
            raise BybitSessionUnavailable("native_risk_reference_symbol_mismatch")
        self._market = market

    @classmethod
    async def acquire(
        cls,
        session: BybitAccountSession,
        provider: BybitReconciliationReader,
        symbols: tuple[str, ...],
        market: NativeMarketSource,
    ) -> "BybitRiskEstimates":
        try:
            reference = await asyncio.to_thread(provider.cross_risk_reference, session.binding(), symbols)
        except ProviderUnavailable:
            raise BybitSessionUnavailable("native_risk_reference_unavailable") from None
        return cls(session, reference, market)

    def context_for(self, command: OrderCommand, book: NativeRiskBook, *, now_ns: int) -> RiskContext:
        snapshot = book.reconciliation
        if (
            snapshot.session_id != self._session.session_id
            or command.account_ref != self._session.account_ref
            or snapshot.environment.value != self._session.binding().environment
            or command.environment.value != self._session.binding().environment
            or not snapshot.complete
        ):
            raise BybitSessionUnavailable("native_risk_reference_account_mismatch")
        now_ms = now_ns // _NANOSECONDS_PER_MILLISECOND
        if not 0 <= now_ms - self._reference_at_ms <= _REFERENCE_AGE_MS:
            raise BybitSessionUnavailable("native_risk_reference_stale_or_future")
        intent = order_intent(command)
        positions = native_position_risks(book)
        symbols = {
            command.symbol,
            *(position.symbol for position in positions),
            *(row.symbol for row in book.reservations),
        }
        if not symbols <= self._references.keys():
            raise BybitSessionUnavailable("native_risk_reference_symbol_missing")
        references = {symbol: self._references[symbol] for symbol in sorted(symbols)}
        try:
            markets = {symbol: self._market.stress_market(symbol, now_ns) for symbol in references}
            target = markets[command.symbol]
            target.quote.require_executable(command)
        except (ValueError, TypeError, RuntimeError):
            raise BybitSessionUnavailable("native_stress_market_unavailable") from None
        for symbol, market in markets.items():
            if market.quote.symbol != symbol:
                raise BybitSessionUnavailable("native_risk_reference_symbol_mismatch")
        capital = native_capital(book)
        correlation = mark_correlations(tuple(references.values()), now_ms)

        with localcontext(Context(prec=100)):
            marked_positions = []
            for position in positions:
                market = markets[position.symbol]
                notional = position.quantity * max(position.mark, market.mark, market.quote.ask)
                drift_loss = position.quantity * abs(position.mark - market.mark)
                costs = notional * (references[position.symbol].taker_fee + abs(market.quote.funding_rate))
                marked_positions.append(StressLeg(position.symbol, notional, drift_loss, costs))

            pending = []
            for row in book.reservations:
                if row.limit_price is None or row.side not in ("buy", "sell"):
                    raise BybitSessionUnavailable("native_reservation_stress_unavailable")
                pending.append(
                    _order_leg(
                        row.remaining_quantity,
                        row.side == "buy",
                        row.limit_price,
                        row.notional,
                        markets[row.symbol],
                        references[row.symbol],
                    )
                )
            proposal = _order_leg(
                command.quantity,
                command.side is Side.BUY,
                intent.price_limit,
                Decimal(0),
                target,
                references[command.symbol],
            )
            distance = covered_adverse_move(capital.available, (*marked_positions, *pending, proposal), references)
            price, size = (
                (target.quote.ask, target.quote.ask_size)
                if command.side is Side.BUY
                else (target.quote.bid, target.quote.bid_size)
            )
            depth = price * size

        def marked_at(symbol: str) -> int:
            mark = markets[symbol]
            return min(mark.mark_observed_at_ns, mark.quote.quote_observed_at_ns) // _NANOSECONDS_PER_MILLISECOND

        quote = target.quote
        loss = capital.loss
        environment = self._session.binding().environment
        if environment not in ("demo", "testnet", "mainnet"):
            raise BybitSessionUnavailable("native_risk_reference_account_mismatch")
        return RiskContext(
            f"{snapshot.session_id}:{snapshot.generation}:{snapshot.revision}",
            now_ms,
            min(self._reference_at_ms, min(marked_at(symbol) for symbol in symbols)),
            self._reference_at_ms if correlation else now_ms,
            max(book.last_approved_at_ns, book.last_private_activity_ns) // _NANOSECONDS_PER_MILLISECOND,
            AccountSnapshot(
                command.account_ref,
                environment,
                loss.observed_at_ms,
                capital.equity,
                capital.available,
                loss.daily_reference,
                loss.daily_loss,
                max(capital.equity, loss.drawdown_reference),
                True,
                True,
                True,
            ),
            MarketSnapshot(
                command.symbol,
                intent,
                marked_at(command.symbol),
                quote.bid,
                quote.ask,
                price,
                depth,
                quote.funding_rate,
                distance,
                quote.quantity_step,
                quote.price_tick,
                quote.min_quantity,
                quote.max_quantity,
                quote.min_notional,
            ),
            (),  # Native admission binds the signed position rows before evaluation.
            tuple(
                Exposure(row.command_id, row.symbol, leg.notional, Decimal(1), distance, marked_at(row.symbol))
                for row, leg in zip(book.reservations, pending, strict=True)
            ),
            correlation,
            False,
            equity_loss_window=loss,
            venue_order_leverage=max(reference.venue_leverage for reference in references.values()),
        )


def _order_leg(
    quantity: Decimal,
    buy: bool,
    limit: Decimal,
    reserved: Decimal,
    market: NativeStressMarket,
    reference: SymbolRiskReference,
) -> StressLeg:
    notional = max(reserved, quantity * max(limit, market.mark, market.quote.ask))
    basis = max(Decimal(0), limit - market.mark if buy else market.mark - limit)
    costs = notional * (2 * reference.taker_fee + abs(market.quote.funding_rate))
    return StressLeg(reference.symbol, notional, quantity * basis, costs)
