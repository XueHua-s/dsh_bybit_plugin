"""Join Mainnet native commands to the specific consumed operator grant."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, reject_change, retain_rows

revision = "0018_mainnet_dispatch"
down_revision = "0017_mainnet_authority"
branch_labels = None
depends_on = None

_TABLE = "mainnet_dispatch_bindings"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("command_id", sa.String(36), sa.ForeignKey("execution_commands.id"), primary_key=True),
        sa.Column(
            "grant_sequence", sa.Integer(), sa.ForeignKey("mainnet_authorization_events.sequence"), nullable=False
        ),
    )
    retain_rows(_TABLE, "Mainnet dispatch binding is retained")
    reject_change(
        f"{_TABLE}_guard",
        f"{_TABLE}",
        "INSERT",
        "Mainnet dispatch binding is outside scope or already retained",
        when=f"""EXISTS (SELECT 1 FROM {_TABLE} WHERE command_id=NEW.command_id)
        OR NOT EXISTS (
            SELECT 1 FROM execution_commands AS command
            JOIN native_admission_decisions AS decision ON decision.command_id=command.id
            JOIN mainnet_authorization_events AS authorization_event ON authorization_event.sequence=NEW.grant_sequence
            JOIN account_sessions AS account ON account.id=authorization_event.session_id
            WHERE command.id=NEW.command_id AND command.environment='mainnet'
              AND account.environment=command.environment AND account.account_ref=command.account_ref
              AND authorization_event.kind='grant' AND decision.session_id=authorization_event.session_id
              AND decision.account_generation=authorization_event.generation
              AND decision.policy_fingerprint IS NOT NULL
        )
        """,
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {_TABLE} LIMIT 1")) is not None:
        raise RuntimeError("Mainnet dispatch history must be preserved")
    drop_trigger(f"{_TABLE}_guard", _TABLE)
    drop_retention(_TABLE)
    op.drop_table(_TABLE)
