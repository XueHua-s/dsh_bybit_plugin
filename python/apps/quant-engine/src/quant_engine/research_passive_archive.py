"""Validate and seal a finite Bybit public L2 and trade tape in receive order."""

from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .bybit_operator_frame import parse_json_object
from .bybit_order_book import ORDER_BOOK_DEPTH, BybitOrderBook
from .bybit_public_trades import TRADE_ID_PATTERN, PublicTrade
from .market_wire import MAX_CLOCK_SKEW_SECONDS, MAX_EVENT_TIME_MS, MAX_SEQUENCE, market_number
from .research_evaluation import Digest, OpaqueRef, TestnetSymbol
from .research_files import publish_file_once, read_file
from .research_venue_archive import ArchiveModel

MAX_TAPE_BYTES = 32 * 1024 * 1024
MAX_RECORDS = 20_000
MAX_TRADES = 50_000
MAX_CAPTURE_SECONDS = 120
_MS_NS = 1_000_000
_SECOND_NS = 1_000_000_000
_CLOCK_SKEW_MS = MAX_CLOCK_SKEW_SECONDS * 1000
_TimeMs = Annotated[int, Field(gt=0, le=MAX_EVENT_TIME_MS)]
_TimeNs = Annotated[int, Field(gt=0, le=2**63 - 1)]
_Sequence = Annotated[int, Field(gt=0, le=MAX_SEQUENCE)]
_Amount = Annotated[str, Field(min_length=1, max_length=64)]
_Levels = Annotated[tuple[tuple[_Amount, _Amount], ...], Field(max_length=2 * ORDER_BOOK_DEPTH)]


class DepthRecord(ArchiveModel):
    kind: Literal["depth"] = "depth"
    received_ns: _TimeNs
    published_ms: _TimeMs
    matched_ms: _TimeMs
    update_id: _Sequence
    sequence: _Sequence
    snapshot: bool
    bids: _Levels
    asks: _Levels

    def frame(self, symbol: str) -> dict[str, object]:
        return {
            "type": "snapshot" if self.snapshot else "delta",
            "ts": self.published_ms,
            "data": {
                "s": symbol,
                "u": self.update_id,
                "seq": self.sequence,
                "b": [list(level) for level in self.bids],
                "a": [list(level) for level in self.asks],
            },
        }


class TapeTrade(ArchiveModel):
    trade_id: Annotated[str, Field(pattern=TRADE_ID_PATTERN)]
    matched_ms: _TimeMs
    sequence: _Sequence
    side: Literal["Buy", "Sell"]
    price: _Amount
    size: _Amount
    block: bool
    rpi: bool | None

    @classmethod
    def from_public(cls, trade: PublicTrade) -> Self:
        return cls(
            trade_id=trade.trade_id,
            matched_ms=trade.event_time_ms,
            sequence=trade.sequence,
            side=trade.taker_side,
            price=str(trade.price),
            size=str(trade.size),
            block=trade.block_trade,
            rpi=trade.rpi_trade,
        )


class TradesRecord(ArchiveModel):
    kind: Literal["trades"] = "trades"
    received_ns: _TimeNs
    published_ms: _TimeMs
    trades: Annotated[tuple[TapeTrade, ...], Field(min_length=1, max_length=1024)]


type TapeRecord = Annotated[DepthRecord | TradesRecord, Field(discriminator="kind")]


class TapeContinuity:
    """Apply the live book invariants and remember trade identities for the whole tape."""

    def __init__(self, symbol: str) -> None:
        self._symbol = symbol
        self._book = BybitOrderBook(symbol)
        self._seen: dict[str, TapeTrade] = {}
        self._last_received = 0
        self._records = 0
        self._depth_count = 0
        self._last_depth_match_ms = 0
        self._first_ns = 0

    def accept(self, record: TapeRecord, *, deduplicate: bool = False) -> TapeRecord | None:
        if record.received_ns <= self._last_received or self._records == MAX_RECORDS:
            raise ValueError("passive_tape_arrival_invalid")
        if abs(record.received_ns // _MS_NS - record.published_ms) > _CLOCK_SKEW_MS:
            raise ValueError("passive_tape_publish_clock_invalid")
        if self._depth_count == 0 and not isinstance(record, DepthRecord):
            raise ValueError("passive_tape_initial_book_required")
        if isinstance(record, DepthRecord):
            self._depth(record)
        else:
            new = self._trades(record, deduplicate)
            if not new:
                self._last_received = record.received_ns
                return None
            record = record.model_copy(update={"trades": new})
        if self._records == 0:
            self._first_ns = record.received_ns
        self._records += 1
        self._last_received = record.received_ns
        return record

    def _depth(self, record: DepthRecord) -> None:
        prior = self._book.snapshot
        if (
            record.snapshot != (prior is None)
            or not self._last_depth_match_ms <= record.matched_ms <= record.published_ms
            or (prior is not None and record.update_id <= prior.update_id)
        ):
            raise ValueError("passive_tape_book_reset_or_regression")
        now = datetime.fromtimestamp(record.received_ns // _MS_NS / 1000, UTC)
        self._book.apply(record.frame(self._symbol), received_at=now)
        snapshot = self._book.snapshot
        if snapshot is None or not snapshot.bids or not snapshot.asks:
            raise ValueError("passive_tape_sided_book_required")
        self._last_depth_match_ms = record.matched_ms
        self._depth_count += 1

    def _trades(self, record: TradesRecord, deduplicate: bool) -> tuple[TapeTrade, ...]:
        new: list[TapeTrade] = []
        for trade in record.trades:
            if (
                not 0 <= record.published_ms - trade.matched_ms <= _CLOCK_SKEW_MS
                or market_number(trade.price) is None
                or market_number(trade.size) is None
            ):
                raise ValueError("passive_tape_trade_invalid")
            known = self._seen.get(trade.trade_id)
            if known is not None:
                if not deduplicate or known != trade:
                    raise ValueError("passive_tape_trade_id_conflict")
                continue
            if len(self._seen) == MAX_TRADES:
                raise ValueError("passive_tape_trade_limit")
            self._seen[trade.trade_id] = trade
            new.append(trade)
        return tuple(new)

    def finish(self, ended_ns: int) -> None:
        if (
            self._depth_count < 2
            or ended_ns <= self._last_received
            or ended_ns - self._first_ns > MAX_CAPTURE_SECONDS * _SECOND_NS
        ):
            raise ValueError("passive_tape_capture_coverage_invalid")


class PassiveArchive(ArchiveModel):
    format_version: Literal[1] = 1
    dataset_version: OpaqueRef
    symbol: TestnetSymbol
    source: Literal["bybit_testnet_public", "offline_fixture"]
    capture_implementation_sha256: Digest
    ended_ns: _TimeNs
    records: Annotated[tuple[TapeRecord, ...], Field(min_length=2, max_length=MAX_RECORDS)]

    @model_validator(mode="after")
    def validate_timeline(self) -> Self:
        validator = TapeContinuity(self.symbol)
        for record in self.records:
            validator.accept(record)
        validator.finish(self.ended_ns)
        return self

    def identity(self, digest: str) -> dict[str, object]:
        return {
            "dataset_version": self.dataset_version,
            "symbol": self.symbol,
            "source": self.source,
            "archive_bytes_sha256": digest,
            "capture_implementation_sha256": self.capture_implementation_sha256,
            "depth_records": sum(isinstance(record, DepthRecord) for record in self.records),
            "trades": sum(len(record.trades) for record in self.records if isinstance(record, TradesRecord)),
            "first_received_ns": self.records[0].received_ns,
            "ended_ns": self.ended_ns,
        }


def write_passive_archive(archive: PassiveArchive, destination: Path) -> str:
    encoded = (archive.model_dump_json() + "\n").encode()
    if len(encoded) > MAX_TAPE_BYTES:
        raise ValueError("passive_tape_size")
    publish_file_once(destination, encoded)
    return sha256(encoded).hexdigest()


def load_passive_archive(path: Path) -> tuple[PassiveArchive, str]:
    data = read_file(path, MAX_TAPE_BYTES)
    parse_json_object(data)
    return PassiveArchive.model_validate_json(data), sha256(data).hexdigest()
