"""Retain Mainnet authorization and stable reconciliation evidence."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, reject_change, retain_rows

revision = "0017_mainnet_authority"
down_revision = "0016_mainnet_account_scope"
branch_labels = None
depends_on = None

_EVENTS = "mainnet_authorization_events"
_FACTS = "mainnet_reconciliation_facts"


def upgrade() -> None:
    op.create_table(
        _EVENTS,
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.String(128), sa.ForeignKey("account_sessions.id"), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("request_digest", sa.String(64)),
        sa.Column("approval_digest", sa.String(64)),
        sa.Column("preview_json", sa.Text()),
        sa.Column("reconciliation_revision", sa.Integer(), nullable=False),
        sa.Column("occurred_at_ns", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("session_id", "kind", "request_digest", name="uq_mainnet_authorization_request"),
        sa.UniqueConstraint("approval_digest", name="uq_mainnet_operator_approval"),
        sa.CheckConstraint(
            """
            (kind = 'prepare' AND request_digest IS NOT NULL AND approval_digest IS NULL AND preview_json IS NOT NULL)
            OR (kind = 'grant' AND request_digest IS NOT NULL AND approval_digest IS NOT NULL AND preview_json IS NULL)
            OR (kind = 'revoke' AND request_digest IS NOT NULL AND approval_digest IS NULL AND preview_json IS NULL)
            OR (kind = 'invalidate' AND request_digest IS NULL AND approval_digest IS NULL AND preview_json IS NULL)
            """,
            name="ck_mainnet_authorization_event",
        ),
    )
    op.create_index("ix_mainnet_authorization_session_sequence", _EVENTS, ["session_id", "sequence"])
    op.create_table(
        _FACTS,
        sa.Column("session_id", sa.String(128), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("digest", sa.String(64)),
        sa.ForeignKeyConstraint(
            ("session_id", "revision"),
            ("reconciliation_snapshots.session_id", "reconciliation_snapshots.revision"),
        ),
    )
    for table in (_EVENTS, _FACTS):
        retain_rows(table, "Mainnet authority evidence is retained")
    reject_change(
        f"{_EVENTS}_guard",
        f"{_EVENTS}",
        "INSERT",
        "Mainnet authority event is outside scope or already retained",
        when=f"""NOT EXISTS (
            SELECT 1 FROM account_sessions WHERE id=NEW.session_id
                AND environment='mainnet' AND generation=NEW.generation
        ) OR EXISTS (
            SELECT 1 FROM {_EVENTS} AS event WHERE event.sequence=NEW.sequence
                OR event.approval_digest=NEW.approval_digest
                OR (event.session_id=NEW.session_id AND event.kind=NEW.kind AND event.request_digest=NEW.request_digest)
        )
        """,
    )
    reject_change(
        f"{_FACTS}_guard",
        f"{_FACTS}",
        "INSERT",
        "Mainnet reconciliation facts are outside scope or already retained",
        when=f"""NOT EXISTS (
            SELECT 1 FROM account_sessions AS account JOIN reconciliation_snapshots AS snapshot
              ON snapshot.session_id=account.id
            WHERE account.id=NEW.session_id AND account.environment='mainnet'
              AND snapshot.revision=NEW.revision AND snapshot.generation=account.generation
        ) OR EXISTS (SELECT 1 FROM {_FACTS} WHERE session_id=NEW.session_id AND revision=NEW.revision)
        """,
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {_EVENTS} LIMIT 1")) is not None:
        raise RuntimeError("Mainnet authorization history must be preserved")
    for table in (_FACTS, _EVENTS):
        drop_trigger(f"{table}_guard", table)
        drop_retention(table)
    op.drop_table(_FACTS)
    op.drop_table(_EVENTS)
