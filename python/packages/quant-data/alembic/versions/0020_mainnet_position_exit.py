"""Preserve an independently approved, single Mainnet position reduction."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, postgres, reject_change, retain_rows
from quant_data.postgres_approval_fence import claim_revocation_approval, drop_revocation_claim

revision = "0020_mainnet_position_exit"
down_revision = "0019_mainnet_emergency"
branch_labels = None
depends_on = None

_DRAFTS = "mainnet_exit_drafts"
_APPROVALS = "mainnet_exit_approvals"
_DISPATCHES = "mainnet_exit_dispatches"
_TABLES = (_DRAFTS, _APPROVALS, _DISPATCHES)
_EARLIER_STREAMS = ("mainnet_authorization_events", "mainnet_emergency_approvals")


def upgrade() -> None:
    op.create_table(
        _DRAFTS,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.String(128), sa.ForeignKey("account_sessions.id"), nullable=False),
        sa.Column("request_id", sa.String(128), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("control_sequence", sa.Integer(), nullable=False),
        sa.Column("native_cursor", sa.Integer(), nullable=False),
        sa.Column("position_digest", sa.String(64), nullable=False),
        sa.Column("policy_digest", sa.String(64), nullable=False),
        sa.Column("command_json", sa.Text(), nullable=False),
        sa.Column("prepared_at_ns", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("session_id", "request_id", name="uq_mainnet_exit_request"),
    )
    op.create_table(
        _APPROVALS,
        sa.Column(
            "revocation_sequence",
            sa.Integer(),
            sa.ForeignKey("mainnet_authorization_events.sequence"),
            primary_key=True,
        ),
        sa.Column("draft_id", sa.Integer(), sa.ForeignKey(f"{_DRAFTS}.id"), unique=True, nullable=False),
        sa.Column("approval_digest", sa.String(64), unique=True, nullable=False),
        sa.Column("expires_at_ns", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        _DISPATCHES,
        sa.Column("command_id", sa.String(36), sa.ForeignKey("execution_commands.id"), primary_key=True),
        sa.Column(
            "approval_sequence",
            sa.Integer(),
            sa.ForeignKey(f"{_APPROVALS}.revocation_sequence"),
            unique=True,
            nullable=False,
        ),
    )
    for table in _TABLES:
        retain_rows(table, "Mainnet position exit evidence is retained")
    reject_change(
        f"{_DRAFTS}_guard",
        f"{_DRAFTS}",
        "INSERT",
        "Mainnet exit preview is outside scope or already retained",
        when=f"""EXISTS (SELECT 1 FROM {_DRAFTS} WHERE id=NEW.id OR (session_id=NEW.session_id AND request_id=NEW.request_id))
        OR NOT EXISTS (
            SELECT 1 FROM account_sessions AS account JOIN reconciliation_snapshots AS snapshot
              ON snapshot.session_id=account.id
            WHERE account.id=NEW.session_id AND account.environment='mainnet' AND account.generation=NEW.generation
              AND account.reconciliation_revision=NEW.revision AND snapshot.revision=NEW.revision
              AND snapshot.generation=NEW.generation AND snapshot.complete=1
        )
        """,
    )
    reject_change(
        f"{_APPROVALS}_guard",
        f"{_APPROVALS}",
        "INSERT",
        "Mainnet exit approval is outside scope or already retained",
        when=f"""EXISTS (
            SELECT 1 FROM {_APPROVALS} WHERE revocation_sequence=NEW.revocation_sequence
                OR draft_id=NEW.draft_id OR approval_digest=NEW.approval_digest
        ) OR EXISTS (SELECT 1 FROM mainnet_authorization_events WHERE approval_digest=NEW.approval_digest)
        OR EXISTS (
            SELECT 1 FROM mainnet_emergency_approvals WHERE approval_digest=NEW.approval_digest
                OR revocation_sequence=NEW.revocation_sequence
        ) OR NOT EXISTS (
            SELECT 1 FROM {_DRAFTS} AS draft JOIN mainnet_authorization_events AS revoke
              ON revoke.session_id=draft.session_id AND revoke.generation=draft.generation
            JOIN account_sessions AS account ON account.id=draft.session_id
            WHERE draft.id=NEW.draft_id AND revoke.sequence=NEW.revocation_sequence AND revoke.kind='revoke'
              AND account.environment='mainnet' AND account.generation=revoke.generation AND account.protected=1
              AND revoke.occurred_at_ns<NEW.expires_at_ns
        )
        """,
    )
    reject_change(
        f"{_DISPATCHES}_guard",
        f"{_DISPATCHES}",
        "INSERT",
        "Mainnet exit dispatch is outside scope or already retained",
        when=f"""EXISTS (
            SELECT 1 FROM {_DISPATCHES} WHERE command_id=NEW.command_id OR approval_sequence=NEW.approval_sequence
        ) OR NOT EXISTS (
            SELECT 1 FROM execution_commands AS command
            JOIN native_admission_decisions AS decision ON decision.command_id=command.id
            JOIN {_APPROVALS} AS approval ON approval.revocation_sequence=NEW.approval_sequence
            JOIN {_DRAFTS} AS draft ON draft.id=approval.draft_id
            JOIN account_sessions AS account ON account.id=draft.session_id
            WHERE command.id=NEW.command_id AND command.environment='mainnet' AND command.account_ref=account.account_ref
              AND command.request_id=draft.request_id AND command.command_json=draft.command_json
              AND decision.session_id=draft.session_id AND decision.account_generation=draft.generation
              AND decision.policy_fingerprint=draft.policy_digest
        )
        """,
    )
    if postgres():
        claim_revocation_approval(_APPROVALS)
    else:
        for stream in _EARLIER_STREAMS:
            reject_change(
                f"{stream}_exit_approval_not_reused",
                stream,
                "INSERT",
                "Mainnet operator approval is already retained",
                when=f"""NEW.approval_digest IS NOT NULL
                  AND EXISTS (SELECT 1 FROM {_APPROVALS} WHERE approval_digest=NEW.approval_digest)
                """,
            )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {_DRAFTS} LIMIT 1")) is not None:
        raise RuntimeError("Mainnet position exit history must be preserved")
    if postgres():
        drop_revocation_claim(_APPROVALS)
    else:
        for stream in _EARLIER_STREAMS:
            drop_trigger(f"{stream}_exit_approval_not_reused", stream)
    for table in reversed(_TABLES):
        drop_trigger(f"{table}_guard", table)
        drop_retention(table)
        op.drop_table(table)
