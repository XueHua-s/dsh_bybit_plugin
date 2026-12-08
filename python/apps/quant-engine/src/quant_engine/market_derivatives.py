"""Apply published ticker fields and retain bounded current-connection comparisons."""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Self

from quant_strategies.venue_observation import PerpetualTick

from .market_wire import market_number

_WIRE_FIELDS = {
    "markPrice": "mark_price",
    "indexPrice": "index_price",
    "fundingRate": "funding_rate",
    "openInterest": "open_interest",
}


@dataclass(frozen=True, slots=True)
class DerivativeFields:
    """An omitted field is unchanged in a delta. An explicit invalid field clears the observation."""

    values: tuple[tuple[str, Decimal | None], ...] = ()

    @classmethod
    def from_wire(cls, item: Mapping[str, object]) -> Self:
        values = []
        for key, field in _WIRE_FIELDS.items():
            if key not in item:
                continue
            signed_rate = key == "fundingRate"
            value = market_number(
                item[key], allow_zero=signed_rate or key == "openInterest", allow_negative=signed_rate
            )
            if signed_rate and value is not None and abs(value) > Decimal("0.1"):
                value = None
            values.append((field, value))
        return cls(tuple(values))

    def with_delta(self, delta: "DerivativeFields") -> "DerivativeFields":
        if not delta.values:
            return self
        return DerivativeFields(tuple((dict(self.values) | dict(delta.values)).items()))

    def tick(self, event_time_ms: int) -> PerpetualTick:
        values = dict(self.values)
        return PerpetualTick(
            event_time_ms,
            values.get("mark_price"),
            values.get("index_price"),
            values.get("funding_rate"),
            values.get("open_interest"),
        )


class InterestHistory:
    """Bound history to one ticker observation per second per active symbol."""

    def __init__(self) -> None:
        self._history: dict[str, deque[PerpetualTick]] = {}

    def observe(self, symbol: str, tick: PerpetualTick) -> None:
        if tick.mark_price is None or tick.open_interest is None:
            return
        history = self._history.get(symbol)
        if history is None:
            history = self._history[symbol] = deque(maxlen=128)
        if history and history[-1].event_time_ms // 1000 == tick.event_time_ms // 1000:
            history[-1] = tick
        else:
            history.append(tick)

    def reference(self, symbol: str, event_time_ms: int) -> PerpetualTick | None:
        history = self._history.get(symbol)
        if history is None:
            return None
        for tick in reversed(history):
            elapsed = event_time_ms - tick.event_time_ms
            if elapsed >= 60_000:
                return tick if elapsed <= 65_000 else None
        return None
