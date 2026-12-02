"""Record strategy activation and restoration within a specific Testnet grant."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_retention, drop_trigger, postgres, reject_change, retain_rows

revision = "0029_strategy_activation"
down_revision = "0028_market_instrument_metadata"
branch_labels = None
depends_on = None

_TABLE = "native_strategy_activations"
_SCOPE = "ix_native_strategy_activation_scope"
_MESSAGE = "strategy activation history is append-only"
_NO_REPLACE = "native_strategy_activations_no_replace"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.String(128), sa.ForeignKey("account_sessions.id"), nullable=False),
        sa.Column("request_id", sa.String(128), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("entry_revision", sa.Integer(), nullable=False),
        sa.Column("grant_digest", sa.String(64), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("strategy_id", sa.String(64)),
        sa.Column("version", sa.String(64)),
        sa.Column("evaluation_digest", sa.String(64)),
        sa.Column("recorded_at_ns", sa.BigInteger(), nullable=False),
        sa.Column("expires_at_ns", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("session_id", "request_id", name="uq_native_strategy_activation_request"),
        sa.CheckConstraint(
            "(strategy_id IS NULL AND version IS NULL AND evaluation_digest IS NULL) OR "
            "(strategy_id IS NOT NULL AND version IS NOT NULL AND evaluation_digest IS NOT NULL)",
            name="ck_strategy_activation_focus",
        ),
        sa.CheckConstraint(
            "entry_revision >= 0 AND generation > 0 AND recorded_at_ns > 0 AND expires_at_ns > recorded_at_ns",
            name="ck_strategy_activation_scope",
        ),
    )
    op.create_index(_SCOPE, _TABLE, ["session_id", "generation", "grant_digest", "entry_revision", "symbol"])
    retain_rows(_TABLE, _MESSAGE)
    if not postgres():
        reject_change(
            _NO_REPLACE,
            _TABLE,
            "INSERT",
            _MESSAGE,
            when=(
                "EXISTS (SELECT 1 FROM native_strategy_activations WHERE id=NEW.id "
                "OR (session_id=NEW.session_id AND request_id=NEW.request_id))"
            ),
        )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("strategy activation downgrade requires an online emptiness check")
    if postgres():
        op.execute("LOCK TABLE native_strategy_activations IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().execute(sa.text("SELECT 1 FROM native_strategy_activations LIMIT 1")).scalar() is not None:
        raise RuntimeError("refusing downgrade: strategy activations contain user data; restore a verified backup")
    if not postgres():
        drop_trigger(_NO_REPLACE, _TABLE)
    drop_retention(_TABLE)
    op.drop_index(_SCOPE, table_name=_TABLE)
    op.drop_table(_TABLE)
