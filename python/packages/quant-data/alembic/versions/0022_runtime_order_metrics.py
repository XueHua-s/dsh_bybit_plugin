"""Project durable order and risk counters from the existing append-only evidence."""

import sqlalchemy as sa

from alembic import op
from quant_data.migration_triggers import drop_trigger, row_trigger

revision = "0022_runtime_order_metrics"
down_revision = "0021_paper_equity"
branch_labels = None
depends_on = None

_TOTALS = "runtime_order_totals"
_RECEIPTS = "runtime_first_order_responses"
_COLUMNS = (
    "not_rejected",
    "rejected",
    "risk_rejections",
    "paper_protections",
    "emergency_transitions",
    "authorization_protections",
)
_RESPONSE_STATES = "('accepted','partially_filled','filled','cancelled','rejected')"
_ENVIRONMENTS = "('testnet', 'mainnet')"
_SOURCES = (
    ("admission_decisions", "risk_rejections", "'internal_paper'", "allowed = 0"),
    ("native_admission_decisions", "risk_rejections", None, "allowed = 0"),
    ("paper_protection_events", "paper_protections", "'internal_paper'", "1 = 1"),
    ("emergency_events", "emergency_transitions", None, "1 = 1"),
    ("mainnet_authorization_events", "authorization_protections", "'mainnet'", "kind IN ('revoke','invalidate')"),
)
_TRIGGERS = (
    ("runtime_totals_paper_session", "paper_sessions"),
    ("runtime_totals_venue_session", "account_sessions"),
    ("runtime_totals_first_response", _RECEIPTS),
    ("runtime_receipt_venue_response", "command_events"),
    ("runtime_receipt_paper_response", "paper_native_events"),
    *((f"runtime_totals_{table}", table) for table, _, _, _ in _SOURCES),
)


def upgrade() -> None:
    op.create_table(
        _TOTALS,
        sa.Column("environment", sa.String(16), primary_key=True),
        sa.Column("session_id", sa.String(128), primary_key=True),
        *(sa.Column(column, sa.BigInteger(), nullable=False, server_default="0") for column in _COLUMNS),
    )
    op.create_table(
        _RECEIPTS,
        sa.Column("command_id", sa.String(36), sa.ForeignKey("execution_commands.id"), primary_key=True),
        sa.Column("environment", sa.String(16), nullable=False),
        sa.Column("session_id", sa.String(128), nullable=False),
        sa.Column("rejected", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(("environment", "session_id"), (f"{_TOTALS}.environment", f"{_TOTALS}.session_id")),
        sa.CheckConstraint("rejected IN (0, 1)", name="ck_runtime_response_rejected"),
    )
    op.execute(f"INSERT INTO {_TOTALS} (environment, session_id) SELECT 'internal_paper', id FROM paper_sessions")
    op.execute(f"""
        INSERT INTO {_TOTALS} (environment, session_id)
        SELECT environment, id FROM account_sessions WHERE environment IN {_ENVIRONMENTS}
    """)
    row_trigger(
        "runtime_totals_paper_session",
        "paper_sessions",
        "INSERT",
        f"""
            INSERT INTO {_TOTALS} (environment, session_id) VALUES ('internal_paper', NEW.id);
        """,
        timing="AFTER",
    )
    row_trigger(
        "runtime_totals_venue_session",
        "account_sessions",
        "INSERT",
        f"""
            INSERT INTO {_TOTALS} (environment, session_id) VALUES (NEW.environment, NEW.id);
        """,
        timing="AFTER",
        when=f"NEW.environment IN {_ENVIRONMENTS}",
    )
    for table, column, environment, predicate in _SOURCES:
        _project_count(table, column, environment, predicate)
    _project_responses()


def _project_count(table: str, column: str, environment: str | None, predicate: str) -> None:
    # The only inputs are the fixed historical table and column names above.
    # Group the legacy rows once. A primary-key update handles each future receipt.
    scope = (
        f"{_TOTALS}.environment = {environment}"
        if environment is not None
        else f"{_TOTALS}.environment = (SELECT environment FROM account_sessions WHERE id = counts.session_id)"
    )
    trigger_environment = environment or "(SELECT environment FROM account_sessions WHERE id = NEW.session_id)"
    op.execute(f"""
        UPDATE {_TOTALS} SET {column} = {column} + counts.total
        FROM (SELECT session_id, COUNT(*) AS total FROM {table} WHERE {predicate} GROUP BY session_id) AS counts
        WHERE {_TOTALS}.session_id = counts.session_id AND {scope}
    """)
    row_trigger(
        f"runtime_totals_{table}",
        f"{table}",
        "INSERT",
        f"""
            UPDATE {_TOTALS} SET {column} = {column} + 1
            WHERE session_id = NEW.session_id AND environment = {trigger_environment};
        """,
        timing="AFTER",
        when=f"NEW.{predicate}" if predicate != "1 = 1" else None,
    )


def _project_responses() -> None:
    # The venue prefix is assigned exclusively by settlement of complete, joined reports.
    # Paper has a separate authoritative applied-event bit and the matching command version.
    paper = """
        FROM paper_native_events AS observed
        JOIN admission_decisions AS decision ON decision.command_id = observed.command_id
            AND decision.session_id = observed.session_id AND decision.allowed = 1
        JOIN command_events AS event ON event.command_id = observed.command_id
            AND event.event_id = observed.event_id AND event.state = observed.state
        WHERE observed.applied = 1
    """
    venue = f"""
        FROM command_events AS event
        JOIN native_admission_decisions AS decision ON decision.command_id = event.command_id AND decision.allowed = 1
        JOIN account_sessions AS account ON account.id = decision.session_id
        JOIN {_TOTALS} AS scope ON scope.environment = account.environment AND scope.session_id = account.id
        WHERE substr(event.event_id, 1, 22) = 'internal:venue-report:'
    """
    for rows, environment in ((paper, "'internal_paper'"), (venue, "account.environment")):
        op.execute(f"""
            INSERT INTO {_RECEIPTS} (command_id, environment, session_id, rejected)
            SELECT command_id, environment, session_id, rejected FROM (
                SELECT event.command_id, {environment} AS environment, decision.session_id,
                    CAST(event.state = 'rejected' AS INTEGER) AS rejected,
                    ROW_NUMBER() OVER (PARTITION BY event.command_id ORDER BY event.version) AS position
                {rows} AND event.state IN {_RESPONSE_STATES}
            ) AS ranked WHERE position = 1
        """)
    op.execute(f"""
        UPDATE {_TOTALS} SET rejected = counts.rejected, not_rejected = counts.not_rejected
        FROM (
            SELECT environment, session_id, SUM(rejected) AS rejected, SUM(1 - rejected) AS not_rejected
            FROM {_RECEIPTS} GROUP BY environment, session_id
        ) AS counts
        WHERE {_TOTALS}.environment = counts.environment AND {_TOTALS}.session_id = counts.session_id
    """)
    row_trigger(
        "runtime_totals_first_response",
        f"{_RECEIPTS}",
        "INSERT",
        f"""
            UPDATE {_TOTALS} SET rejected = rejected + NEW.rejected, not_rejected = not_rejected + 1 - NEW.rejected
            WHERE environment = NEW.environment AND session_id = NEW.session_id;
        """,
        timing="AFTER",
    )
    row_trigger(
        "runtime_receipt_paper_response",
        "paper_native_events",
        "INSERT",
        f"""
            INSERT INTO {_RECEIPTS} (command_id, environment, session_id, rejected)
            SELECT NEW.command_id, 'internal_paper', NEW.session_id, CAST(NEW.state = 'rejected' AS INTEGER)
            FROM admission_decisions AS decision
            JOIN command_events AS event ON event.command_id = NEW.command_id
                AND event.event_id = NEW.event_id AND event.state = NEW.state
            WHERE decision.command_id = NEW.command_id AND decision.session_id = NEW.session_id AND decision.allowed = 1
            ON CONFLICT(command_id) DO NOTHING;
        """,
        timing="AFTER",
        when=f"NEW.applied = 1 AND NEW.state IN {_RESPONSE_STATES}",
    )
    row_trigger(
        "runtime_receipt_venue_response",
        "command_events",
        "INSERT",
        f"""
            INSERT INTO {_RECEIPTS} (command_id, environment, session_id, rejected)
            SELECT NEW.command_id, account.environment, account.id, CAST(NEW.state = 'rejected' AS INTEGER)
            FROM native_admission_decisions AS decision JOIN account_sessions AS account ON account.id = decision.session_id
            JOIN {_TOTALS} AS scope ON scope.environment = account.environment AND scope.session_id = account.id
            WHERE decision.command_id = NEW.command_id AND decision.allowed = 1
            ON CONFLICT(command_id) DO NOTHING;
        """,
        timing="AFTER",
        when=f"substr(NEW.event_id, 1, 22) = 'internal:venue-report:' AND NEW.state IN {_RESPONSE_STATES}",
    )


def downgrade() -> None:
    for name, table in _TRIGGERS:
        drop_trigger(name, table)
    op.drop_table(_RECEIPTS)
    op.drop_table(_TOTALS)
