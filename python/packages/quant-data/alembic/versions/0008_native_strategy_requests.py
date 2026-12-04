"""Persist bounded Testnet strategy requests and their original native identities."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_deletion_guards, drop_trigger, reject_change, retain_deletions

revision = "0008_native_strategy_requests"
down_revision = "0007_native_execution_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "native_strategy_requests",
        sa.Column("session_id", sa.String(128), sa.ForeignKey("account_sessions.id"), primary_key=True),
        sa.Column("request_id", sa.String(128), primary_key=True),
        sa.Column("native_request_id", sa.String(128), nullable=False, unique=True),
        sa.Column("grant_id", sa.String(128), nullable=False),
        sa.Column("grant_digest", sa.String(64), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("entry_revision", sa.Integer(), nullable=False),
        sa.Column("expires_at_ns", sa.BigInteger(), nullable=False),
        sa.Column("symbols_json", sa.Text(), nullable=False),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(128)),
        sa.Column("plan_json", sa.Text()),
    )
    op.create_index("ix_strategy_requests_grant", "native_strategy_requests", ["session_id", "grant_id"])
    op.create_index("ix_strategy_requests_queue", "native_strategy_requests", ["session_id", "generation", "outcome"])
    reject_change(
        "native_strategy_request_immutable",
        "native_strategy_requests",
        "UPDATE OF session_id, request_id, native_request_id, grant_id, grant_digest, "
        "generation, entry_revision, expires_at_ns, symbols_json",
        "strategy request identity is immutable",
    )
    retain_deletions("native_strategy_requests", "strategy request history is retained")
    reject_change(
        "native_strategy_plan_immutable",
        "native_strategy_requests",
        "UPDATE OF plan_json",
        "strategy plan is immutable",
        when="OLD.plan_json IS NOT NULL",
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM native_strategy_requests LIMIT 1")) is not None:
        raise RuntimeError(
            "refusing downgrade: native_strategy_requests contains user data; restore an older verified copy"
        )
    drop_trigger("native_strategy_plan_immutable", "native_strategy_requests")
    drop_trigger("native_strategy_request_immutable", "native_strategy_requests")
    drop_deletion_guards("native_strategy_requests")
    op.drop_table("native_strategy_requests")
