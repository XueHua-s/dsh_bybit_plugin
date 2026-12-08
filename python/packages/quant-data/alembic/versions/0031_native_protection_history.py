"""Retain internal native protection observations separately from operator commands."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, reject_change, retain_rows

revision = "0031_native_protection_history"
down_revision = "0030_strategy_selection"
branch_labels = None
depends_on = None
_TABLE = "native_protection_events"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.String(128), sa.ForeignKey("account_sessions.id"), nullable=False),
        sa.Column("event_id", sa.String(128), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("reconciliation_revision", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(128), nullable=False),
        sa.Column("command_id", sa.String(36), sa.ForeignKey("execution_commands.id")),
        sa.Column("observed_at_ns", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at_ns", sa.BigInteger(), nullable=False),
        sa.Column("previous_generation", sa.Integer(), nullable=False),
        sa.Column("previous_revision", sa.Integer(), nullable=False),
        sa.Column("previous_state", sa.String(32), nullable=False),
        sa.Column("previous_protected", sa.Integer(), nullable=False),
        sa.Column("previous_reason", sa.String(128)),
        sa.Column("previous_emergency_state", sa.String(32)),
        sa.Column("previous_emergency_generation", sa.Integer()),
        sa.Column("previous_emergency_reason", sa.String(128)),
        sa.Column("previous_command_id", sa.String(36)),
        sa.Column("previous_updated_at_ns", sa.BigInteger()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("session_id", "event_id", name="uq_native_protection_event"),
        sa.CheckConstraint("source in ('runtime','reconciliation','generation')", name="ck_native_protection_source"),
        sa.CheckConstraint("generation >= 0 AND reconciliation_revision >= 0", name="ck_native_protection_context"),
        sa.CheckConstraint("observed_at_ns >= 0 AND occurred_at_ns > 0", name="ck_native_protection_time"),
        sa.CheckConstraint("previous_protected in (0,1)", name="ck_native_protection_previous"),
    )
    op.create_index("ix_native_protection_session", _TABLE, ["session_id", "id"])
    retain_rows(_TABLE, "native protection events are append-only")
    # SQLite REPLACE can otherwise delete a row without firing a DELETE trigger.
    reject_change(
        "native_protection_no_replace",
        _TABLE,
        "INSERT",
        "native protection events are append-only",
        when="EXISTS (SELECT 1 FROM native_protection_events WHERE id=NEW.id "
        "OR (session_id=NEW.session_id AND event_id=NEW.event_id))",
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM native_protection_events")):
        raise RuntimeError(
            "refusing downgrade: native protection history contains user data; history must be preserved; restore a verified backup"
        )
    drop_retention(_TABLE)
    from quant_data.migration_triggers import drop_trigger

    drop_trigger("native_protection_no_replace", _TABLE)
    op.drop_index("ix_native_protection_session", table_name=_TABLE)
    op.drop_table(_TABLE)
