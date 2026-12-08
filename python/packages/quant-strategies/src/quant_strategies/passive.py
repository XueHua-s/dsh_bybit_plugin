"""Research policies that declare working post-only orders, driven by actual fills."""

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Final, Literal, Protocol

_ZERO = Decimal(0)
type PassiveStrategyId = Literal["grid", "market_making"]
PASSIVE_STRATEGIES: Final[tuple[PassiveStrategyId, ...]] = ("grid", "market_making")
PASSIVE_PARAMETERS: Final[dict[str, dict[str, tuple[int, int, int]]]] = {
    "grid": {"spread_ticks": (1, 1, 10_000), "grid_levels": (3, 1, 12)},
    "market_making": {"spread_ticks": (1, 1, 10_000), "refresh_ms": (1000, 50, 30_000)},
}


@dataclass(frozen=True, slots=True)
class PassiveQuote:
    key: str
    side: Literal["Buy", "Sell"]
    price: Decimal
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class PassiveMarket:
    timestamp_ns: int
    bid: Decimal
    ask: Decimal
    position: Decimal


class PassivePolicy(Protocol):
    def quotes(self, market: PassiveMarket) -> tuple[PassiveQuote, ...]: ...

    def filled(self, key: str, quantity: Decimal) -> None: ...


def _floor(value: Decimal, increment: Decimal) -> Decimal:
    return (value / increment).to_integral_value(rounding=ROUND_FLOOR) * increment


@dataclass(slots=True)
class _GridLevel:
    entry: Decimal
    exit: Decimal
    size: Decimal
    inventory: Decimal = _ZERO


class GridPolicy:
    """Buy at fixed levels and quote exits only for inventory credited to the level."""

    def __init__(self, tick: Decimal, lot: Decimal, quote_budget: Decimal, levels: int, step_ticks: int) -> None:
        self._tick = tick
        self._lot = lot
        self._budget = quote_budget
        self._level_count = levels
        self._spacing = step_ticks * tick
        self._levels: tuple[_GridLevel, ...] | None = None

    def quotes(self, market: PassiveMarket) -> tuple[PassiveQuote, ...]:
        if self._levels is None:
            anchor = _floor((market.bid + market.ask) / 2, self._tick)
            entries = (anchor - self._spacing * (index + 1) for index in range(self._level_count))
            self._levels = tuple(
                _GridLevel(price, price + self._spacing, _floor(self._budget / self._level_count / price, self._lot))
                for price in entries
                if price > 0
            )
        return tuple(
            PassiveQuote(f"sell-{index}", "Sell", row.exit, row.inventory)
            if row.inventory > 0
            else PassiveQuote(f"buy-{index}", "Buy", row.entry, row.size)
            for index, row in enumerate(self._levels)
        )

    def filled(self, key: str, quantity: Decimal) -> None:
        side, identifier = key.split("-", 1)
        assert self._levels is not None
        row = self._levels[int(identifier)]
        row.inventory += quantity if side == "buy" else -quantity
        if not 0 <= row.inventory <= row.size:
            raise RuntimeError("passive_grid_inventory_invalid")


class MarketMakingPolicy:
    """Refresh both quotes on a fixed cadence and reduce size toward the inventory cap."""

    def __init__(
        self,
        tick: Decimal,
        lot: Decimal,
        quote_budget: Decimal,
        max_position: Decimal,
        spread_ticks: int,
        refresh_ms: int,
    ) -> None:
        self._tick = tick
        self._lot = lot
        self._budget = quote_budget
        self._cap = max_position
        self._spread = spread_ticks * tick
        self._cadence_ns = refresh_ms * 1_000_000
        self._next = 0
        self._working: tuple[PassiveQuote, ...] = ()

    def quotes(self, market: PassiveMarket) -> tuple[PassiveQuote, ...]:
        if market.timestamp_ns < self._next:
            return self._working
        self._next = market.timestamp_ns + self._cadence_ns
        mid = (market.bid + market.ask) / 2
        bid = min(market.bid, _floor(mid - self._spread, self._tick))
        ask = max(
            market.ask, ((mid + self._spread) / self._tick).to_integral_value(rounding=ROUND_CEILING) * self._tick
        )
        skew = max(Decimal(-1), min(Decimal(1), market.position / self._cap)) if self._cap else _ZERO
        directions: tuple[tuple[str, Literal["Buy", "Sell"], Decimal, Decimal], ...] = (
            ("bid", "Buy", bid, -skew),
            ("ask", "Sell", ask, skew),
        )
        self._working = tuple(
            PassiveQuote(key, side, price, _floor(self._budget * (1 + shift) / price, self._lot))
            for key, side, price, shift in directions
            if price > 0
        )
        return self._working

    def filled(self, key: str, quantity: Decimal) -> None:
        # A fill reduces the outstanding size until the policy's next refresh.
        self._working = tuple(
            PassiveQuote(quote.key, quote.side, quote.price, max(_ZERO, quote.quantity - quantity))
            if key == quote.key
            else quote
            for quote in self._working
        )
