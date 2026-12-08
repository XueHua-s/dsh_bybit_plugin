"""Retain the first admission time of a Mainnet strategy proposal."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_trigger, reject_change

revision = "0035_mainnet_proposal_timing"
down_revision = "0034_mainnet_proposal_abandoned"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("native_strategy_requests", sa.Column("received_at_ns", sa.BigInteger(), nullable=True))
    reject_change(
        "mainnet_strategy_request_received_immutable",
        "native_strategy_requests",
        "UPDATE OF received_at_ns",
        "Mainnet proposal admission time is immutable",
    )
    received = sa.text("received_at_ns IS NOT NULL")
    op.create_index(
        "ix_strategy_requests_mainnet_received",
        "native_strategy_requests",
        ["session_id", "received_at_ns", "request_id"],
        sqlite_where=received,
        postgresql_where=received,
    )


def downgrade() -> None:
    if (
        op.get_bind().scalar(sa.text("SELECT 1 FROM native_strategy_requests WHERE received_at_ns IS NOT NULL LIMIT 1"))
        is not None
    ):
        raise RuntimeError("refusing downgrade: Mainnet proposal timestamps exist; restore a verified backup")
    drop_trigger("mainnet_strategy_request_received_immutable", "native_strategy_requests")
    op.drop_index("ix_strategy_requests_mainnet_received", table_name="native_strategy_requests")
    op.drop_column("native_strategy_requests", "received_at_ns")
