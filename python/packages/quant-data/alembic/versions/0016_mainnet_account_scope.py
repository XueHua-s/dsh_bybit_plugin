"""Fence Mainnet account identity across session aliases."""

from sqlalchemy import text

from alembic import op

revision = "0016_mainnet_account_scope"
down_revision = "0015_research_artifacts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_mainnet_account_uid",
        "account_sessions",
        ["expected_uid"],
        unique=True,
        sqlite_where=text("environment = 'mainnet'"),
        postgresql_where=text("environment = 'mainnet'"),
    )


def downgrade() -> None:
    op.drop_index("uq_mainnet_account_uid", table_name="account_sessions")
