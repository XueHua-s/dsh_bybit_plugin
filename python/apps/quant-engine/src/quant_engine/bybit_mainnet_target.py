"""Size one IOC from a reviewed exposure target and the owner's signed portfolio."""

from decimal import ROUND_FLOOR, Context, Decimal, localcontext

from quant_data.commands import Environment, InvalidTransition, OrderCommand, OrderType, Side
from quant_data.mainnet_strategy_store import MainnetStrategyRequest
from quant_data.reconciliation_store import ReconciliationRecord

from .bybit_mainnet_policy import MainnetControlPolicy
from .bybit_risk_estimates import NativeMarketSource
from .native_risk_context import portfolio_basis


def strategy_command(
    row: MainnetStrategyRequest,
    evidence: ReconciliationRecord,
    account_ref: str,
    policy: MainnetControlPolicy,
    native: NativeMarketSource,
    now_ns: int,
) -> OrderCommand:
    market = native.stress_market(row.symbol, now_ns)
    equity, positions = portfolio_basis(evidence, now_ns // 1_000_000)
    current = Decimal(0)
    current_position = None
    for position in positions:
        if position.symbol == row.symbol:
            current_position = position
            current = (
                (Decimal(1) if position.side == "BUY" else Decimal(-1)) * position.quantity * position.mark / equity
            )
    target = row.target_exposure
    if current * target < 0:
        raise InvalidTransition("mainnet_strategy_reversal_requires_separate_cycle")
    reducing = target == 0 or abs(target) < abs(current)
    if reducing and current_position is None:
        raise InvalidTransition("mainnet_strategy_position_unavailable")
    delta = target - current
    side = Side.BUY if delta > 0 else Side.SELL
    quote = market.quote
    price = quote.ask if side is Side.BUY else quote.bid
    depth = quote.ask_size if side is Side.BUY else quote.bid_size
    with localcontext(Context(prec=80, rounding=ROUND_FLOOR)):
        desired_quantity = abs(delta) * equity / price
        if reducing and current_position is not None:
            desired_quantity = current_position.quantity - abs(target) * equity / current_position.mark
        quantity = min(
            desired_quantity,
            policy.limits.max_order_notional_usdt / price,
            depth * policy.risk.max_liquidity_participation,
            quote.max_quantity,
        )
        quantity = (quantity / quote.quantity_step).to_integral_value() * quote.quantity_step
    if quantity < quote.min_quantity or quantity * price < quote.min_notional:
        raise InvalidTransition("mainnet_strategy_target_below_instrument_minimum")
    return OrderCommand(
        Environment.MAINNET,
        account_ref,
        row.native_request_id,
        row.symbol,
        side,
        OrderType.LIMIT,
        quantity,
        price,
        reduce_only=reducing,
        immediate_or_cancel=True,
        expected_position_quantity=current_position.quantity if reducing and current_position is not None else None,
    )
