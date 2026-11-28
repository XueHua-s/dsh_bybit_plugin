"""Preserve inputs and completed windows for scheduled model reviews."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, reject_change, retain_rows

revision = "0013_model_review_runs"
down_revision = "0012_model_evidence"
branch_labels = None
depends_on = None

_TABLE = "research_model_review_runs"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("schedule_digest", sa.String(64), primary_key=True),
        sa.Column("end_ms", sa.BigInteger(), primary_key=True),
        sa.Column("schedule_json", sa.Text(), nullable=False),
        sa.Column("evidence_digest", sa.String(64), sa.ForeignKey("research_model_evidence.digest"), nullable=False),
        sa.Column("dataset_digest", sa.String(64), nullable=False),
        sa.Column("dataset", sa.LargeBinary(), nullable=False),
        sa.Column("recorded_at_ms", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("length(dataset) BETWEEN 1 AND 4194304", name="review_run_dataset_size"),
    )
    retain_rows(_TABLE, "scheduled model review is retained")
    reject_change(
        f"{_TABLE}_no_replace",
        f"{_TABLE}",
        "INSERT",
        "scheduled model review is retained",
        when=f"""EXISTS (SELECT 1 FROM {_TABLE} WHERE schedule_digest=NEW.schedule_digest AND end_ms=NEW.end_ms)
        """,
    )
    reject_change(
        f"{_TABLE}_requires_evidence",
        f"{_TABLE}",
        "INSERT",
        "scheduled model review evidence is missing",
        when="""NOT EXISTS (
            SELECT 1 FROM research_model_evidence WHERE digest=NEW.evidence_digest AND kind='frozen_review'
        )
        """,
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {_TABLE} LIMIT 1")) is not None:
        raise RuntimeError("refusing downgrade: scheduled model review records user data")
    drop_trigger(f"{_TABLE}_requires_evidence", _TABLE)
    drop_trigger(f"{_TABLE}_no_replace", _TABLE)
    drop_retention(_TABLE)
    op.drop_table(_TABLE)
