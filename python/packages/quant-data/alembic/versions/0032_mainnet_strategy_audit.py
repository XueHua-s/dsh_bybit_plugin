"""Add durable Mainnet proposal metadata to the native request ledger."""

import sqlalchemy as sa

from alembic import op

revision = "0032_mainnet_strategy_audit"
down_revision = "0031_native_protection_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name, column in (
        ("strategy_id", sa.String(96)),
        ("strategy_version", sa.String(64)),
        ("evidence_digest", sa.String(64)),
        ("target_exposure", sa.String(64)),
        ("cycle_id", sa.String(128)),
    ):
        op.add_column("native_strategy_requests", sa.Column(name, column, nullable=True))
    op.create_index(
        "ix_strategy_requests_mainnet_cycle",
        "native_strategy_requests",
        ["session_id", "cycle_id"],
    )
    op.create_index(
        "uq_strategy_requests_mainnet_active_generation",
        "native_strategy_requests",
        ["session_id", "generation"],
        unique=True,
        sqlite_where=sa.text("strategy_id IS NOT NULL AND outcome IN ('queued', 'evaluating')"),
        postgresql_where=sa.text("strategy_id IS NOT NULL AND outcome IN ('queued', 'evaluating')"),
    )


def downgrade() -> None:
    if (
        op.get_bind().scalar(
            sa.text(
                "SELECT 1 FROM native_strategy_requests "
                "WHERE strategy_id IS NOT NULL OR strategy_version IS NOT NULL "
                "OR evidence_digest IS NOT NULL OR target_exposure IS NOT NULL OR cycle_id IS NOT NULL LIMIT 1"
            )
        )
        is not None
    ):
        raise RuntimeError(
            "refusing downgrade: Mainnet strategy audit history contains user data; restore a verified backup instead"
        )
    op.drop_index("uq_strategy_requests_mainnet_active_generation", table_name="native_strategy_requests")
    op.drop_index("ix_strategy_requests_mainnet_cycle", table_name="native_strategy_requests")
    for name in ("cycle_id", "target_exposure", "evidence_digest", "strategy_version", "strategy_id"):
        op.drop_column("native_strategy_requests", name)
