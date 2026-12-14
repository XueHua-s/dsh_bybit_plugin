"""Bind separately approved Mainnet cancellation to the durable entry revocation."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, postgres, reject_change, retain_rows
from quant_data.postgres_approval_fence import (
    claim_revocation_approval,
    create_approval_fence,
    drop_approval_fence,
    drop_revocation_claim,
)

revision = "0019_mainnet_emergency"
down_revision = "0018_mainnet_dispatch"
branch_labels = None
depends_on = None

_TABLE = "mainnet_emergency_approvals"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column(
            "revocation_sequence",
            sa.Integer(),
            sa.ForeignKey("mainnet_authorization_events.sequence"),
            primary_key=True,
        ),
        sa.Column("approval_digest", sa.String(64), unique=True, nullable=False),
        sa.Column("expires_at_ns", sa.BigInteger(), nullable=False),
    )
    retain_rows(_TABLE, "Mainnet emergency approval is retained")
    reject_change(
        f"{_TABLE}_guard",
        f"{_TABLE}",
        "INSERT",
        "Mainnet emergency approval is outside scope or already retained",
        when=f"""EXISTS (
            SELECT 1 FROM {_TABLE} WHERE revocation_sequence=NEW.revocation_sequence
                OR approval_digest=NEW.approval_digest
        ) OR EXISTS (
            SELECT 1 FROM mainnet_authorization_events WHERE approval_digest=NEW.approval_digest
        ) OR NOT EXISTS (
            SELECT 1 FROM mainnet_authorization_events AS revocation
            JOIN account_sessions AS account ON account.id=revocation.session_id
            WHERE revocation.sequence=NEW.revocation_sequence AND revocation.kind='revoke'
              AND account.environment='mainnet' AND account.generation=revocation.generation
              AND revocation.occurred_at_ns<=NEW.expires_at_ns
        )
        """,
    )
    if postgres():
        create_approval_fence()
        claim_revocation_approval(_TABLE)
    else:
        reject_change(
            "mainnet_grant_approval_not_reused",
            "mainnet_authorization_events",
            "INSERT",
            "Mainnet operator approval is already retained",
            when=f"NEW.kind='grant' AND EXISTS (SELECT 1 FROM {_TABLE} WHERE approval_digest=NEW.approval_digest)",
        )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {_TABLE} LIMIT 1")) is not None:
        raise RuntimeError("Mainnet emergency approvals must be preserved")
    if postgres():
        drop_revocation_claim(_TABLE)
        drop_approval_fence()
    else:
        drop_trigger("mainnet_grant_approval_not_reused", "mainnet_authorization_events")
    drop_trigger(f"{_TABLE}_guard", _TABLE)
    drop_retention(_TABLE)
    op.drop_table(_TABLE)
