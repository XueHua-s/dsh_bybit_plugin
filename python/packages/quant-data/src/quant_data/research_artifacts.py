"""Durable research evidence with compare-and-retain semantics."""

import json
from dataclasses import dataclass
from pathlib import Path
from secrets import randbits
from time import time_ns
from typing import Literal

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import URL, Connection, Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .admission_contracts import digest
from .commands import fingerprint
from .migrations import revision_is_at_least
from .models import ResearchArtifact
from .postgres_runtime import postgres_service_engine
from .strategy_backtest_store import STRATEGY_BACKTEST_REVISION, StrategyBacktestStore
from .write_transaction import serialized_write

RESEARCH_ARTIFACT_REVISION = "0015_research_artifacts"
CANDIDATE_VALIDATION_REVISION = "0026_candidate_validation"
type ArtifactKind = Literal["factor", "strategy_candidate", "strategy_candidate_validation", "model_evaluation"]
_LIMIT = 4_194_304
_RECENT_COUNT = 12


@dataclass(frozen=True, slots=True)
class ArtifactRecord:
    digest: str
    kind: str
    created_at_ms: int
    document_json: str


def _verified(row: ResearchArtifact, kind: ArtifactKind) -> ArtifactRecord:
    if row.kind != kind or len(row.document_json) > _LIMIT or fingerprint(kind + ":" + row.document_json) != row.digest:
        raise ValueError("research_artifact_scope_or_digest_invalid")
    return ArtifactRecord(row.digest, row.kind, row.created_at_ms, row.document_json)


def read_research_artifact(session: Session, kind: ArtifactKind, key: str) -> ArtifactRecord | None:
    digest(key)
    row = session.get(ResearchArtifact, key)
    return None if row is None or row.kind != kind else _verified(row, kind)


class ResearchArtifactStore:
    """Own one explicit existing research database, independent of account stores."""

    def __init__(self, target: Path | str, *, separate_from: tuple[Path | str, ...] = ()) -> None:
        self._engine = (
            _artifact_file_engine(target, separate_from)
            if isinstance(target, Path)
            else postgres_service_engine(target)
        )
        try:
            with self._engine.begin() as connection:
                if not revision_is_at_least(connection, RESEARCH_ARTIFACT_REVISION):
                    raise ValueError("research_artifact_database_requires_migration")
                self.candidate_validation_enabled = revision_is_at_least(connection, CANDIDATE_VALIDATION_REVISION)
                backtests_enabled = revision_is_at_least(connection, STRATEGY_BACKTEST_REVISION)
                if isinstance(target, str):
                    _require_separate_postgres(connection, separate_from)
        except SQLAlchemyError:
            self._engine.dispose()
            raise RuntimeError("research_artifact_database_unavailable") from None
        except BaseException:
            self._engine.dispose()
            raise
        self._sessions = sessionmaker(self._engine)
        self.backtests = StrategyBacktestStore(self._sessions) if backtests_enabled else None

    def close(self) -> None:
        self._engine.dispose()

    def retain(self, kind: ArtifactKind, document: dict[str, object]) -> ArtifactRecord:
        if kind == "strategy_candidate_validation" and not self.candidate_validation_enabled:
            raise ValueError("research_candidate_validation_requires_migration")
        text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        if len(text) > _LIMIT:
            raise ValueError("research_artifact_size")
        key = fingerprint(kind + ":" + text)
        with serialized_write(self._sessions) as session:
            existing = session.get(ResearchArtifact, key)
            if existing is not None:
                record = _verified(existing, kind)
                if record.document_json != text:
                    raise ValueError("research_artifact_collision")
                return record
            created = time_ns() // 1_000_000
            session.add(ResearchArtifact(digest=key, kind=kind, document_json=text, created_at_ms=created))
            return ArtifactRecord(key, kind, created, text)

    def get(self, kind: ArtifactKind, key: str) -> ArtifactRecord | None:
        with self._sessions() as session:
            return read_research_artifact(session, kind, key)

    def recent(self, kind: ArtifactKind) -> tuple[ArtifactRecord, ...]:
        with self._sessions() as session:
            rows = session.scalars(
                select(ResearchArtifact)
                .where(ResearchArtifact.kind == kind)
                .order_by(ResearchArtifact.created_at_ms.desc(), ResearchArtifact.digest)
                .limit(_RECENT_COUNT)
            )
            return tuple(_verified(row, kind) for row in rows)


def _artifact_file_engine(target: Path, sources: tuple[Path | str, ...]) -> Engine:
    path = target.expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError("research_artifact_database_invalid")
    if any(path.samefile(source.expanduser()) for source in sources if isinstance(source, Path)):
        raise ValueError("research artifact database must be a separate database")
    return create_engine(URL.create("sqlite", database=str(path)))


def _require_separate_postgres(destination: Connection, sources: tuple[Path | str, ...]) -> None:
    if destination.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "on":
        raise ValueError("research_artifact_database_read_only")
    services = {source for source in sources if isinstance(source, str)}
    if not services:
        return
    # Database-local locks distinguish actual targets even when names, port numbers or aliases match.
    key = {"key": randbits(63)}
    destination.execute(text("SELECT pg_catalog.pg_advisory_xact_lock(:key)"), key)
    for service in services:
        engine = postgres_service_engine(service)
        try:
            with engine.connect() as source:
                if not source.scalar(text("SELECT pg_catalog.pg_is_in_recovery()")) and not source.scalar(
                    text("SELECT pg_catalog.pg_try_advisory_xact_lock(:key)"), key
                ):
                    raise ValueError("research artifact database must be a separate database")
        finally:
            engine.dispose()
