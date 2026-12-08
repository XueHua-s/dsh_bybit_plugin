"""Credential-free prospective observations for simulated research only."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from time import time_ns
from urllib.parse import urlencode

from quant_data.admission_contracts import PaperFundingSettlement

from .bybit_http_provider import (
    PUBLIC_FUNDING_HISTORY_PATH,
    PUBLIC_PAPER_ORDERBOOK_PATH,
    PUBLIC_PAPER_TICKERS_PATH,
    TESTNET_ENDPOINT,
    ReadTransport,
    UrllibReadTransport,
)
from .bybit_klines import (
    HOUR_MS,
    KLINE_PATH,
    LINEAR_USDT,
    ClosedCandle,
    ClosedKlines,
    closed_window_query,
    parse_closed_klines,
)
from .bybit_preflight import ProviderUnavailable
from .bybit_report_reader import parse_v5_result
from .bybit_risk_reference import MARK_HISTORY_PATH
from .models import InstrumentSpec
from .paper_models import PaperDepth

_NS_PER_MS = 1_000_000
_MINUTE_MS = 60_000
_MAX_BOOK_AGE_MS = 15_000
_DECIMAL = re.compile(r"-?[0-9]{1,18}(?:\.[0-9]{1,12})?\Z")


@dataclass(frozen=True, slots=True)
class PaperMarketSample:
    depth: PaperDepth
    candles: ClosedKlines
    funding_rate: Decimal
    next_funding_ms: int
    sequence: int
    funding_period_ms: int
    signal_funding: tuple[int, Decimal] | None = None


@dataclass(frozen=True, slots=True)
class PublicResearchHistory:
    instrument: InstrumentSpec
    funding_interval_hours: int
    candles: tuple[ClosedCandle, ...]
    funding: tuple[tuple[int, Decimal], ...]


class BybitPaperMarket:
    """Own the public Testnet observation join without a credential resolver."""

    def __init__(
        self, symbol: str, transport: ReadTransport | None = None, *, signal_delay_hours: int | None = None
    ) -> None:
        if re.fullmatch(LINEAR_USDT, symbol) is None:
            raise ValueError("invalid_paper_market_symbol")
        if signal_delay_hours is not None and not 1 <= signal_delay_hours <= 24:
            raise ValueError("invalid_paper_signal_delay")
        self._symbol = symbol
        self._transport = UrllibReadTransport() if transport is None else transport
        self._candles: ClosedKlines | None = None
        self._funding_period_ms: int | None = None
        self._signal_delay_hours = signal_delay_hours
        self._signal_funding: tuple[int, Decimal] | None = None

    def _get(self, path: str, **filters: str) -> Mapping[str, object]:
        query = urlencode({"category": "linear", "symbol": self._symbol, **filters})
        return parse_v5_result(self._transport.get(TESTNET_ENDPOINT + path, query, {}, 3.0))

    def instrument(self) -> InstrumentSpec:
        row = self._single_row("/v5/market/instruments-info")
        if (
            row.get("status") != "Trading"
            or row.get("settleCoin") != "USDT"
            or row.get("contractType") != "LinearPerpetual"
            or row.get("baseCoin") != self._symbol.removesuffix("USDT")
        ):
            raise ProviderUnavailable("paper_instrument_scope_mismatch")
        price, lot = row.get("priceFilter"), row.get("lotSizeFilter")
        if not isinstance(price, Mapping) or not isinstance(lot, Mapping):
            raise ProviderUnavailable("paper_instrument_rules_unavailable")
        minutes = _integer(row.get("fundingInterval"))
        if minutes > 1440:
            raise ProviderUnavailable("paper_funding_period_invalid")
        self._funding_period_ms = minutes * _MINUTE_MS
        return InstrumentSpec(
            self._symbol,
            self._symbol.removesuffix("USDT"),
            _positive(price.get("tickSize")),
            _positive(lot.get("qtyStep")),
            _positive(lot.get("minOrderQty")),
            _positive(lot.get("maxOrderQty")),
            _positive(lot.get("minNotionalValue")),
        )

    def sample(self) -> PaperMarketSample:
        period = self._funding_period_ms
        if period is None:
            raise ProviderUnavailable("paper_funding_period_unavailable")
        end_ms = time_ns() // _NS_PER_MS // HOUR_MS * HOUR_MS
        cutoff = end_ms - (self._signal_delay_hours or 0) * HOUR_MS
        if self._candles is None or self._candles.end_ms != cutoff:
            query = closed_window_query(self._symbol, cutoff)
            self._candles = parse_closed_klines(self._get(KLINE_PATH, **query), self._symbol, cutoff)
        if self._signal_delay_hours is not None:
            settlement = cutoff // period * period
            if self._signal_funding is None or self._signal_funding[0] != settlement:
                (self._signal_funding,) = self._history_funding((settlement,))
        ticker = self._single_row(PUBLIC_PAPER_TICKERS_PATH)
        book = self._get(PUBLIC_PAPER_ORDERBOOK_PATH, limit="1")
        if book.get("s") != self._symbol:
            raise ProviderUnavailable("paper_quote_symbol_mismatch")
        cts, published, sequence = (_integer(book.get(field)) for field in ("cts", "ts", "seq"))
        now = time_ns() // _NS_PER_MS
        if not 0 <= now - cts <= _MAX_BOOK_AGE_MS or not cts <= published <= now or cts // HOUR_MS * HOUR_MS != end_ms:
            raise ProviderUnavailable("paper_quote_clock_invalid")
        bid, bid_size = _level(book.get("b"))
        ask, ask_size = _level(book.get("a"))
        rate = _number(ticker.get("fundingRate"))
        next_funding = _integer(ticker.get("nextFundingTime"))
        if bid > ask or abs(rate) > Decimal("0.1") or not now < next_funding <= now + period:
            raise ProviderUnavailable("paper_quote_or_funding_invalid")
        return PaperMarketSample(
            PaperDepth(bid, ask, bid_size, ask_size, cts * _NS_PER_MS, self._symbol),
            self._candles,
            rate,
            next_funding,
            sequence,
            period,
            self._signal_funding,
        )

    def history(self, first_ms: int, end_ms: int) -> PublicResearchHistory:
        """Fetch a complete half-open range of settled public hourly inputs."""
        if (
            first_ms <= 0
            or first_ms % HOUR_MS
            or end_ms % HOUR_MS
            or not HOUR_MS <= end_ms - first_ms <= 4096 * HOUR_MS
            or end_ms > time_ns() // _NS_PER_MS
        ):
            raise ValueError("research_market_history_range_invalid")
        instrument = self.instrument()
        period = self._funding_period_ms
        if period is None or period % HOUR_MS:
            raise ValueError("research_market_funding_interval_invalid")
        candles: list[ClosedCandle] = []
        for start in range(first_ms, end_ms, 1000 * HOUR_MS):
            page_end = min(end_ms, start + 1000 * HOUR_MS)
            count = (page_end - start) // HOUR_MS
            query = closed_window_query(self._symbol, page_end, count=count)
            page = parse_closed_klines(self._get(KLINE_PATH, **query), self._symbol, page_end, count=count)
            candles.extend(page.candles)
        settlement_start = (first_ms + period - 1) // period * period
        periods = tuple(range(settlement_start, end_ms, period))
        rates = tuple(
            item
            for offset in range(0, len(periods), 200)
            for item in self._history_funding(periods[offset : offset + 200])
        )
        return PublicResearchHistory(instrument, period // HOUR_MS, tuple(candles), rates)

    def _history_funding(self, expected: tuple[int, ...]) -> tuple[tuple[int, Decimal], ...]:
        result = self._get(
            PUBLIC_FUNDING_HISTORY_PATH,
            startTime=str(expected[0] - 1),
            endTime=str(expected[-1]),
            limit=str(len(expected)),
        )
        rows = result.get("list")
        if result.get("category") != "linear" or not isinstance(rows, list) or len(rows) != len(expected):
            raise ProviderUnavailable("research_market_funding_incomplete")
        rates: dict[int, Decimal] = {}
        for row in rows:
            if not isinstance(row, Mapping) or row.get("symbol") != self._symbol:
                raise ProviderUnavailable("research_market_funding_scope_invalid")
            timestamp = _integer(row.get("fundingRateTimestamp"))
            rate = _number(row.get("fundingRate"))
            if timestamp in rates or abs(rate) > Decimal("0.1"):
                raise ProviderUnavailable("research_market_funding_row_invalid")
            rates[timestamp] = rate
        if set(rates) != set(expected):
            raise ProviderUnavailable("research_market_funding_unaligned")
        return tuple((timestamp, rates[timestamp]) for timestamp in expected)

    def funding(self, settled_at_ms: int) -> PaperFundingSettlement:
        if not _MINUTE_MS < settled_at_ms <= time_ns() // _NS_PER_MS or settled_at_ms % _MINUTE_MS:
            raise ProviderUnavailable("paper_funding_time_invalid")
        history = self._get(
            PUBLIC_FUNDING_HISTORY_PATH, startTime=str(settled_at_ms - 1), endTime=str(settled_at_ms), limit="1"
        )
        entries = history.get("list")
        if history.get("category") != "linear" or not isinstance(entries, list) or len(entries) != 1:
            raise ProviderUnavailable("paper_settled_funding_unavailable")
        row = entries[0]
        if (
            not isinstance(row, Mapping)
            or row.get("symbol") != self._symbol
            or _integer(row.get("fundingRateTimestamp")) != settled_at_ms
        ):
            raise ProviderUnavailable("paper_settled_funding_mismatch")
        rate = _number(row.get("fundingRate"))
        if abs(rate) > Decimal("0.1"):
            raise ProviderUnavailable("paper_settled_funding_rate_invalid")
        mark_start = settled_at_ms - _MINUTE_MS
        mark = self._get(MARK_HISTORY_PATH, interval="1", start=str(mark_start), end=str(settled_at_ms - 1), limit="1")
        rows = mark.get("list")
        if (
            mark.get("category") != "linear"
            or mark.get("symbol") != self._symbol
            or not isinstance(rows, list)
            or len(rows) != 1
        ):
            raise ProviderUnavailable("paper_funding_mark_unavailable")
        candle = rows[0]
        if not isinstance(candle, list) or len(candle) != 5 or candle[0] != str(mark_start):
            raise ProviderUnavailable("paper_funding_mark_unaligned")
        opened, high, low, close = map(_positive, candle[1:])
        if not low <= min(opened, close) <= max(opened, close) <= high:
            raise ProviderUnavailable("paper_funding_mark_invalid")
        return PaperFundingSettlement(self._symbol, settled_at_ms, rate, close)

    def _single_row(self, path: str) -> Mapping[str, object]:
        result = self._get(path)
        rows = result.get("list")
        if result.get("category") != "linear" or not isinstance(rows, list) or len(rows) != 1:
            raise ProviderUnavailable("paper_public_rows_unavailable")
        row = rows[0]
        if not isinstance(row, Mapping) or row.get("symbol") != self._symbol:
            raise ProviderUnavailable("paper_public_scope_mismatch")
        return row


def _number(value: object) -> Decimal:
    if not isinstance(value, str) or _DECIMAL.fullmatch(value) is None:
        raise ProviderUnavailable("paper_public_number_invalid")
    return Decimal(value)


def _positive(value: object) -> Decimal:
    amount = _number(value)
    if amount <= 0:
        raise ProviderUnavailable("paper_public_number_invalid")
    return amount


def _integer(value: object) -> int:
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 18:
        value = int(value)
    if type(value) is not int or not 0 < value < 2**63:
        raise ProviderUnavailable("paper_public_clock_invalid")
    return value


def _level(levels: object) -> tuple[Decimal, Decimal]:
    if not isinstance(levels, list) or len(levels) != 1:
        raise ProviderUnavailable("paper_public_depth_unavailable")
    pair = levels[0]
    if not isinstance(pair, list) or len(pair) != 2:
        raise ProviderUnavailable("paper_public_depth_unavailable")
    return _positive(pair[0]), _positive(pair[1])
