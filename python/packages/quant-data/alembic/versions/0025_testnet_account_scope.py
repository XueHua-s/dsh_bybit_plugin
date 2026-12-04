"""Keep each PostgreSQL Testnet UID in its original reconciliation ledger."""

import sqlalchemy as sa

from alembic import op

revision = "0025_testnet_account_scope"
down_revision = "0024_demo_order_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        op.create_index(
            "uq_postgres_testnet_account_uid",
            "account_sessions",
            ["expected_uid"],
            unique=True,
            postgresql_where=sa.text("environment = 'testnet'"),
        )


def downgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        op.drop_index("uq_postgres_testnet_account_uid", table_name="account_sessions")
