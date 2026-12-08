"""Rebuild the current per-symbol selection from retained native Testnet plans."""

import json
from itertools import groupby
from typing import cast

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op
from quant_data.migration_triggers import postgres
from quant_data.native_strategy_selection import StoredStrategySelection, from_retained_plan

revision = "0030_strategy_selection"
down_revision = "0029_strategy_activation"
branch_labels = None
depends_on = None

_TABLE = "native_strategy_selections"


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("strategy selection migration requires retained online plan data")
    table = op.create_table(
        _TABLE,
        sa.Column("session_id", sa.String(128), sa.ForeignKey("account_sessions.id"), primary_key=True),
        sa.Column("symbol", sa.String(32), primary_key=True),
        sa.Column("strategy_id", sa.String(64), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("selected_at_ms", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("selected_at_ms > 0", name="ck_native_strategy_selection_time"),
    )
    _backfill(table)


def _backfill(table: sa.Table) -> None:
    request = sa.table(
        "native_strategy_requests",
        sa.column("session_id"),
        sa.column("request_id"),
        sa.column("generation"),
        sa.column("symbols_json"),
        sa.column("plan_json"),
    )
    reversal = sa.table(
        "native_strategy_reversals",
        sa.column("session_id"),
        sa.column("request_id"),
        sa.column("symbol"),
        sa.column("entry_plan_json"),
    )
    documents = sa.union_all(
        sa.select(
            request.c.session_id,
            request.c.generation,
            request.c.request_id,
            sa.literal(0).label("leg"),
            request.c.symbols_json,
            sa.null().label("symbol"),
            request.c.plan_json,
        ).where(request.c.plan_json.is_not(None)),
        sa.select(
            request.c.session_id,
            request.c.generation,
            request.c.request_id,
            sa.literal(1),
            request.c.symbols_json,
            reversal.c.symbol,
            reversal.c.entry_plan_json,
        )
        .join(
            reversal,
            (reversal.c.session_id == request.c.session_id) & (reversal.c.request_id == request.c.request_id),
        )
        .where(reversal.c.entry_plan_json.is_not(None)),
    ).subquery()
    if postgres():
        timestamp = sa.cast(sa.cast(documents.c.plan_json, JSONB)["as_of_ms"].astext, sa.BigInteger)
    else:
        timestamp = sa.cast(sa.func.json_extract(documents.c.plan_json, "$.as_of_ms"), sa.BigInteger)
    ordered = sa.select(documents).order_by(
        documents.c.session_id, documents.c.generation, timestamp, documents.c.request_id, documents.c.leg
    )
    db = op.get_bind()
    with db.execute(ordered.execution_options(yield_per=128)) as result:
        for session_id, rows in groupby(result, key=lambda row: cast(str, row.session_id)):
            selections: dict[str, StoredStrategySelection] = {}
            for row in rows:
                symbols = (
                    tuple(cast(list[str], json.loads(cast(str, row.symbols_json))))
                    if row.symbol is None
                    else (cast(str, row.symbol),)
                )
                for symbol, choice in from_retained_plan(
                    cast(str, row.plan_json), session_id, cast(int, row.generation), symbols
                ).items():
                    previous = selections.get(symbol)
                    if previous is None or (previous.strategy_id, previous.version) != (
                        choice.strategy_id,
                        choice.version,
                    ):
                        selections[symbol] = choice
            if selections:
                db.execute(
                    table.insert(),
                    [
                        {
                            "session_id": session_id,
                            "symbol": symbol,
                            "strategy_id": choice.strategy_id,
                            "version": choice.version,
                            "selected_at_ms": choice.selected_at_ms,
                        }
                        for symbol, choice in selections.items()
                    ],
                )


def downgrade() -> None:
    # Every projection row can be reconstructed from the retained native plans.
    op.drop_table(_TABLE)
