"""Clock-driven synthetic input owned by the native paper service."""

from dataclasses import replace
from decimal import Decimal

from quant_execution.paper_models import PaperFixture, PaperSnapshot

from .paper_config import PaperConfig
from .strategy_selector import Regime
from .synthetic_fixture_registry import (
    PAPER_FIXTURE_TTL_NS,
    PaperFixtureBundle,
    SyntheticBar,
    SyntheticFixtureRegistry,
    SyntheticSelectionEvidence,
)

_SECOND = 1_000_000_000
_WINDOW = 32
_FIXTURE_ID = "builtin-synthetic"


class FixtureSuperseded(ValueError):
    """A prepared decision no longer matches the native book."""


def matches_native_quote(native: PaperSnapshot, fixture: PaperFixture) -> bool:
    depth = fixture.initial_depth
    current = next((item for item in native.instruments if item.symbol == fixture.instrument.symbol), None)
    return current is not None and (
        current.market_timestamp_ns,
        current.bid,
        current.ask,
        current.bid_size,
        current.ask_size,
    ) == (depth.timestamp_ns, depth.bid, depth.ask, depth.bid_size, depth.ask_size)


class BuiltinPaperMarket:
    """Publish immutable fixture versions after the owner advances the native book."""

    def __init__(self, config: PaperConfig) -> None:
        if len(config.fixtures) != 1 or config.fixtures[0].instrument.symbol != "BTCUSDT":
            raise ValueError("builtin_fixture_requires_canonical_instrument")
        self._seed = config.fixtures[0]
        self._start = self._seed.initial_depth.timestamp_ns
        if self._start <= _WINDOW * _SECOND:
            raise ValueError("builtin_fixture_timestamp_unavailable")
        self._active = self._at(self._start)

    @property
    def only_bundle(self) -> PaperFixtureBundle:
        return self._active

    def resolve(self, fixture_id: str, bundle_digest: str | None = None) -> PaperFixtureBundle:
        bundle = self._active
        if fixture_id != bundle.fixture_id or (bundle_digest is not None and bundle_digest != bundle.digest):
            raise ValueError("fixture_identity_mismatch")
        return bundle

    def snapshot(self, fixture_id: str, *, now_ns: int, ttl_ns: int) -> dict[str, object]:
        return self.resolve(fixture_id).snapshot(now_ns=now_ns, ttl_ns=ttl_ns)

    def for_time(self, now_ns: int) -> PaperFixtureBundle:
        current = self._active
        return current if now_ns - current.observed_at_ns < PAPER_FIXTURE_TTL_NS else self._at(now_ns)

    def publish(self, bundle: PaperFixtureBundle, native: PaperSnapshot) -> None:
        if not matches_native_quote(native, bundle.fixtures[0]):
            raise ValueError("synthetic_publication_mismatch")
        self._active = bundle

    def _price(self, index: int) -> Decimal:
        # A bounded triangle avoids unbounded price growth while providing changing regimes.
        steps = index if index < 0 else 128 - abs(128 - index % 256)
        return self._seed.initial_depth.ask + self._seed.instrument.price_increment * (steps * 50)

    def _at(self, now_ns: int) -> PaperFixtureBundle:
        index = (now_ns - self._start) // _SECOND
        tick = self._seed.instrument.price_increment
        bars = []
        for step in range(index - _WINDOW + 1, index + 1):
            close = self._price(step)
            bars.append(
                SyntheticBar(
                    self._start + step * _SECOND,
                    close - tick * 10,
                    close + tick * 20,
                    close - tick * 20,
                    close,
                    Decimal(10),
                )
            )
        seed = self._seed
        ask = self._price(index)
        depth = replace(
            seed.initial_depth,
            bid=ask - (seed.initial_depth.ask - seed.initial_depth.bid),
            ask=ask,
            timestamp_ns=now_ns,
            symbol=seed.instrument.symbol,
        )
        fixture = replace(seed, initial_depth=depth)
        evidence = SyntheticSelectionEvidence(
            "sma_cross",
            "0.1.0",
            "fixture-approval:builtin-synthetic",
            1.0,
            0.8,
            2.0,
            "fixture-evidence:builtin-synthetic",
            now_ns - _SECOND,
            now_ns + PAPER_FIXTURE_TTL_NS,
            64,
            (Regime.TREND_UP, Regime.TREND_DOWN, Regime.RANGE, Regime.VOLATILE),
            True,
        )
        symbol = seed.instrument.symbol
        return PaperFixtureBundle(_FIXTURE_ID, (fixture,), {symbol: tuple(bars)}, {symbol: (evidence,)}, ())


type PaperFixtureSource = SyntheticFixtureRegistry | BuiltinPaperMarket
