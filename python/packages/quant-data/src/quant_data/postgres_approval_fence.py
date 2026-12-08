"""Reserve approvals across the PostgreSQL authorization journals in one transaction."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, retain_rows, row_trigger

APPROVAL_CLAIMS = "mainnet_operator_approval_claims"
_GRANTS = "mainnet_authorization_events"


def create_approval_fence() -> None:
    # Hold grant writers while existing approvals are copied and the trigger is installed.
    op.execute(f"LOCK TABLE {_GRANTS} IN SHARE ROW EXCLUSIVE MODE")
    op.create_table(
        APPROVAL_CLAIMS,
        sa.Column("approval_digest", sa.String(64), primary_key=True),
        sa.Column("revocation_sequence", sa.Integer(), sa.ForeignKey(f"{_GRANTS}.sequence"), unique=True),
    )
    op.execute(f"""
        INSERT INTO {APPROVAL_CLAIMS} (approval_digest)
        SELECT approval_digest FROM {_GRANTS} WHERE kind = 'grant'
    """)
    retain_rows(APPROVAL_CLAIMS, "Mainnet operator approval claim is retained")
    row_trigger(
        f"{_GRANTS}_claim_approval",
        _GRANTS,
        "INSERT",
        f"INSERT INTO {APPROVAL_CLAIMS} (approval_digest) VALUES (NEW.approval_digest);",
        timing="AFTER",
        when="NEW.kind = 'grant'",
    )


def claim_revocation_approval(table: str) -> None:
    row_trigger(
        f"{table}_claim_approval",
        table,
        "INSERT",
        f"""INSERT INTO {APPROVAL_CLAIMS} (approval_digest, revocation_sequence)
            VALUES (NEW.approval_digest, NEW.revocation_sequence);""",
        timing="AFTER",
    )


def drop_revocation_claim(table: str) -> None:
    drop_trigger(f"{table}_claim_approval", table)


def drop_approval_fence() -> None:
    drop_trigger(f"{_GRANTS}_claim_approval", _GRANTS)
    drop_retention(APPROVAL_CLAIMS)
    op.drop_table(APPROVAL_CLAIMS)
