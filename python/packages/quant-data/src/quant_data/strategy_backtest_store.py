"""Retain complete strategy results with atomic comparison semantics."""

from collections.abc import Mapping
from time import time_ns

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .admission_contracts import digest
from .commands import fingerprint
from .models import StrategyBacktestResult
from .write_transaction import serialized_write

STRATEGY_BACKTEST_REVISION = "0027_strategy_backtest_results"
_MAX_COMPARISON = 4
_MAX_RESULT_BYTES = 4_194_304


def _result_digest(identity: str, document: str) -> str:
    digest(identity)
    if not document.isascii() or not 1 <= len(document) <= _MAX_RESULT_BYTES:
        raise ValueError("strategy_backtest_result_size_or_encoding")
    return fingerprint(identity + ":" + document)


def _verified(row: StrategyBacktestResult) -> str:
    if row.result_sha256 != _result_digest(row.identity_sha256, row.document_json) or row.created_at_ms <= 0:
        raise ValueError("strategy_backtest_result_invalid")
    return row.document_json


class StrategyBacktestStore:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def find(self, keys: tuple[str, ...]) -> dict[str, str]:
        if not 1 <= len(keys) <= _MAX_COMPARISON or len(set(keys)) != len(keys):
            raise ValueError("strategy_backtest_lookup_invalid")
        for key in keys:
            digest(key)
        try:
            with self._sessions() as session:
                rows = session.scalars(
                    select(StrategyBacktestResult).where(StrategyBacktestResult.identity_sha256.in_(keys))
                )
                return {row.identity_sha256: _verified(row) for row in rows}
        except SQLAlchemyError:
            raise RuntimeError("strategy_backtest_database_unavailable") from None

    def retain(self, documents: Mapping[str, str]) -> None:
        if not 1 <= len(documents) <= _MAX_COMPARISON:
            raise ValueError("strategy_backtest_comparison_invalid")
        digests = {key: _result_digest(key, document) for key, document in documents.items()}
        created = time_ns() // 1_000_000
        try:
            with serialized_write(self._sessions) as session:
                for key, document in documents.items():
                    row = session.get(StrategyBacktestResult, key)
                    if row is None:
                        session.add(
                            StrategyBacktestResult(
                                identity_sha256=key,
                                result_sha256=digests[key],
                                document_json=document,
                                created_at_ms=created,
                            )
                        )
                    elif _verified(row) != document:
                        raise ValueError("strategy_backtest_result_conflict")
        except SQLAlchemyError:
            raise RuntimeError("strategy_backtest_database_unavailable") from None
