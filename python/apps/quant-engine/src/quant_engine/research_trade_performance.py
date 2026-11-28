"""Net closed and terminal-open position P&L reconstructed from native events."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from quant_execution.historical import HistoricalFill, HistoricalResult

_ZERO = Decimal(0)
_USDT_QUANTUM = Decimal("0.00000001")


@dataclass(slots=True)
class _Episode:
    position: Decimal = _ZERO
    cash: Decimal = _ZERO

    def apply(self, fill: HistoricalFill) -> Decimal | None:
        if fill.side not in {"BUY", "SELL"} or fill.quantity <= 0:
            raise ValueError("historical_episode_fill_invalid")
        delta = fill.quantity if fill.side == "BUY" else -fill.quantity
        crosses_flat = self.position * delta < 0 and abs(delta) >= abs(self.position)
        if not crosses_flat:
            self.cash -= delta * fill.price + fill.commission
            self.position += delta
            return None

        # Closing and opening legs share one native commission on a reversal.
        closing_fee = fill.commission * (abs(self.position) / fill.quantity)
        pnl = self.cash + self.position * fill.price - closing_fee
        self.position += delta
        self.cash = -self.position * fill.price - (fill.commission - closing_fee)
        return pnl


def trade_performance(result: HistoricalResult, initial_cash: Decimal) -> dict[str, int | float | None]:
    """Recognize P&L at flat or reversal and reconcile it to the marked account."""
    fills: dict[int, list[HistoricalFill]] = defaultdict(list)
    for fill in result.fills:
        fills[fill.timestamp_ns].append(fill)

    closed: list[Decimal] = []
    episode = _Episode()
    for mark in result.marks:
        if mark.funding_cost and not episode.position:
            raise ValueError("historical_episode_funding_without_position")
        episode.cash -= mark.funding_cost
        for fill in fills.pop(mark.timestamp_ns, ()):
            pnl = episode.apply(fill)
            if pnl is not None:
                closed.append(pnl)
        if episode.position != mark.position:
            raise ValueError("historical_episode_position_mismatch")

    last = result.marks[-1]
    realized = sum(closed, _ZERO)
    open_pnl = episode.cash + last.gross_notional.copy_sign(episode.position) if episode.position else _ZERO
    if fills or abs((realized + open_pnl) - (last.equity - initial_cash)) > _USDT_QUANTUM:
        raise ValueError("historical_episode_equity_mismatch")

    gains = sum((max(pnl, _ZERO) for pnl in closed), _ZERO)
    losses = sum((max(-pnl, _ZERO) for pnl in closed), _ZERO)
    wins = sum(pnl > 0 for pnl in closed)
    return {
        "closed_position_episodes": len(closed),
        "winning_position_episodes": wins,
        "closed_episode_pnl_usdt": float(realized),
        "open_episode_pnl_usdt": float(open_pnl) if episode.position else None,
        "profit_factor": float(gains / losses) if losses else None,
        "win_rate": wins / len(closed) if closed else None,
        "expectancy_usdt": float(realized / len(closed)) if closed else None,
    }
