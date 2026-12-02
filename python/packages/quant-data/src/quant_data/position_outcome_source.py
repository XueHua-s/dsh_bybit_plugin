"""Read signed cash windows and position samples from the reconciled Testnet ledger."""

import json
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from .cash_movements import CashMovement
from .equity_history import EquityCheckpoint, EquityFlow, EquitySample, equity_amount
from .models import AccountSession, ReconciliationSnapshot

MILLISECOND_NS = 1_000_000
# The venue log itself only rechecks adjacent windows within seven days.
_CONFIRMATION_HORIZON_MS = 7 * 86_400_000
MAX_POSITION_QUERY_MS = (2**63 - 1) // MILLISECOND_NS - _CONFIRMATION_HORIZON_MS
_SNAPSHOT_LIMIT = 40_000
_MOVEMENT_LIMIT = 10_000


@dataclass(frozen=True, slots=True)
class PositionMark:
    time_ms: int
    size: Decimal
    price: Decimal
    basis: Decimal


@dataclass(frozen=True, slots=True)
class PositionWindow:
    from_ms: int
    through_ms: int
    revision: int
    reverified_revision: int
    movements: tuple[CashMovement, ...]


@dataclass(frozen=True, slots=True)
class PositionEvidence:
    windows: tuple[PositionWindow, ...]
    marks: tuple[PositionMark, ...]
    read_limit_reached: bool


def read_position_evidence(
    session: Session, session_id: str, symbol: str, start_ms: int, end_ms: int
) -> PositionEvidence:
    account = session.get(AccountSession, session_id)
    if account is None or account.environment != "testnet":
        raise ValueError("testnet_position_scope_unavailable")
    snapshot = ReconciliationSnapshot
    query = (
        select(snapshot)
        .options(load_only(snapshot.revision, snapshot.observed_at_ns, snapshot.wallet_json, snapshot.positions_json))
        .where(
            snapshot.session_id == account.id,
            snapshot.complete == 1,
            snapshot.observed_at_ns > start_ms * MILLISECOND_NS,
            snapshot.observed_at_ns <= (end_ms + _CONFIRMATION_HORIZON_MS) * MILLISECOND_NS,
        )
        .order_by(snapshot.observed_at_ns, snapshot.revision)
        .limit(_SNAPSHOT_LIMIT + 1)
    )
    windows: list[PositionWindow] = []
    marks: list[PositionMark] = []
    previous: tuple[int, EquityFlow] | None = None
    movement_count = 0
    limit = False
    with closing(session.scalars(query.execution_options(yield_per=100))) as results:
        for i, row in enumerate(results):
            if i >= _SNAPSHOT_LIMIT:
                limit = True
                break
            mark = _position_mark(row, symbol)
            if mark is not None and start_ms < mark.time_ms <= end_ms:
                marks.append(mark)
            flow = _checkpoint_flow(row)
            if flow is None:
                continue
            if previous is not None:
                revision, prior = previous
                if (
                    prior.transactions is not None
                    and flow.transactions_reverified
                    and flow.reverified_digest == prior.digest
                    and flow.from_ms == prior.through_ms
                    and revision < row.revision
                ):
                    movements = tuple(
                        movement
                        for movement in prior.transactions
                        if movement.symbol == symbol and start_ms < movement.time_ms <= end_ms
                    )
                    movement_count += len(movements)
                    if movement_count > _MOVEMENT_LIMIT:
                        limit = True
                        break
                    start, end = max(start_ms, prior.from_ms), min(end_ms, prior.through_ms)
                    if start < end and (not windows or windows[-1].through_ms <= start):
                        windows.append(PositionWindow(start, end, revision, row.revision, movements))
                if prior.through_ms >= end_ms:
                    break
            previous = (row.revision, flow)
    return PositionEvidence(tuple(windows), tuple(sorted(marks, key=lambda sample: sample.time_ms)), limit)


def _checkpoint_flow(row: ReconciliationSnapshot) -> EquityFlow | None:
    try:
        wallet = json.loads(row.wallet_json)
        EquityCheckpoint.parse(wallet["performance_checkpoint"])
        sample = EquitySample.parse(wallet["performance_sample"])
        flow = EquityFlow.parse(wallet["performance_flow"])
        if flow.through_ms == sample.observed_at_ms and flow.through_ms * MILLISECOND_NS <= row.observed_at_ns:
            return flow
    except (ValueError, KeyError, TypeError):
        pass
    return None


def _position_mark(row: ReconciliationSnapshot, symbol: str) -> PositionMark | None:
    try:
        positions = json.loads(row.positions_json)
        matches = [position for position in positions if position.get("symbol") == symbol]
        if len(matches) != 1:
            return None
        (position,) = matches
        timestamp, updated = position.get("risk_observed_at_ns"), position.get("timestamp_ns")
        if (
            type(timestamp) is not int
            or type(updated) is not int
            or not 0 < updated <= timestamp <= row.observed_at_ns
            or position.get("position_observed_at_ns") != timestamp
            or position.get("position_index") != 0
            or position.get("side") not in ("BUY", "SELL")
        ):
            return None
        size = equity_amount(position.get("quantity"))
        mark = equity_amount(position.get("mark_price"))
        basis = equity_amount(position.get("average_entry_price"))
        if min(size, mark, basis) <= 0:
            return None
    except (ValueError, TypeError, AttributeError):
        return None
    signed_size = size if position["side"] == "BUY" else size.copy_negate()
    return PositionMark(timestamp // MILLISECOND_NS, signed_size, mark, basis)
