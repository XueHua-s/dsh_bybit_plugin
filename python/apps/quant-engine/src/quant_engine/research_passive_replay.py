"""Translate a sealed depth and trade tape into native passive strategy evidence."""

from collections import deque
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal

from nautilus_trader.model.data import BookOrder, OrderBookDelta, OrderBookDeltas, QuoteTick, TradeTick
from nautilus_trader.model.enums import AggressorSide, BookAction, OrderSide, RecordFlag
from nautilus_trader.model.identifiers import TradeId
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.objects import Price, Quantity
from pydantic import Field
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.fixtures import make_instrument
from quant_execution.models import InstrumentSpec
from quant_execution.passive_replay import NativeMarketEvent, PassiveFunding, PassiveReplay, replay_passive_orders
from quant_strategies.passive import GridPolicy, MarketMakingPolicy, PassiveStrategyId

from .bybit_operator_frame import parse_json_object
from .bybit_order_book import BybitOrderBook, OrderBookSnapshot
from .research_files import read_file
from .research_history import _CostBps, _Fraction, _Instrument, _Positive, artifact_digest
from .research_metrics import execution_trace, replay_metrics
from .research_passive_archive import DepthRecord, PassiveArchive
from .research_venue_archive import ArchiveModel
from .research_venue_replay import VenueFundingSettlement

_BPS = Decimal(10_000)
_MS_NS = 1_000_000
_ZERO = Decimal(0)
_METHOD = "recorded_l2_post_only_native_queue_v1"


class PassiveReplayInputs(ArchiveModel):
    format_version: Literal[1] = 1
    instrument: _Instrument
    initial_cash: _Positive
    exposure_fraction: _Fraction
    maker_fee_bps: _CostBps
    quote_budget_usdt: _Positive
    spread_ticks: Annotated[int, Field(ge=1, le=10_000)]
    grid_levels: Annotated[int, Field(ge=1, le=12)] = 3
    refresh_ms: Annotated[int, Field(ge=50, le=30_000)] = 1000
    funding_interval_hours: Annotated[int, Field(ge=1, le=24)]
    settled_funding: Annotated[tuple[VenueFundingSettlement, ...], Field(max_length=1)]


class PassiveReplaySpec(PassiveReplayInputs):
    strategy: PassiveStrategyId


def load_passive_spec(path: Path) -> PassiveReplaySpec:
    source = read_file(path, 65_536)
    parse_json_object(source)
    return PassiveReplaySpec.model_validate_json(source)


def _units(value: Decimal, increment: Decimal) -> None:
    if value > 1_000_000_000 or value % increment:
        raise ValueError("passive_replay_market_increment_mismatch")


def _book_updates(
    instrument: CryptoPerpetual, previous: OrderBookSnapshot | None, snapshot: OrderBookSnapshot, timestamp: int
) -> OrderBookDeltas | None:
    deltas = []
    for side, before, after in (
        (OrderSide.BUY, () if previous is None else previous.bids, snapshot.bids),
        (OrderSide.SELL, () if previous is None else previous.asks, snapshot.asks),
    ):
        old, new = dict(before), dict(after)
        for price in old.keys() | new.keys():
            if old.get(price) == new.get(price):
                continue
            size = new.get(price, _ZERO)
            _units(price, instrument.price_increment.as_decimal())
            _units(size, instrument.size_increment.as_decimal())
            action = BookAction.DELETE if size == 0 else BookAction.UPDATE if price in old else BookAction.ADD
            order = BookOrder(
                side, Price(price, instrument.price_precision), Quantity(size, instrument.size_precision), 0
            )
            deltas.append((action, order))
    if not deltas:
        return None
    # Stable ordering also keeps deletions ahead of adds at the same timestamp.
    deltas.sort(key=lambda row: (row[0] != BookAction.DELETE, row[1].side, row[1].price.raw))
    updates = [
        OrderBookDelta(
            instrument.id,
            action,
            order,
            RecordFlag.F_LAST.value if index == len(deltas) - 1 else 0,
            snapshot.sequence,
            timestamp,
            timestamp,
        )
        for index, (action, order) in enumerate(deltas)
    ]
    return OrderBookDeltas(instrument.id, updates)


def _quote(instrument: CryptoPerpetual, book: OrderBookSnapshot, timestamp: int) -> QuoteTick:
    (bid, bid_size), (ask, ask_size) = book.bids[0], book.asks[0]
    return QuoteTick(
        instrument.id,
        Price(bid, instrument.price_precision),
        Price(ask, instrument.price_precision),
        Quantity(bid_size, instrument.size_precision),
        Quantity(ask_size, instrument.size_precision),
        timestamp,
        timestamp,
    )


def _apply_depth(book: BybitOrderBook, symbol: str, record: DepthRecord) -> OrderBookSnapshot:
    now = datetime.fromtimestamp(record.received_ns // _MS_NS / 1000, UTC)
    book.apply(record.frame(symbol), received_at=now)
    current = book.snapshot
    assert current is not None
    return current


def _market_data(
    archive: PassiveArchive, settings: PassiveReplayInputs, instrument: CryptoPerpetual, bounds: tuple[int, int]
) -> tuple[PassiveReplay, dict[str, int]]:
    first_index, stop_index = bounds
    if not 0 <= first_index < stop_index <= len(archive.records):
        raise ValueError("passive_replay_bounds_invalid")
    opening = archive.records[first_index]
    if not isinstance(opening, DepthRecord):
        raise TypeError("passive_replay_opening_book_required")
    stop_ns = archive.records[stop_index].received_ns if stop_index < len(archive.records) else archive.ended_ns
    cursor = 0
    book = BybitOrderBook(archive.symbol)
    events: list[NativeMarketEvent] = []
    funding: dict[int, PassiveFunding] = {}
    skipped = {"outside_lit_book": 0, "future_exchange_clock": 0, "before_last_book_observation": 0}
    last_depth_ns = 0
    cadence = settings.funding_interval_hours * HOUR_MS * _MS_NS
    first = archive.records[0].received_ns
    expected = tuple(range((first // cadence + 1) * cadence, archive.ended_ns, cadence))
    if tuple(row.timestamp_ms * _MS_NS for row in settings.settled_funding) != expected:
        raise ValueError("passive_replay_funding_coverage_invalid")
    settlements = deque(
        row for row in settings.settled_funding if opening.received_ns < row.timestamp_ms * _MS_NS < stop_ns
    )

    def apply_funding(through: int) -> None:
        nonlocal cursor
        while settlements and (time := settlements[0].timestamp_ms * _MS_NS) <= through:
            settlement = settlements.popleft()
            current = book.snapshot
            assert current is not None
            cursor = max(time, cursor + 1)
            events.append(_quote(instrument, current, cursor))
            funding[cursor] = PassiveFunding(settlement.rate, settlement.mark)

    for record in archive.records[:first_index]:
        if isinstance(record, DepthRecord):
            _apply_depth(book, archive.symbol, record)
    for index in range(first_index, stop_index):
        record = archive.records[index]
        apply_funding(record.received_ns)
        cursor = max(record.received_ns, cursor + 1)
        if isinstance(record, DepthRecord):
            last_depth_ns = record.received_ns
            old = book.snapshot if index != first_index else None
            current = _apply_depth(book, archive.symbol, record)
            updates = _book_updates(instrument, old, current, cursor)
            if updates is not None:
                events.append(updates)
            events.append(_quote(instrument, current, cursor))
            continue
        for trade in record.trades:
            if trade.block or trade.rpi:
                skipped["outside_lit_book"] += 1
                continue
            matched = trade.matched_ms * _MS_NS
            if matched > record.received_ns:
                skipped["future_exchange_clock"] += 1
                continue
            if trade.matched_ms <= last_depth_ns // _MS_NS:
                # A late print must not consume queue ahead of orders just posted on a newer observation.
                skipped["before_last_book_observation"] += 1
                continue
            price, size = Decimal(trade.price), Decimal(trade.size)
            _units(price, instrument.price_increment.as_decimal())
            _units(size, instrument.size_increment.as_decimal())
            events.append(
                TradeTick(
                    instrument.id,
                    Price(price, instrument.price_precision),
                    Quantity(size, instrument.size_precision),
                    AggressorSide.BUYER if trade.side == "Buy" else AggressorSide.SELLER,
                    TradeId(trade.trade_id),
                    matched,
                    cursor,
                )
            )
            cursor += 1
    apply_funding(stop_ns)
    if events[-1].ts_init >= stop_ns:
        raise ValueError("passive_replay_window_clock_exhausted")
    terminal = stop_ns
    latest = book.snapshot
    assert latest is not None
    events.append(_quote(instrument, latest, terminal))
    return PassiveReplay(tuple(events), funding, terminal), skipped


def measure_passive_run(
    archive: PassiveArchive, settings: PassiveReplayInputs, strategy: PassiveStrategyId, bounds: tuple[int, int]
) -> tuple[dict[str, object], dict[str, int | float | bool | None], dict[str, int]]:
    rules = settings.instrument
    budget = settings.initial_cash * settings.exposure_fraction
    if settings.quote_budget_usdt > budget:
        raise ValueError("passive_replay_quote_budget_exceeds_allocation")
    instrument = InstrumentSpec(
        archive.symbol,
        archive.symbol.removesuffix("USDT"),
        rules.price_increment,
        rules.size_increment,
        rules.min_quantity,
        rules.max_quantity,
        rules.min_notional,
        maker_fee=settings.maker_fee_bps / _BPS,
    )
    timeline, skipped = _market_data(archive, settings, make_instrument(instrument), bounds)
    opening = timeline.events[1]
    assert isinstance(opening, QuoteTick)
    if strategy == "grid":
        policy = GridPolicy(
            rules.price_increment,
            rules.size_increment,
            settings.quote_budget_usdt,
            settings.grid_levels,
            settings.spread_ticks,
        )
    else:
        policy = MarketMakingPolicy(
            rules.price_increment,
            rules.size_increment,
            settings.quote_budget_usdt,
            budget / opening.ask_price.as_decimal(),
            settings.spread_ticks,
            settings.refresh_ms,
        )
    evidence = replay_passive_orders(
        instrument,
        timeline,
        policy,
        initial_cash=settings.initial_cash,
        exposure_fraction=settings.exposure_fraction,
    )
    trace = execution_trace(evidence.result) | {
        "order_lifecycle": [
            {
                "key": row.key,
                "order_id": row.order_id,
                "timestamp_ns": row.timestamp_ns,
                "status": row.state,
                "price": row.price,
                "quantity": row.quantity,
            }
            for row in evidence.lifecycle
        ]
    }
    metrics = replay_metrics(evidence.result, settings.initial_cash, slippage_bps=_ZERO, hourly=False)
    return trace, metrics, skipped


def passive_implementation_digest() -> str:
    source_files = {
        "quant_engine": (
            "bybit_order_book.py",
            "market_wire.py",
            "research_passive_archive.py",
            "research_passive_datasets.py",
            "research_passive_replay.py",
            "research_metrics.py",
            "research_trade_performance.py",
        ),
        "quant_execution": ("passive_fills.py", "passive_replay.py", "fixtures.py", "historical.py"),
        "quant_strategies": ("passive.py",),
    }
    return artifact_digest(
        {
            f"{package}/{name}": sha256(files(package).joinpath(name).read_bytes()).hexdigest()
            for package, names in source_files.items()
            for name in names
        }
    )


def run_passive_study(archive: PassiveArchive, digest: str, settings: PassiveReplaySpec) -> dict[str, object]:
    trace, metrics, skipped = measure_passive_run(archive, settings, settings.strategy, (0, len(archive.records)))
    return {
        **archive.identity(digest),
        "engine": "nautilus_trader",
        "engine_version": version("nautilus_trader"),
        "method": _METHOD,
        "implementation_sha256": passive_implementation_digest(),
        "strategy_id": settings.strategy,
        "research_only": True,
        "deployment_eligible": False,
        "assumptions": settings.model_dump(mode="json") | {"skipped_trade_counts": skipped},
        "metrics": metrics,
        "trace_sha256": artifact_digest(trace),
        "trace": trace,
    }
