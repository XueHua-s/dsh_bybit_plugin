"""Deterministic research-only strategies over public derivatives observations."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from typing import Final

from .models import Signal
from .venue_observation import LinearMarketObservation

_Number = int | float
_Settings = Mapping[str, _Number]
_Features = tuple[tuple[str, Decimal], ...]
_Measurement = tuple[float, _Features]
_ZERO = Decimal(0)
_BPS = Decimal(10_000)
VENUE_TIMEFRAME: Final = "1s"


@dataclass(frozen=True, slots=True)
class VenueRule:
    # Each value defines the default and inclusive bounds for a numeric parameter.
    parameters: Mapping[str, tuple[_Number, _Number, _Number]]
    features_required: tuple[str, ...]
    warmup_seconds: int
    entry_condition: str
    measure: Callable[[LinearMarketObservation, _Settings], _Measurement | None]

    def defaults(self) -> dict[str, _Number]:
        return {name: parameter[0] for name, parameter in self.parameters.items()} | {"max_exposure": 1.0}

    def evaluate(self, strategy_id: str, sample: LinearMarketObservation, settings: _Settings) -> Signal:
        measurement = self.measure(sample, settings)
        if measurement is None:
            return Signal(strategy_id, 0.0, False, "venue_input_unavailable")
        exposure, values = measurement
        features = tuple((key, float(value)) for key, value in values)
        if any(not isfinite(value) for _, value in features):
            return Signal(strategy_id, 0.0, False, "nonfinite_venue_measurement")
        return Signal(strategy_id, float(settings["max_exposure"]) * exposure, True, strategy_id, features)


def _sign(value: Decimal) -> float:
    return float((value > 0) - (value < 0))


def _parameter(settings: _Settings, name: str) -> Decimal:
    return Decimal(str(settings[name]))


def _funding_basis(sample: LinearMarketObservation, settings: _Settings) -> _Measurement | None:
    tick = sample.ticker
    if tick is None or tick.mark_price is None or not tick.index_price or tick.funding_rate is None:
        return None
    basis = (tick.mark_price / tick.index_price - 1) * _BPS
    funding = tick.funding_rate * _BPS
    agrees = basis * funding > 0
    ready_signal = abs(basis) >= _parameter(settings, "min_basis_bps") and abs(funding) >= _parameter(
        settings, "min_funding_bps"
    )
    return (-_sign(funding) if agrees and ready_signal else 0.0), (("basis_bps", basis), ("funding_bps", funding))


def _open_interest(sample: LinearMarketObservation, settings: _Settings) -> _Measurement | None:
    tick, baseline = sample.ticker, sample.interest_reference
    if (
        tick is None
        or baseline is None
        or not tick.mark_price
        or tick.open_interest is None
        or not baseline.mark_price
        or not baseline.open_interest
        or not 60_000 <= tick.event_time_ms - baseline.event_time_ms <= 65_000
    ):
        return None
    mark = tick.mark_price / baseline.mark_price - 1
    interest = tick.open_interest / baseline.open_interest - 1
    confirmed = interest >= _parameter(settings, "min_oi_growth") and abs(mark) >= _parameter(settings, "min_mark_move")
    return (_sign(mark) if confirmed else 0.0), (("mark_return", mark), ("open_interest_change", interest))


def _liquidations(sample: LinearMarketObservation, settings: _Settings) -> _Measurement | None:
    flow = sample.liquidations
    if flow is None:
        return None
    total = flow.long_size + flow.short_size
    imbalance = (flow.short_size - flow.long_size) / total if total else _ZERO
    exposure = _sign(imbalance) if abs(imbalance) >= _parameter(settings, "min_imbalance") else 0.0
    return exposure, (("forced_flow_imbalance", imbalance), ("liquidation_count", Decimal(flow.event_count)))


def _orderbook(sample: LinearMarketObservation, settings: _Settings) -> _Measurement | None:
    book = sample.book
    levels = int(settings["depth_levels"])
    if book is None or min(len(book.bid_sizes), len(book.ask_sizes)) < levels:
        return None
    bids, asks = sum(book.bid_sizes[:levels], _ZERO), sum(book.ask_sizes[:levels], _ZERO)
    midpoint = (book.best_bid + book.best_ask) / 2
    if book.best_bid >= book.best_ask or midpoint <= 0 or bids <= 0 or asks <= 0:
        return None
    spread = (book.best_ask - book.best_bid) / midpoint * _BPS
    imbalance = (bids - asks) / (bids + asks)
    tradable_spread = spread <= _parameter(settings, "max_spread_bps")
    exposure = _sign(imbalance) if tradable_spread and abs(imbalance) >= _parameter(settings, "min_imbalance") else 0.0
    return exposure, (("book_imbalance", imbalance), ("spread_bps", spread), ("levels_per_side", Decimal(levels)))


def _volume_profile(sample: LinearMarketObservation, settings: _Settings) -> _Measurement | None:
    trades = sample.trades
    if not trades:
        return None
    low, high = min(trade.price for trade in trades), max(trade.price for trade in trades)
    count = int(settings["price_bins"])
    profile = [_ZERO] * count

    def bucket(price: Decimal) -> int:
        return min(count - 1, int((price - low) * count / (high - low))) if high != low else 0

    for trade in trades:
        profile[bucket(trade.price)] += trade.size
    latest_bin = bucket(trades[0].price)
    peak = max(profile)
    leaders = [index for index, volume in enumerate(profile) if volume == peak]
    # A flat profile or a tied peak has no unique reference level.
    displaced = high != low and len(leaders) == 1 and abs(latest_bin - leaders[0]) >= int(settings["min_bin_distance"])
    exposure = _sign(Decimal(leaders[0] - latest_bin)) if displaced else 0.0
    features = (
        ("profile_low", low),
        ("profile_high", high),
        ("latest_bin", Decimal(latest_bin)),
        ("point_of_control_bin", Decimal(leaders[0] if len(leaders) == 1 else -1)),
        ("matched_base_size", sum(profile, _ZERO)),
    )
    return exposure, features + tuple((f"bin_{index}_base_size", volume) for index, volume in enumerate(profile))


VENUE_RULES: Final[dict[str, VenueRule]] = {
    "funding_basis": VenueRule(
        {"min_basis_bps": (2.0, 0.01, 1_000.0), "min_funding_bps": (0.1, 0.01, 100.0)},
        ("mark_price", "index_price", "funding_rate"),
        1,
        "Follow the non-paying side when the mark-index premium and indicated funding agree above thresholds.",
        _funding_basis,
    ),
    "open_interest_momentum": VenueRule(
        {"min_oi_growth": (0.001, 0.00001, 0.25), "min_mark_move": (0.0005, 0.00001, 0.25)},
        ("open_interest_series", "mark_price"),
        60,
        "Follow mark direction when open interest grows over the latest comparison window.",
        _open_interest,
    ),
    "liquidation_imbalance": VenueRule(
        {"min_imbalance": (0.6, 0.05, 1.0)},
        ("liquidation_window",),
        60,
        "Follow the stronger forced-flow side when liquidated base sizes are imbalanced.",
        _liquidations,
    ),
    "order_book_imbalance": VenueRule(
        {"depth_levels": (5, 1, 20), "min_imbalance": (0.25, 0.05, 1.0), "max_spread_bps": (25.0, 0.1, 100.0)},
        ("order_book",),
        1,
        "Follow the depth imbalance across equal bid and ask levels within the spread limit.",
        _orderbook,
    ),
    "volume_profile": VenueRule(
        {"price_bins": (8, 2, 16), "min_bin_distance": (1, 1, 8)},
        ("public_trade_window",),
        60,
        "Fade the latest trade's displacement from the unique largest-volume price bin.",
        _volume_profile,
    ),
}
