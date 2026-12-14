"""Append evaluated strategies and owner-scoped Testnet approval history."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, retain_rows

revision = "0010_strategy_approvals"
down_revision = "0009_strategy_reversals"
branch_labels = None
depends_on = None

_TABLES = ("strategy_evaluations", "testnet_strategy_approvals")


def upgrade() -> None:
    op.create_table(
        "strategy_evaluations",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("report_json", sa.Text(), nullable=False),
        sa.Column("recorded_at_ms", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "testnet_strategy_approvals",
        sa.Column("scope_digest", sa.String(64), primary_key=True),
        sa.Column("symbol", sa.String(32), primary_key=True),
        sa.Column("strategy_id", sa.String(64), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("evaluation_digest", sa.String(64), sa.ForeignKey("strategy_evaluations.digest"), nullable=False),
        sa.Column("review_ref", sa.String(96), nullable=False),
        sa.Column("decided_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("restored_revision", sa.Integer()),
    )
    for table in _TABLES:
        retain_rows(table, "strategy research history is retained")


def downgrade() -> None:
    connection = op.get_bind()
    if any(connection.scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")) is not None for table in _TABLES):
        raise RuntimeError("refusing downgrade: strategy research contains user data")
    for table in reversed(_TABLES):
        drop_retention(table)
        op.drop_table(table)
