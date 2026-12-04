"""Retain prospective paper-trial observations and evidence links."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, retain_rows

revision = "0011_paper_trial_evidence"
down_revision = "0010_strategy_approvals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_paper_events",
        sa.Column("session_id", sa.String(128), primary_key=True),
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("event", sa.String(16), nullable=False),
        sa.Column("occurred_at_ns", sa.BigInteger(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
    )
    retain_rows("research_paper_events", "research paper evidence is retained")


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM research_paper_events LIMIT 1")) is not None:
        raise RuntimeError("refusing downgrade: paper trial contains user data")
    drop_retention("research_paper_events")
    op.drop_table("research_paper_events")
