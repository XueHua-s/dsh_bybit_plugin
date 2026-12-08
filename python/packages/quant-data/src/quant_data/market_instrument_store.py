"""Preserve ordered public Testnet instrument revisions and validated reads."""

import re
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .commands import fingerprint
from .models import MarketInstrumentVersion
from .write_transaction import serialized_write

INSTRUMENT_METADATA_REVISION = "0028_market_instrument_metadata"
_MAX_TIMESTAMP = 32_503_680_000_000


@dataclass(frozen=True, slots=True)
class InstrumentObservation:
    first_observed_ms: int
    observed_at_ms: int
    metadata_sha256: str
    document_json: str


def _digest(category: str, symbol: str, document: str) -> str:
    if category not in {"spot", "linear"} or re.fullmatch(r"[A-Z0-9]{2,32}", symbol) is None:
        raise ValueError("instrument_metadata_scope_invalid")
    if not document.isascii() or not 1 <= len(document) <= 4096:
        raise ValueError("instrument_metadata_document_invalid")
    return fingerprint(f"testnet:{category}:{symbol}:{document}")


def _verified(row: MarketInstrumentVersion) -> InstrumentObservation:
    if not 0 < row.first_observed_ms <= row.observed_at_ms <= _MAX_TIMESTAMP or row.metadata_sha256 != _digest(
        row.category, row.symbol, row.document_json
    ):
        raise ValueError("instrument_metadata_integrity_invalid")
    return InstrumentObservation(row.first_observed_ms, row.observed_at_ms, row.metadata_sha256, row.document_json)


def _head(session: Session, category: str, symbol: str) -> MarketInstrumentVersion | None:
    return session.scalar(
        select(MarketInstrumentVersion)
        .where(MarketInstrumentVersion.category == category, MarketInstrumentVersion.symbol == symbol)
        .order_by(MarketInstrumentVersion.first_observed_ms.desc())
        .limit(1)
    )


class MarketInstrumentStore:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def latest(self, category: str, symbol: str) -> InstrumentObservation | None:
        try:
            with self._sessions.begin() as session:
                if session.get_bind().dialect.name == "postgresql":
                    session.execute(text("SET LOCAL statement_timeout = '3s'"))
                row = _head(session, category, symbol)
                return None if row is None else _verified(row)
        except SQLAlchemyError:
            raise RuntimeError("instrument_metadata_database_unavailable") from None

    def observe(self, category: str, symbol: str, observed_at_ms: int, document: str) -> InstrumentObservation:
        if type(observed_at_ms) is not int or not 0 < observed_at_ms <= _MAX_TIMESTAMP:
            raise ValueError("instrument_metadata_timestamp_invalid")
        digest = _digest(category, symbol, document)
        try:
            with serialized_write(self._sessions) as session:
                row = _head(session, category, symbol)
                if row is not None:
                    current = _verified(row)
                    if observed_at_ms < current.observed_at_ms:
                        return current
                    if document == current.document_json:
                        row.observed_at_ms = observed_at_ms
                        return _verified(row)
                    if observed_at_ms == current.observed_at_ms:
                        raise ValueError("instrument_metadata_observation_conflict")
                session.add(
                    MarketInstrumentVersion(
                        category=category,
                        symbol=symbol,
                        first_observed_ms=observed_at_ms,
                        observed_at_ms=observed_at_ms,
                        metadata_sha256=digest,
                        document_json=document,
                    )
                )
                return InstrumentObservation(observed_at_ms, observed_at_ms, digest, document)
        except SQLAlchemyError:
            raise RuntimeError("instrument_metadata_database_unavailable") from None
