"""Record unused Mainnet proposal IDs closed during Host recovery."""

import sqlalchemy as sa

from alembic import op

revision = "0034_mainnet_proposal_abandoned"
down_revision = "0033_mainnet_revision_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mainnet_strategy_abandonments",
        sa.Column("session_id", sa.String(128), sa.ForeignKey("account_sessions.id"), primary_key=True),
        sa.Column("request_id", sa.String(128), primary_key=True),
        sa.Column("abandoned_at_ns", sa.BigInteger(), nullable=False),
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM mainnet_strategy_abandonments LIMIT 1")) is not None:
        raise RuntimeError("refusing downgrade: Mainnet proposal abandonment records exist; restore a verified backup")
    op.drop_table("mainnet_strategy_abandonments")
