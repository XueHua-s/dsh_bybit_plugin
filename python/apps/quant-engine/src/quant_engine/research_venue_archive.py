"""Seal and validate sampled public market inputs with their observation times."""

from dataclasses import asdict
from decimal import Decimal
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from time import time_ns
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from quant_strategies.venue_observation import BookObservation, LinearMarketObservation, PerpetualTick

from .market_venue_api import VenueCoverage, VenueEvidenceResponse
from .research_evaluation import Digest, OpaqueRef, TestnetSymbol
from .research_files import publish_file_once, read_file
from .research_history import artifact_digest

MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
MAX_OBSERVATIONS = 4096
MIN_OBSERVATIONS = 9
MAX_BOOK_AGE_MS = 5000
Timestamp = Annotated[int, Field(gt=0, le=2**53 - 1)]
Interval = Annotated[int, Field(ge=1000, le=60_000)]


class ArchiveModel(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")


def _bounded_amount(amount: Decimal, *, minimum: Decimal | int = 0, maximum: Decimal | int = 1_000_000_000) -> bool:
    return (
        amount.is_finite()
        and minimum <= amount <= maximum
        and (not amount or amount.adjusted() >= -24)
        and len(amount.as_tuple().digits) <= 64
    )


def _tick_valid(tick: PerpetualTick, captured: int) -> bool:
    return (
        0 < tick.event_time_ms <= captured
        and all(
            value is None or (_bounded_amount(value) and value > 0) for value in (tick.mark_price, tick.index_price)
        )
        and (tick.open_interest is None or _bounded_amount(tick.open_interest))
        and (
            tick.funding_rate is None
            or _bounded_amount(tick.funding_rate, minimum=Decimal("-0.1"), maximum=Decimal("0.1"))
        )
    )


class VenueArchiveSample(ArchiveModel):
    observation: LinearMarketObservation
    inputs_sha256: Digest
    coverage: VenueCoverage

    @classmethod
    def from_response(cls, response: VenueEvidenceResponse) -> "VenueArchiveSample":
        return cls(observation=response.inputs, inputs_sha256=response.inputs_sha256, coverage=response.coverage)

    @property
    def captured_at_ms(self) -> int:
        return self.observation.captured_at_ms

    def execution_book(self) -> BookObservation:
        book = self.observation.book
        if book is None:
            raise ValueError("venue_archive_execution_book_missing")
        return book

    @model_validator(mode="after")
    def valid_observation(self) -> Self:
        sample = self.observation
        captured = sample.captured_at_ms
        book = self.execution_book()
        if (
            not 0 < book.event_time_ms <= captured <= 2**53 - 1
            or captured - book.event_time_ms > MAX_BOOK_AGE_MS
            or not _bounded_amount(book.best_bid)
            or not _bounded_amount(book.best_ask)
            or not 0 < book.best_bid < book.best_ask
            or not 1 <= len(book.bid_sizes) <= 20
            or not 1 <= len(book.ask_sizes) <= 20
            or any(not _bounded_amount(size) or size <= 0 for size in (*book.bid_sizes, *book.ask_sizes))
        ):
            raise ValueError("venue_archive_execution_book_invalid")

        ticker, reference = sample.ticker, sample.interest_reference
        if ticker is not None and not _tick_valid(ticker, captured):
            raise ValueError("venue_archive_ticker_invalid")
        if reference is not None and (
            ticker is None
            or not _tick_valid(reference, captured)
            or not 60_000 <= ticker.event_time_ms - reference.event_time_ms <= 65_000
        ):
            raise ValueError("venue_archive_interest_reference_invalid")
        liquidations = sample.liquidations
        if liquidations is not None and (
            self.coverage.liquidations not in {"ready", "quiet"}
            or not 0 <= liquidations.event_count <= 60
            or not _bounded_amount(liquidations.long_size, maximum=60_000_000_000)
            or not _bounded_amount(liquidations.short_size, maximum=60_000_000_000)
            or bool(liquidations.event_count) != bool(liquidations.long_size + liquidations.short_size)
        ):
            raise ValueError("venue_archive_liquidations_invalid")
        trades = sample.trades
        if trades is not None and (
            self.coverage.trades not in {"ready", "quiet"}
            or len(trades) > 60
            or any(
                not captured - 60_000 <= trade.event_time_ms <= captured
                or not _bounded_amount(trade.price)
                or not _bounded_amount(trade.size)
                or min(trade.price, trade.size) <= 0
                for trade in trades
            )
            or any(left.event_time_ms < right.event_time_ms for left, right in pairwise(trades))
        ):
            raise ValueError("venue_archive_trade_window_invalid")
        if self.inputs_sha256 != artifact_digest(asdict(sample)):
            raise ValueError("venue_archive_observation_digest_mismatch")
        return self


class VenueArchive(ArchiveModel):
    format_version: Literal[1] = 1
    dataset_version: OpaqueRef
    symbol: TestnetSymbol
    source: Literal["bybit_testnet_public", "offline_fixture"]
    observation_started_ms: Timestamp
    interval_ms: Interval
    capture_implementation_sha256: Digest
    samples: Annotated[tuple[VenueArchiveSample, ...], Field(min_length=MIN_OBSERVATIONS, max_length=MAX_OBSERVATIONS)]

    @model_validator(mode="after")
    def valid_window(self) -> Self:
        if any(
            sample.captured_at_ms < self.observation_started_ms
            or sample.execution_book().event_time_ms < self.observation_started_ms - MAX_BOOK_AGE_MS
            or (
                sample.captured_at_ms - self.observation_started_ms < 60_000
                and (sample.observation.liquidations is not None or sample.observation.trades is not None)
            )
            for sample in self.samples
        ):
            raise ValueError("venue_archive_observation_precedes_coverage")
        for first, second in pairwise(self.samples):
            gap = second.captured_at_ms - first.captured_at_ms
            if (
                not self.interval_ms // 2 <= gap <= 2 * self.interval_ms
                or first.execution_book().event_time_ms > second.execution_book().event_time_ms
            ):
                raise ValueError("venue_archive_capture_gap_or_order")
        if self.samples[-1].captured_at_ms > time_ns() // 1_000_000:
            raise ValueError("venue_archive_future_capture")
        return self

    def identity(self, digest: str) -> dict[str, object]:
        return {
            "dataset_version": self.dataset_version,
            "symbol": self.symbol,
            "source": self.source,
            "archive_sha256": digest,
            "interval_ms": self.interval_ms,
            "observation_started_ms": self.observation_started_ms,
            "first_capture_ms": self.samples[0].captured_at_ms,
            "last_capture_ms": self.samples[-1].captured_at_ms,
            "samples": len(self.samples),
            "capture_implementation_sha256": self.capture_implementation_sha256,
        }


def load_venue_archive(path: Path) -> tuple[VenueArchive, str]:
    raw = read_file(path, MAX_ARCHIVE_BYTES)
    archive = VenueArchive.model_validate_json(raw)
    if archive.model_dump_json().encode("utf-8") != raw:
        raise ValueError("venue_archive_encoding_invalid")
    return archive, sha256(raw).hexdigest()


def write_venue_archive(archive: VenueArchive, path: Path) -> str:
    raw = archive.model_dump_json().encode("utf-8")
    if len(raw) > MAX_ARCHIVE_BYTES:
        raise ValueError("venue_archive_size_invalid")
    publish_file_once(path, raw)
    return sha256(raw).hexdigest()
