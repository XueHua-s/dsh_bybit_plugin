"""Retain independent strategy candidate validation alongside Lab artifacts."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import postgres, reject_change, retain_rows

revision = "0026_candidate_validation"
down_revision = "0025_testnet_account_scope"
branch_labels = None
depends_on = None

_TABLE = "research_artifacts"
_CONSTRAINT = "ck_research_artifact_kind"
_ORIGINAL = "kind in ('factor', 'strategy_candidate', 'model_evaluation')"
_EXPANDED = "kind in ('factor', 'strategy_candidate', 'model_evaluation', 'strategy_candidate_validation')"


def _replace_constraint(previous: str, current: str) -> None:
    source = None
    if not postgres() and op.get_context().as_sql:
        source = sa.Table(
            _TABLE,
            sa.MetaData(),
            sa.Column("digest", sa.String(64), primary_key=True),
            sa.Column("kind", sa.String(32), nullable=False),
            sa.Column("document_json", sa.Text(), nullable=False),
            sa.Column("created_at_ms", sa.BigInteger(), nullable=False),
            sa.CheckConstraint(previous, name=_CONSTRAINT),
        )
    with op.batch_alter_table(_TABLE, copy_from=source) as batch:
        batch.drop_constraint(_CONSTRAINT, type_="check")
        batch.create_check_constraint(_CONSTRAINT, current)
    if not postgres():
        # SQLite rebuilds the table when changing a check constraint.
        retain_rows(_TABLE, "research artifacts are retained")
        reject_change(
            "research_artifacts_no_replace",
            _TABLE,
            "INSERT",
            "research artifacts are retained",
            when="EXISTS (SELECT 1 FROM research_artifacts WHERE digest=NEW.digest)",
        )


def upgrade() -> None:
    _replace_constraint(_ORIGINAL, _EXPANDED)


def downgrade() -> None:
    if (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM research_artifacts WHERE kind = 'strategy_candidate_validation' LIMIT 1"))
        .scalar()
    ):
        raise RuntimeError("refusing downgrade: candidate validation contains user data; restore a verified backup")
    _replace_constraint(_EXPANDED, _ORIGINAL)
