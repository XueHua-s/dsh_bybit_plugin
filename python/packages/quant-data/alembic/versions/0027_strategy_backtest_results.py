"""Retain native strategy backtest results under an immutable run identity."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, postgres, reject_change, retain_rows

revision = "0027_strategy_backtest_results"
down_revision = "0026_candidate_validation"
branch_labels = None
depends_on = None

_TABLE = "strategy_backtest_results"
_NO_REPLACE = "strategy_backtest_results_no_replace"
_RETAINED = "strategy backtest results are retained"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("identity_sha256", sa.String(64), primary_key=True),
        sa.Column("result_sha256", sa.String(64), nullable=False),
        sa.Column("document_json", sa.Text(), nullable=False),
        sa.Column("created_at_ms", sa.BigInteger(), nullable=False),
    )
    retain_rows(_TABLE, _RETAINED)
    if not postgres():
        reject_change(
            _NO_REPLACE,
            _TABLE,
            "INSERT",
            _RETAINED,
            when="EXISTS (SELECT 1 FROM strategy_backtest_results WHERE identity_sha256=NEW.identity_sha256)",
        )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("strategy backtest downgrade requires an online emptiness check")
    if postgres():
        op.execute("LOCK TABLE strategy_backtest_results IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().execute(sa.text("SELECT 1 FROM strategy_backtest_results LIMIT 1")).scalar() is not None:
        raise RuntimeError("refusing downgrade: backtest results contain user data; restore a verified backup")
    if not postgres():
        drop_trigger(_NO_REPLACE, _TABLE)
    drop_retention(_TABLE)
    op.drop_table(_TABLE)
