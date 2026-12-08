"""Create session-scoped paper equity references without backfilling legacy history."""

import sqlalchemy as sa

from alembic import op

revision = "0021_paper_equity"
down_revision = "0020_mainnet_position_exit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paper_equity",
        sa.Column("session_id", sa.String(128), sa.ForeignKey("paper_sessions.id"), primary_key=True),
        sa.Column("observed_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("daily_reference", sa.String(128), nullable=False),
        sa.Column("peak_equity", sa.String(128), nullable=False),
        sa.Column("last_equity", sa.String(128), nullable=False),
    )
    op.create_index(
        "ix_paper_rejection_history", "admission_decisions", ["session_id", "allowed", "context_generation"]
    )


def downgrade() -> None:
    op.drop_index("ix_paper_rejection_history", table_name="admission_decisions")
    op.drop_table("paper_equity")
