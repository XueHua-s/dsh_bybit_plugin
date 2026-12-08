"""Retain versioned instrument metadata for public Testnet markets."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, postgres, reject_change, retain_deletions

revision = "0028_market_instrument_metadata"
down_revision = "0027_strategy_backtest_results"
branch_labels = None
depends_on = None

_TABLE = "market_instrument_versions"
_MESSAGE = "market instrument versions are retained"
_NO_REPLACE = "market_instrument_versions_no_replace"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("category", sa.String(8), primary_key=True),
        sa.Column("symbol", sa.String(32), primary_key=True),
        sa.Column("first_observed_ms", sa.BigInteger(), primary_key=True),
        sa.Column("observed_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("metadata_sha256", sa.String(64), nullable=False),
        sa.Column("document_json", sa.Text(), nullable=False),
        sa.CheckConstraint("category IN ('spot', 'linear')", name="ck_market_instrument_category"),
        sa.CheckConstraint(
            "first_observed_ms > 0 AND observed_at_ms >= first_observed_ms", name="ck_market_instrument_time"
        ),
    )
    retain_deletions(_TABLE, _MESSAGE)
    reject_change(
        f"{_TABLE}_no_update",
        _TABLE,
        "UPDATE",
        _MESSAGE,
        when=(
            "NEW.category <> OLD.category OR NEW.symbol <> OLD.symbol "
            "OR NEW.first_observed_ms <> OLD.first_observed_ms OR NEW.observed_at_ms < OLD.observed_at_ms "
            "OR NEW.metadata_sha256 <> OLD.metadata_sha256 OR NEW.document_json <> OLD.document_json"
        ),
    )
    if not postgres():
        reject_change(
            _NO_REPLACE,
            _TABLE,
            "INSERT",
            _MESSAGE,
            when=(
                "EXISTS (SELECT 1 FROM market_instrument_versions WHERE category=NEW.category "
                "AND symbol=NEW.symbol AND first_observed_ms=NEW.first_observed_ms)"
            ),
        )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("instrument metadata downgrade requires an online emptiness check")
    if postgres():
        op.execute("LOCK TABLE market_instrument_versions IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().execute(sa.text("SELECT 1 FROM market_instrument_versions LIMIT 1")).scalar() is not None:
        raise RuntimeError("refusing downgrade: instrument metadata contains user data; restore a verified backup")
    if not postgres():
        drop_trigger(_NO_REPLACE, _TABLE)
    drop_retention(_TABLE)
    op.drop_table(_TABLE)
