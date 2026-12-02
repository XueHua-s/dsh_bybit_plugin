"""Read-only position outcomes backed by the signed Testnet ledger."""

from decimal import Decimal
from functools import lru_cache

from quant_data.cash_movements import CashMovement
from quant_data.native_strategy_store import NativeStrategyStore
from quant_data.position_outcome_source import MAX_POSITION_QUERY_MS

from .bybit_position_attribution import PositionOwner, attribute_positions
from .bybit_strategy_execution_evidence import verified_strategy_opening
from .research_evaluation import TestnetSymbol
from .testnet_position_contract import (
    POSITION_OPENING_LOOKBACK_MS,
    POSITION_QUERY_WINDOW_MS,
    POSITION_RESULT_LIMIT,
    TestnetClosedPosition,
    TestnetStrategyPerformance,
)


def strategy_performance(
    store: NativeStrategyStore,
    session_id: str,
    symbol: TestnetSymbol,
    start_ms: int,
    end_ms: int,
    *,
    opened_since_ms: int | None = None,
) -> TestnetStrategyPerformance:
    ledger_start = start_ms if opened_since_ms is None else opened_since_ms
    if (
        not 0 < ledger_start <= start_ms < end_ms <= MAX_POSITION_QUERY_MS
        or end_ms - start_ms > POSITION_QUERY_WINDOW_MS
        or start_ms - ledger_start > POSITION_OPENING_LOOKBACK_MS
    ):
        raise ValueError("strategy_performance_window_invalid")
    evidence = store.position_evidence(symbol, ledger_start, end_ms)
    opening = lru_cache(maxsize=1024)(lambda client: verified_strategy_opening(store, session_id, client))

    def owner(movement: CashMovement) -> PositionOwner | None:
        if movement.client_order_id is None:
            return None
        try:
            proof = opening(movement.client_order_id)
        except ValueError:
            return None
        if proof is None:
            return None
        request_id, execution, leg = proof
        if (movement.venue_order_id, movement.symbol, movement.side) != (
            execution.venue_order_id,
            leg.symbol,
            leg.side.value,
        ):
            return None
        if movement.time_ms < leg.decision_at_ms:
            return None
        if not any(
            (fill.trade_id, fill.quantity, fill.price) == (movement.trade_id, movement.quantity, movement.price)
            for fill in execution.fills
        ):
            return None
        midpoint = None if leg.reference_mid_usdt is None else Decimal(leg.reference_mid_usdt)
        return PositionOwner(leg.strategy, leg.evaluation_ref, request_id, leg.regime, midpoint)

    reported = attribute_positions(evidence, start_ms, end_ms, owner, opened_since_ms=opened_since_ms)
    return TestnetStrategyPerformance(
        session_id=session_id,
        symbol=symbol,
        start_ms=start_ms,
        end_ms=end_ms,
        opened_since_ms=opened_since_ms,
        covered_ms=reported.covered_ms,
        gap_count=reported.gap_count,
        read_limit_reached=evidence.read_limit_reached,
        open_position_seen=reported.open_position_seen,
        unattributed_closures=reported.unattributed_closures,
        ambiguous_movements=reported.ambiguous_movements,
        closed_positions_omitted=max(0, len(reported.closed) - POSITION_RESULT_LIMIT),
        closed_positions=[
            TestnetClosedPosition(
                strategy=position.owner.strategy,
                evaluation_ref=position.owner.evaluation_ref,
                opening_request_id=position.owner.request_id,
                side=position.side,
                opened_at_ms=position.opened_at_ms,
                closed_at_ms=position.closed_at_ms,
                first_revision=position.first_revision,
                confirmed_revision=position.confirmed_revision,
                gross_pnl_usdt=_text(position.gross),
                funding_usdt=_text(position.funding),
                fees_usdt=_text(position.fees),
                net_pnl_usdt=_text(position.net),
                sampled_drawdown_usdt=None if position.drawdown is None else _text(position.drawdown),
                mark_samples=position.mark_count,
                opening_regime=position.owner.regime,
                entry_notional_usdt=_text(position.entry_notional),
                entry_slippage_bps=None if position.entry_slippage_bps is None else _text(position.entry_slippage_bps),
            )
            for position in reported.closed[:POSITION_RESULT_LIMIT]
        ],
    )


def _text(amount: Decimal) -> str:
    encoded = format(amount, ".18f").rstrip("0").rstrip(".")
    return "0" if encoded == "-0" else encoded
