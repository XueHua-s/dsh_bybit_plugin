"""Retain immutable, content-addressed research tool artifacts."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, reject_change, retain_rows

revision = "0015_research_artifacts"
down_revision = "0014_paper_journal_guards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_artifacts",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("document_json", sa.Text(), nullable=False),
        sa.Column("created_at_ms", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "kind in ('factor', 'strategy_candidate', 'model_evaluation')", name="ck_research_artifact_kind"
        ),
    )
    retain_rows("research_artifacts", "research artifacts are retained")
    reject_change(
        "research_artifacts_no_replace",
        "research_artifacts",
        "INSERT",
        "research artifacts are retained",
        when="EXISTS (SELECT 1 FROM research_artifacts WHERE digest=NEW.digest)",
    )


def downgrade() -> None:
    drop_trigger("research_artifacts_no_replace", "research_artifacts")
    drop_retention("research_artifacts")
    op.drop_table("research_artifacts")
