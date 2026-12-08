"""Read bounded fills from complete, immutable signed account snapshots."""

import json

from sqlalchemy import BigInteger, Text, cast, column, func, select, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from .models import ReconciliationSnapshot
from .reconciliation_contracts import ReconciliationRecord

FILL_HISTORY_LIMIT = 25
FILL_HISTORY_WINDOW_NS = 86_400_000_000_000
_REPORT_LIMIT = 512


def reconciled_fills(session: Session, snapshot: ReconciliationRecord) -> tuple[object, ...]:
    """Return the latest observation of each distinct fill in the captured account window."""
    cutoff = max(0, snapshot.observed_at_ns - FILL_HISTORY_WINDOW_NS)
    reports = (
        select(ReconciliationSnapshot.revision, ReconciliationSnapshot.executions_json)
        .where(
            ReconciliationSnapshot.session_id == snapshot.session_id,
            ReconciliationSnapshot.complete == 1,
            ReconciliationSnapshot.revision <= snapshot.revision,
            ReconciliationSnapshot.observed_at_ns >= cutoff,
            ReconciliationSnapshot.executions_json != "[]",
        )
        .order_by(ReconciliationSnapshot.revision.desc())
        .limit(_REPORT_LIMIT)
        .subquery()
    )
    if session.get_bind().dialect.name == "postgresql":
        fill = (
            func.jsonb_array_elements(cast(reports.c.executions_json, JSONB))
            .table_valued(column("value", JSONB))
            .alias()
        )
        occurred = cast(fill.c.value["timestamp_ns"].astext, BigInteger)
        venue = fill.c.value["venue_order_id"].astext
        trade = fill.c.value["trade_id"].astext
    else:
        fill = func.json_each(reports.c.executions_json).table_valued("value").alias()
        occurred = cast(func.json_extract(fill.c.value, "$.timestamp_ns"), BigInteger)
        venue = func.json_extract(fill.c.value, "$.venue_order_id")
        trade = func.json_extract(fill.c.value, "$.trade_id")
    candidates = (
        select(
            cast(fill.c.value, Text).label("payload"),
            occurred.label("occurred"),
            venue.label("venue"),
            trade.label("trade"),
            func.row_number().over(partition_by=(venue, trade), order_by=reports.c.revision.desc()).label("recency"),
        )
        .select_from(reports.join(fill, true()))
        .where(occurred.between(cutoff, snapshot.observed_at_ns), venue.is_not(None), trade.is_not(None))
        .subquery()
    )
    rows = session.scalars(
        select(candidates.c.payload)
        .where(candidates.c.recency == 1)
        .order_by(candidates.c.occurred.desc(), candidates.c.venue, candidates.c.trade)
        .limit(FILL_HISTORY_LIMIT)
    )
    return tuple(json.loads(raw) for raw in rows)
