"""Project the latest continuous selection from the original native plan records."""

import json
from dataclasses import dataclass
from typing import cast

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .commands import identifier
from .models import Base

STRATEGY_SELECTION_REVISION = "0030_strategy_selection"
_MAX_TIME_MS = 2**53 - 1


@dataclass(frozen=True, slots=True)
class StoredStrategySelection:
    strategy_id: str
    version: str
    selected_at_ms: int


class NativeStrategySelection(Base):
    __tablename__ = "native_strategy_selections"
    __table_args__ = (CheckConstraint("selected_at_ms > 0", name="ck_native_strategy_selection_time"),)

    session_id: Mapped[str] = mapped_column(String(128), ForeignKey("account_sessions.id"), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    selected_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)


def from_retained_plan(
    raw: str, session_id: str, generation: int, symbols: tuple[str, ...]
) -> dict[str, StoredStrategySelection]:
    """Read only the stable fields recorded by each native owner in its immutable plan."""
    value: object = json.loads(raw)
    if not isinstance(value, dict) or value.get("session_id") != session_id:
        raise ValueError("strategy_selection_plan_scope")
    document = cast(dict[str, object], value)
    timestamp, choices = document.get("as_of_ms"), document.get("choices")
    if (
        document.get("environment") != "testnet"
        or document.get("generation") != generation
        or not isinstance(timestamp, int)
        or isinstance(timestamp, bool)
        or not 0 < timestamp <= _MAX_TIME_MS
        or not isinstance(choices, list)
        or len(choices) != len(symbols)
    ):
        raise ValueError("strategy_selection_plan_scope")
    seen: set[str] = set()
    result: dict[str, StoredStrategySelection] = {}
    for item in cast(list[object], choices):
        if not isinstance(item, dict) or item.get("symbol") not in symbols:
            raise ValueError("strategy_selection_symbol_scope")
        choice = cast(dict[str, object], item)
        symbol = choice.get("symbol")
        if not isinstance(symbol, str) or symbol in seen:
            raise ValueError("strategy_selection_symbol_scope")
        seen.add(symbol)
        strategy_id, version = choice.get("strategy_id"), choice.get("strategy_version")
        if strategy_id is None and version is None:
            continue
        if not isinstance(strategy_id, str) or not isinstance(version, str) or max(len(strategy_id), len(version)) > 64:
            raise ValueError("strategy_selection_identity_invalid")
        result[symbol] = StoredStrategySelection(
            identifier(strategy_id, "strategy_id"), identifier(version, "strategy_version"), timestamp
        )
    return result


def read_selections(db: Session, session_id: str, symbols: tuple[str, ...]) -> dict[str, StoredStrategySelection]:
    entries = db.scalars(
        select(NativeStrategySelection).where(
            NativeStrategySelection.session_id == session_id, NativeStrategySelection.symbol.in_(symbols)
        )
    )
    return {row.symbol: StoredStrategySelection(row.strategy_id, row.version, row.selected_at_ms) for row in entries}


def write_selections(db: Session, session_id: str, selected: dict[str, StoredStrategySelection]) -> None:
    previous = read_selections(db, session_id, tuple(selected))
    for symbol, selection in selected.items():
        current = previous.get(symbol)
        if current is not None:
            if (current.strategy_id, current.version) == (selection.strategy_id, selection.version):
                continue
            if selection.selected_at_ms < current.selected_at_ms:
                raise ValueError("strategy_selection_clock_reversed")
        db.merge(
            NativeStrategySelection(
                session_id=session_id,
                symbol=symbol,
                strategy_id=selection.strategy_id,
                version=selection.version,
                selected_at_ms=selection.selected_at_ms,
            )
        )
