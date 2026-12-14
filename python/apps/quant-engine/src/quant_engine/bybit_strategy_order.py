"""Size strategy orders and recheck them against the final signed book."""

from dataclasses import dataclass
from decimal import ROUND_FLOOR, Context, Decimal, localcontext

from quant_data.commands import Environment, OrderCommand, OrderType, Side
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_native_market import NativeStressMarket
from quant_risk.models import RiskPolicy
from quant_risk.position_exit import PositionExitLimits

from .bybit_strategy_plan import TestnetTargetChange
from .native_risk_context import portfolio_basis

_MS = 1_000_000


@dataclass(frozen=True, slots=True)
class StrategyIncrease:
    target: TestnetTargetChange
    account_ref: str
    max_gross: Decimal
    policy: RiskPolicy

    def command(
        self, request_id: str, snapshot: ReconciliationRecord, market: NativeStressMarket, now_ns: int
    ) -> OrderCommand | None:
        quote = market.quote
        side, price, ceiling, valuation = self._bounds(snapshot, market, now_ns)
        size = quote.ask_size if side is Side.BUY else quote.bid_size
        with localcontext(Context(prec=100, rounding=ROUND_FLOOR)):
            qty_limit = min(ceiling / valuation, size * self.policy.max_liquidity_participation, quote.max_quantity)
            quantity = (qty_limit / quote.quantity_step).to_integral_value() * quote.quantity_step
            if quantity < quote.min_quantity or quantity * price < quote.min_notional:
                return None
        return OrderCommand(
            Environment.TESTNET,
            self.account_ref,
            request_id,
            quote.symbol,
            side,
            OrderType.LIMIT,
            quantity,
            price,
            immediate_or_cancel=True,
        )

    def require_current(
        self,
        command: OrderCommand,
        snapshot: ReconciliationRecord,
        market: NativeStressMarket,
        now_ns: int,
        *,
        must_be_flat: bool = False,
    ) -> None:
        side, _price, ceiling, valuation = self._bounds(snapshot, market, now_ns, must_be_flat=must_be_flat)
        if command.side is not side or command.limit_price is None:
            raise ValueError("strategy_target_changed")
        with localcontext(Context(prec=100)):
            if command.quantity * max(valuation, command.limit_price) > ceiling:
                raise ValueError("strategy_target_changed")

    def _bounds(
        self, snapshot: ReconciliationRecord, market: NativeStressMarket, now_ns: int, *, must_be_flat: bool = False
    ) -> tuple[Side, Decimal, Decimal, Decimal]:
        target = self.target
        if target.symbol != market.quote.symbol or len(target.steps) != 1 or target.steps[0].phase != "increase":
            raise ValueError("strategy_increase_required")
        side = Side.BUY if target.target_exposure > 0 else Side.SELL
        quote = market.quote
        price = quote.ask if side is Side.BUY else quote.bid
        valuation = max(quote.ask, market.mark)
        equity, positions = portfolio_basis(snapshot, now_ns // _MS)
        with localcontext(Context(prec=100)):
            same, gross = Decimal(0), Decimal(0)
            for position in positions:
                if position.symbol == target.symbol:
                    if must_be_flat or position.side != side.value.upper():
                        raise ValueError("strategy_reversal_requires_exit")
                    same += position.quantity * max(valuation, position.mark)
                else:
                    gross += position.quantity * position.mark
            ceiling = max(
                Decimal(0),
                min(
                    self.policy.max_order_notional,
                    self.max_gross * equity - gross - same,
                    Decimal(str(abs(target.target_exposure))) * equity - same,
                    Decimal(str(abs(target.steps[0].delta_exposure))) * equity,
                ),
            )
        return side, price, ceiling, valuation


@dataclass(frozen=True, slots=True)
class StrategyReduction:
    change: TestnetTargetChange
    account_ref: str
    policy: RiskPolicy

    def limits(self) -> PositionExitLimits:
        return PositionExitLimits(
            max_notional=self.policy.max_order_notional,
            max_slippage_fraction=self.policy.max_slippage_fraction,
            max_spread_fraction=self.policy.max_spread_fraction,
            max_liquidity_participation=self.policy.max_liquidity_participation,
        )

    def command(
        self, request_id: str, snapshot: ReconciliationRecord, market: NativeStressMarket, now_ns: int
    ) -> OrderCommand | None:
        side, expected, amount = self._bounded_quantity(snapshot, market, now_ns)
        quote = market.quote
        price = quote.bid if side is Side.SELL else quote.ask
        if amount < quote.min_quantity or amount * price < quote.min_notional:
            return None
        if len(self.change.steps) == 2 and amount != expected:
            return None
        return OrderCommand(
            Environment.TESTNET,
            self.account_ref,
            request_id,
            quote.symbol,
            side,
            OrderType.LIMIT,
            amount,
            price,
            reduce_only=True,
            immediate_or_cancel=True,
            expected_position_quantity=expected,
        )

    def require_current(
        self, command: OrderCommand, snapshot: ReconciliationRecord, market: NativeStressMarket, now_ns: int
    ) -> None:
        side, expected, allowed = self._bounded_quantity(snapshot, market, now_ns, limit=command.limit_price)
        if command.side is not side or command.expected_position_quantity != expected or command.quantity > allowed:
            raise ValueError("strategy_reduction_target_changed")

    def _bounded_quantity(
        self, snapshot: ReconciliationRecord, market: NativeStressMarket, now_ns: int, *, limit: Decimal | None = None
    ) -> tuple[Side, Decimal, Decimal]:
        change, quote = self.change, market.quote
        if change.symbol != quote.symbol or change.steps[0].phase != "reduce" or not change.current_exposure:
            raise ValueError("strategy_reduction_required")
        equity, positions = portfolio_basis(snapshot, now_ns // _MS)
        matched = [item for item in positions if item.symbol == change.symbol]
        if len(matched) != 1 or matched[0].side != ("BUY" if change.current_exposure > 0 else "SELL"):
            raise ValueError("strategy_reduction_position_changed")
        position = matched[0]
        side = Side.SELL if position.side == "BUY" else Side.BUY
        depth = quote.bid_size if side is Side.SELL else quote.ask_size
        valuation = max(quote.ask, market.mark, position.mark, limit or Decimal(0))
        with localcontext(Context(prec=100, rounding=ROUND_FLOOR)):
            remaining = Decimal(str(abs(change.steps[0].target_exposure))) * equity / position.mark
            limit_qty = max(
                Decimal(0),
                min(
                    position.quantity - remaining,
                    self.policy.max_order_notional / valuation,
                    depth * self.policy.max_liquidity_participation,
                    quote.max_quantity,
                ),
            )
            quantity = (limit_qty / quote.quantity_step).to_integral_value() * quote.quantity_step
        return side, position.quantity, quantity
