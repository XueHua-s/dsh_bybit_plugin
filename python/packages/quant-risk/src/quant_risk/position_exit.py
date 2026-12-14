"""Deterministic execution limits for a verified position reduction."""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Context, Decimal, localcontext

from .models import OrderIntent
from .validation import intent_valid, number


@dataclass(frozen=True)
class PositionExitLimits:
    max_notional: Decimal
    max_slippage_fraction: Decimal
    max_spread_fraction: Decimal
    max_liquidity_participation: Decimal

    def __post_init__(self) -> None:
        if not number(self.max_notional, positive=True) or not all(
            number(value, positive=True) and value <= 1
            for value in (self.max_slippage_fraction, self.max_spread_fraction, self.max_liquidity_participation)
        ):
            raise ValueError("invalid_exit_limits")


@dataclass(frozen=True)
class ExitPrices:
    bid: Decimal
    ask: Decimal
    mark: Decimal
    side_depth_quantity: Decimal
    taker_fee: Decimal
    equity: Decimal
    available: Decimal


def evaluate_position_exit(
    intent: OrderIntent, prices: ExitPrices, limits: PositionExitLimits, *, trigger_price: Decimal | None = None
) -> tuple[str, ...]:
    """Check execution costs and bounds. The caller verifies position identity and venue precision."""
    if not (
        intent_valid(intent)
        and (trigger_price is None or number(trigger_price, positive=True))
        and all(
            number(getattr(prices, name), positive=True)
            for name in ("bid", "ask", "mark", "side_depth_quantity", "equity")
        )
        and prices.bid <= prices.ask
        and number(prices.taker_fee)
        and prices.taker_fee < 1
        and number(prices.available)
        and prices.available <= prices.equity
    ):
        return ("invalid_exit_evidence",)
    with localcontext(Context(prec=100, rounding=ROUND_CEILING)):
        side_price = (
            trigger_price if trigger_price is not None else (prices.ask if intent.side == "BUY" else prices.bid)
        )
        adverse = intent.price_limit - side_price if intent.side == "BUY" else side_price - intent.price_limit
        notional = intent.quantity * max(prices.mark, prices.ask, intent.price_limit, side_price)
        return tuple(
            reason
            for condition, reason in (
                (adverse < 0, "exit_price_not_executable"),
                (adverse > side_price * limits.max_slippage_fraction, "exit_slippage_limit"),
                (
                    prices.ask - prices.bid > (prices.ask + prices.bid) / 2 * limits.max_spread_fraction,
                    "exit_spread_limit",
                ),
                (
                    intent.quantity > prices.side_depth_quantity * limits.max_liquidity_participation,
                    "exit_liquidity_limit",
                ),
                (notional > limits.max_notional, "exit_notional_limit"),
                (notional * prices.taker_fee > prices.available, "exit_fee_balance"),
            )
            if condition
        )
