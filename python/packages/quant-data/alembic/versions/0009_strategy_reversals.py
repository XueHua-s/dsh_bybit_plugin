"""Retain the distinct native entry identity for a two-leg strategy reversal."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_deletion_guards, drop_trigger, reject_change, retain_deletions

revision = "0009_strategy_reversals"
down_revision = "0008_native_strategy_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "native_strategy_reversals",
        sa.Column("session_id", sa.String(128), primary_key=True),
        sa.Column("request_id", sa.String(128), primary_key=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("target_exposure", sa.String(64), nullable=False),
        sa.Column("entry_request_id", sa.String(128), nullable=False, unique=True),
        sa.Column("entry_plan_json", sa.Text()),
        sa.ForeignKeyConstraint(
            ["session_id", "request_id"], ["native_strategy_requests.session_id", "native_strategy_requests.request_id"]
        ),
    )
    reject_change(
        "native_strategy_reversal_immutable",
        "native_strategy_reversals",
        "UPDATE OF session_id, request_id, symbol, target_exposure, entry_request_id",
        "strategy reversal identity is immutable",
    )
    reject_change(
        "native_strategy_reversal_plan_immutable",
        "native_strategy_reversals",
        "UPDATE OF entry_plan_json",
        "strategy reversal plan is immutable",
        when="OLD.entry_plan_json IS NOT NULL",
    )
    retain_deletions("native_strategy_reversals", "strategy reversal history is retained")


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT 1 FROM native_strategy_reversals LIMIT 1")) is not None:
        raise RuntimeError("refusing downgrade: native_strategy_reversals contains user data")
    drop_trigger("native_strategy_reversal_plan_immutable", "native_strategy_reversals")
    drop_trigger("native_strategy_reversal_immutable", "native_strategy_reversals")
    drop_deletion_guards("native_strategy_reversals")
    op.drop_table("native_strategy_reversals")
