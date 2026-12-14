"""Bind one durable Demo session to each authenticated Bybit Demo UID."""

import sqlalchemy as sa

from alembic import op

revision = "0023_demo_account_scope"
down_revision = "0022_runtime_order_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    demo = sa.text("environment = 'demo'")
    op.create_index(
        "uq_demo_account_uid",
        "account_sessions",
        ["expected_uid"],
        unique=True,
        sqlite_where=demo,
        postgresql_where=demo,
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM account_sessions WHERE environment = 'demo' LIMIT 1")) is not None:
        raise RuntimeError("refusing downgrade: restore a verified copy made before Demo onboarding")
    op.drop_index("uq_demo_account_uid", table_name="account_sessions")
