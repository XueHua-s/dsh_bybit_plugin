"""Initialize committed order and risk counters for Demo sessions."""

from alembic import op
from quant_data.migration_triggers import drop_trigger, row_trigger

revision = "0024_demo_order_metrics"
down_revision = "0023_demo_account_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Older SQLite clients with foreign keys disabled could leave orphan Demo projections.
    op.execute("DELETE FROM runtime_first_order_responses WHERE environment = 'demo'")
    op.execute("""
        INSERT INTO runtime_order_totals (environment, session_id, risk_rejections, emergency_transitions)
        SELECT 'demo', account.id,
            (SELECT count(*) FROM native_admission_decisions WHERE session_id = account.id AND allowed = 0),
            (SELECT count(*) FROM emergency_events WHERE session_id = account.id)
        FROM account_sessions AS account WHERE account.environment = 'demo'
    """)
    op.execute("""
        INSERT INTO runtime_first_order_responses (command_id, environment, session_id, rejected)
        SELECT command_id, 'demo', session_id, rejected FROM (
            SELECT event.command_id, account.id AS session_id, CAST(event.state = 'rejected' AS INTEGER) AS rejected,
                row_number() OVER (PARTITION BY event.command_id ORDER BY event.version) AS position
            FROM command_events AS event
            JOIN native_admission_decisions AS decision ON decision.command_id = event.command_id AND decision.allowed = 1
            JOIN account_sessions AS account ON account.id = decision.session_id AND account.environment = 'demo'
            WHERE substr(event.event_id, 1, 22) = 'internal:venue-report:'
                AND event.state IN ('accepted','partially_filled','filled','cancelled','rejected')
        ) AS ranked WHERE position = 1
    """)
    row_trigger(
        "runtime_totals_demo_session",
        "account_sessions",
        "INSERT",
        """
            INSERT INTO runtime_order_totals (environment, session_id) VALUES ('demo', NEW.id);
        """,
        timing="AFTER",
        when="NEW.environment = 'demo'",
    )


def downgrade() -> None:
    drop_trigger("runtime_totals_demo_session", "account_sessions")
    op.execute("DELETE FROM runtime_first_order_responses WHERE environment = 'demo'")
    op.execute("DELETE FROM runtime_order_totals WHERE environment = 'demo'")
