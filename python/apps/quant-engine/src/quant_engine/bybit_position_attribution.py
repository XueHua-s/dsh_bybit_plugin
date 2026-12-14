"""Attribute complete, exclusive flat-to-flat Testnet positions from signed movements."""

from bisect import bisect_right
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from itertools import groupby
from typing import Literal

from quant_data.cash_movements import CashMovement
from quant_data.position_outcome_source import PositionEvidence, PositionMark, PositionWindow

from .research_strategy_models import StrategyRef
from .strategy_regime import Regime

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class PositionOwner:
    strategy: StrategyRef
    evaluation_ref: str
    request_id: str
    regime: Regime | None = None
    decision_midpoint: Decimal | None = None

    def same_strategy(self, other: "PositionOwner") -> bool:
        return (self.strategy, self.evaluation_ref) == (other.strategy, other.evaluation_ref)


@dataclass(frozen=True, slots=True)
class ClosedPosition:
    owner: PositionOwner
    side: Literal["long", "short"]
    opened_at_ms: int
    closed_at_ms: int
    first_revision: int
    confirmed_revision: int
    gross: Decimal
    funding: Decimal
    fees: Decimal
    net: Decimal
    drawdown: Decimal | None
    mark_count: int
    entry_notional: Decimal
    entry_slippage_bps: Decimal | None


@dataclass(slots=True)
class _OpenPosition:
    owner: PositionOwner
    side: Literal["long", "short"]
    opened_at_ms: int
    first_revision: int
    gross: Decimal = _ZERO
    funding: Decimal = _ZERO
    fees: Decimal = _ZERO
    peak: Decimal = _ZERO
    drawdown: Decimal = _ZERO
    mark_count: int = 0
    entry_notional: Decimal = _ZERO
    benchmark_notional: Decimal | None = _ZERO

    @property
    def net(self) -> Decimal:
        return self.gross + self.funding - self.fees

    def movement(self, row: CashMovement) -> None:
        self.gross += row.cash_flow
        self.funding += row.funding
        self.fees += row.fee

    def increase(self, row: CashMovement, midpoint: Decimal | None) -> None:
        assert row.quantity is not None and row.price is not None
        self.entry_notional += row.quantity * row.price
        if midpoint is None or self.benchmark_notional is None:
            self.benchmark_notional = None
        else:
            self.benchmark_notional += row.quantity * midpoint

    def mark(self, sample: PositionMark) -> None:
        self._value(self.net + sample.size * (sample.price - sample.basis))
        self.mark_count += 1

    def _value(self, value: Decimal) -> None:
        self.peak = max(self.peak, value)
        self.drawdown = max(self.drawdown, self.peak - value)

    def close(self, time_ms: int, revision: int) -> ClosedPosition:
        self._value(self.net)
        reference = self.benchmark_notional
        direction = 1 if self.side == "long" else -1
        slippage = 10_000 * direction * (self.entry_notional - reference) / reference if reference else None
        return ClosedPosition(
            self.owner,
            self.side,
            self.opened_at_ms,
            time_ms,
            self.first_revision,
            revision,
            self.gross,
            self.funding,
            self.fees,
            self.net,
            self.drawdown if self.mark_count else None,
            self.mark_count,
            self.entry_notional,
            slippage,
        )


@dataclass(slots=True)
class PositionAttribution:
    closed: list[ClosedPosition]
    covered_ms: int = 0
    gap_count: int = 0
    unattributed_closures: int = 0
    ambiguous_movements: int = 0
    open_position_seen: bool = False


def attribute_positions(
    evidence: PositionEvidence,
    start_ms: int,
    end_ms: int,
    owner: Callable[[CashMovement], PositionOwner | None],
    *,
    opened_since_ms: int | None = None,
) -> PositionAttribution:
    """Replay earlier inventory while counting coverage and closes in the requested window."""
    state = _Attribution(owner, evidence, start_ms)
    end = start_ms if opened_since_ms is None else opened_since_ms
    times = [mark.time_ms for mark in evidence.marks]
    with localcontext(Context(prec=100)):
        for window in evidence.windows:
            if end < window.from_ms:
                state.gap(window.from_ms)
            first, last = bisect_right(times, window.from_ms), bisect_right(times, window.through_ms)
            state.window(window, evidence.marks[first:last])
            end = window.through_ms
        state.result.open_position_seen = state.size is not None and state.size != 0
        if end < end_ms:
            state.gap(end_ms)
    return state.result


class _Attribution:
    def __init__(
        self, owner: Callable[[CashMovement], PositionOwner | None], evidence: PositionEvidence, report_start_ms: int
    ) -> None:
        self.result = PositionAttribution([])
        self.size: Decimal | None = None
        self._position: _OpenPosition | None = None
        self._owner = owner
        self._report_start_ms = report_start_ms
        references = Counter(
            row.trade_id for window in evidence.windows for row in window.movements if row.kind == "TRADE"
        )
        self._duplicate_trades = {trade_id for trade_id, count in references.items() if count > 1}

    def gap(self, through_ms: int) -> None:
        self.result.gap_count += int(through_ms > self._report_start_ms)
        self.size = None
        self._position = None

    def window(self, window: PositionWindow, marks: tuple[PositionMark, ...]) -> None:
        self.result.covered_ms += max(0, window.through_ms - max(window.from_ms, self._report_start_ms))
        events: list[CashMovement | PositionMark] = [*window.movements, *marks]
        events.sort(key=lambda event: event.time_ms)
        for _, group in groupby(events, key=lambda event: event.time_ms):
            rows = tuple(group)
            movements = [row for row in rows if isinstance(row, CashMovement)]
            if movements:
                self._movements(window, movements)
            elif (
                len(rows) == 1
                and isinstance(mark := rows[0], PositionMark)
                and self._position is not None
                and mark.size == self.size
            ):
                self._position.mark(mark)

    def _movements(self, window: PositionWindow, rows: list[CashMovement]) -> None:
        ordered = None
        if not any(row.trade_id in self._duplicate_trades for row in rows if row.kind == "TRADE"):
            ordered = _position_order(rows, self.size)
        if ordered is None:
            self.result.ambiguous_movements += sum(row.time_ms > self._report_start_ms for row in rows)
            self.size = None
            self._position = None
            return
        for row, before, after in ordered:
            self._movement(window, row, before, after)

    def _movement(self, window: PositionWindow, row: CashMovement, before: Decimal, after: Decimal) -> None:
        if (self.size is not None and self.size != before) or before * after < 0:
            self.result.ambiguous_movements += int(row.time_ms > self._report_start_ms)
            self._position = None
        elif row.kind == "TRADE" and abs(after) > abs(before):
            # A USDT linear increase cannot realize existing price P&L.
            owner = self._owner(row) if row.cash_flow == 0 else None
            if before == 0 and owner is not None:
                self._position = _OpenPosition(owner, "long" if after > 0 else "short", row.time_ms, window.revision)
            elif owner is None or (self._position is not None and not self._position.owner.same_strategy(owner)):
                self._position = None
            if owner is not None and self._position is not None:
                self._position.increase(row, owner.decision_midpoint)
        self.size = after
        if self._position is not None:
            self._position.movement(row)
        if before and not after:
            if row.time_ms > self._report_start_ms:
                if self._position is None:
                    self.result.unattributed_closures += 1
                else:
                    self.result.closed.append(self._position.close(row.time_ms, window.reverified_revision))
            self._position = None


def _position_order(
    rows: list[CashMovement], previous_size: Decimal | None
) -> list[tuple[CashMovement, Decimal, Decimal]] | None:
    moves: list[tuple[CashMovement, Decimal, Decimal]] = []
    for row in rows:
        size, quantity = row.size_after, row.quantity
        if size is None or quantity is None or row.kind not in ("TRADE", "SETTLEMENT"):
            return None
        delta = quantity if row.side == "buy" else -quantity
        moves.append((row, size - delta if row.kind == "TRADE" else size, size))
    if len(moves) == 1:
        return moves
    current = previous_size
    if current is None:
        source = {before for _, before, after in moves if before != after}
        destination = {after for _, before, after in moves if before != after}
        starts = source - destination
        if len(starts) != 1:
            return None
        (current,) = starts
    ordered = []
    while moves:
        next_moves = [move for move in moves if move[1] == current]
        if len(next_moves) != 1:
            return None
        (move,) = next_moves
        moves.remove(move)
        ordered.append(move)
        current = move[2]
    return ordered
