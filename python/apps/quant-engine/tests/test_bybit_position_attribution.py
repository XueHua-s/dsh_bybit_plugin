"""Exercise inventory continuity and sampled P&L independently of a venue transport."""

from decimal import Decimal
from itertools import count
from typing import Literal

from quant_data.cash_movements import CashMovement
from quant_data.position_outcome_source import PositionEvidence, PositionMark, PositionWindow
from quant_engine.bybit_position_attribution import PositionOwner, attribute_positions
from quant_engine.research_strategy_models import StrategyRef

_SMA = PositionOwner(StrategyRef(strategy_id="sma_cross", version="0.1.0"), "sha256:" + "a" * 64, "sma-open")
_RSI = PositionOwner(StrategyRef(strategy_id="rsi", version="0.1.0"), "sha256:" + "b" * 64, "rsi-open")
_IDS = count()


def _trade(
    time_ms: int,
    side: Literal["buy", "sell"],
    qty: str,
    size_after: str,
    client: str = "",
    *,
    cash: str = "0",
    fee: str = "0",
    trade_id: str | None = None,
) -> CashMovement:
    reference = f"{next(_IDS):064x}"
    return CashMovement(
        reference,
        time_ms,
        "TRADE",
        Decimal(cash),
        Decimal(0),
        Decimal(fee),
        "BTCUSDT",
        side,
        Decimal(qty),
        Decimal(size_after),
        Decimal(10),
        trade_id if trade_id is not None else reference,
        "venue",
        client or None,
    )


def _funding(time_ms: int, side: Literal["buy", "sell"], size: str, amount: str) -> CashMovement:
    size_after = Decimal(size)
    return CashMovement(
        f"{next(_IDS):064x}",
        time_ms,
        "SETTLEMENT",
        Decimal(0),
        Decimal(amount),
        Decimal(0),
        "BTCUSDT",
        side,
        size_after.copy_abs(),
        size_after,
        Decimal(10),
    )


def _owner(row: CashMovement) -> PositionOwner | None:
    return _SMA if row.client_order_id == "sma" else _RSI if row.client_order_id == "rsi" else None


def test_signed_inventory_sequences_same_ms_fills_and_assigns_reductions_to_opening_strategy() -> None:
    rows = (
        _trade(1010, "buy", "1", "3", "sma", fee="0.20"),
        _trade(1010, "buy", "2", "2", "sma", fee="0.10"),
        _trade(1030, "sell", "1", "2", "rsi", cash="1", fee="0.05"),
        _funding(1040, "buy", "2", "0.20"),
        _trade(1060, "sell", "1", "-1", "rsi", fee="0.01"),
        _trade(1060, "sell", "2", "0", "rsi", cash="4", fee="-0.15"),
        _funding(1080, "sell", "-1", "-0.03"),
        _trade(1100, "buy", "1", "0", cash="2", fee="0.02"),
    )
    marks = (
        PositionMark(1020, Decimal(3), Decimal(14), Decimal(10)),
        PositionMark(1045, Decimal(3), Decimal(40), Decimal(10)),  # Stale size is excluded.
        PositionMark(1050, Decimal(2), Decimal(6), Decimal(10)),
        PositionMark(1060, Decimal(2), Decimal(100), Decimal(10)),  # Concurrent movement is excluded.
    )
    window = PositionWindow(1000, 1120, 1, 2, rows)
    result = attribute_positions(PositionEvidence((window,), marks, False), 1000, 1120, _owner)
    assert (result.covered_ms, result.gap_count, result.unattributed_closures, result.ambiguous_movements) == (
        120,
        0,
        0,
        0,
    )
    assert not result.open_position_seen
    long, short = result.closed
    assert long.owner == _SMA and long.side == "long"
    assert (long.gross, long.funding, long.fees, long.net, long.drawdown, long.mark_count) == (
        Decimal(5),
        Decimal("0.20"),
        Decimal("0.20"),
        Decimal(5),
        Decimal("18.85"),
        2,
    )
    assert short.owner == _RSI and short.side == "short" and short.opened_at_ms == long.closed_at_ms
    assert (short.gross, short.funding, short.fees, short.net, short.drawdown, short.mark_count) == (
        Decimal(2),
        Decimal("-0.03"),
        Decimal("0.03"),
        Decimal("1.94"),
        None,
        0,
    )


def test_missing_intervals_mixed_openings_and_ambiguous_transitions_cannot_attribute_cash() -> None:
    windows = (
        PositionWindow(1000, 1020, 1, 2, (_trade(1010, "buy", "1", "1", "sma"),)),
        PositionWindow(
            1030,
            1200,
            3,
            4,
            (
                _trade(1040, "sell", "1", "0", cash="1"),  # The opening is across an unconfirmed window.
                _trade(1050, "buy", "1", "1", "sma"),
                _trade(1060, "buy", "1", "2", "rsi"),
                _trade(1070, "sell", "2", "0", cash="2"),
                _trade(1080, "buy", "1", "1", "sma", trade_id="duplicate"),
                _trade(1090, "sell", "1", "0", cash="3", trade_id="duplicate"),
                _trade(1100, "buy", "1", "1", "sma"),
                _trade(1110, "sell", "2", "-1", "sma", cash="5"),  # A single trade crosses through zero.
                _trade(1120, "buy", "1", "0"),
                _trade(1130, "buy", "1", "1", "sma"),
                _trade(1140, "sell", "1", "0", cash="4"),
                _trade(1150, "buy", "1", "1", "sma"),
            ),
        ),
    )
    result = attribute_positions(PositionEvidence(windows, (), False), 1000, 1210, _owner)
    assert (result.covered_ms, result.gap_count, result.unattributed_closures, result.ambiguous_movements) == (
        190,
        2,
        3,
        3,
    )
    assert result.open_position_seen
    (position,) = result.closed
    assert (position.opened_at_ms, position.closed_at_ms, position.net, position.drawdown) == (1130, 1140, 4, None)
