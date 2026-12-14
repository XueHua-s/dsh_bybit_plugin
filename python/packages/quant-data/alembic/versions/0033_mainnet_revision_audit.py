"""Record proposal intake and final dispatch reconciliation revisions."""

import sqlalchemy as sa

from alembic import op

revision = "0033_mainnet_revision_audit"
down_revision = "0032_mainnet_strategy_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("native_strategy_requests", sa.Column("proposal_revision", sa.Integer(), nullable=True))
    op.add_column("native_strategy_requests", sa.Column("dispatch_revision", sa.Integer(), nullable=True))


def downgrade() -> None:
    if (
        op.get_bind().scalar(
            sa.text(
                "SELECT 1 FROM native_strategy_requests "
                "WHERE proposal_revision IS NOT NULL OR dispatch_revision IS NOT NULL LIMIT 1"
            )
        )
        is not None
    ):
        raise RuntimeError("refusing downgrade: revision audit history contains user data; restore a verified backup")
    op.drop_column("native_strategy_requests", "dispatch_revision")
    op.drop_column("native_strategy_requests", "proposal_revision")
