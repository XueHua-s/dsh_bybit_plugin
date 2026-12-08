"""Retain trained research model versions and their immutable evidence."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, reject_change, retain_rows

revision = "0012_model_evidence"
down_revision = "0011_paper_trial_evidence"
branch_labels = None
depends_on = None

_TABLES = ("research_model_versions", "research_model_evidence")


def upgrade() -> None:
    op.create_table(
        _TABLES[0],
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("manifest_json", sa.Text(), nullable=False),
        sa.Column("recorded_at_ms", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_research_model_versions_symbol", _TABLES[0], ["symbol"])
    op.create_table(
        _TABLES[1],
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("version_digest", sa.String(64), sa.ForeignKey(f"{_TABLES[0]}.digest"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("report_text", sa.Text(), nullable=False),
        sa.Column("isolation_json", sa.Text(), nullable=False),
        sa.Column("hypothesis", sa.String(1000), nullable=True),
        sa.Column("recorded_at_ms", sa.BigInteger(), nullable=False),
    )
    op.create_index("ix_research_model_evidence_version", _TABLES[1], ["version_digest", "recorded_at_ms"])
    for table in _TABLES:
        retain_rows(table, "research model evidence is retained")
        reject_change(
            f"{table}_no_replace",
            f"{table}",
            "INSERT",
            "research model evidence is retained",
            when=f"""EXISTS (SELECT 1 FROM {table} WHERE digest=NEW.digest)
            """,
        )
    reject_change(
        "research_model_evidence_requires_version",
        "research_model_evidence",
        "INSERT",
        "research model version missing",
        when="""NOT EXISTS (SELECT 1 FROM research_model_versions WHERE digest=NEW.version_digest)
        """,
    )


def downgrade() -> None:
    for table in _TABLES:
        if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")) is not None:
            raise RuntimeError("refusing downgrade: model research records user data")
    drop_trigger("research_model_evidence_requires_version", _TABLES[1])
    for table in reversed(_TABLES):
        drop_trigger(f"{table}_no_replace", table)
        drop_retention(table)
        op.drop_table(table)
