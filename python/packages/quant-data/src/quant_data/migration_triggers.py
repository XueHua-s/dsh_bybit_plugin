"""Render fixed Alembic trigger declarations for SQLite and PostgreSQL."""

from alembic import op


def postgres() -> bool:
    return op.get_context().dialect.name == "postgresql"


def row_trigger(
    name: str, table: str, event: str, statements: str, *, timing: str = "BEFORE", when: str | None = None
) -> None:
    """Install a row trigger whose SQL comes from the enclosing migration."""
    _trigger(name, table, event, statements, timing=timing, when=when, per_row=True)


def reject_change(
    name: str,
    table: str,
    event: str,
    message: str,
    *,
    when: str | None = None,
) -> None:
    """Reject a fixed DDL operation or a row that violates a stored invariant."""
    if postgres():
        statement = f"RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = '{message}';"
    else:
        statement = f"SELECT RAISE(ABORT, '{message}');"
    row_trigger(name, table, event, statement, when=when)


def retain_rows(table: str, message: str) -> None:
    """Retain the UPDATE and DELETE guards and cover PostgreSQL TRUNCATE."""
    reject_change(f"{table}_no_update", table, "UPDATE", message)
    retain_deletions(table, message)


def retain_deletions(table: str, message: str) -> None:
    reject_change(f"{table}_no_delete", table, "DELETE", message)
    if postgres():
        _trigger(
            f"{table}_no_truncate",
            table,
            "TRUNCATE",
            f"RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = '{message}';",
            timing="BEFORE",
            when=None,
            per_row=False,
        )


def drop_trigger(name: str, table: str) -> None:
    if postgres():
        op.execute(f"DROP TRIGGER {name} ON {table}")
        op.execute(f"DROP FUNCTION {name}()")
    else:
        op.execute(f"DROP TRIGGER {name}")


def drop_retention(table: str) -> None:
    drop_trigger(f"{table}_no_update", table)
    drop_deletion_guards(table)


def drop_deletion_guards(table: str) -> None:
    drop_trigger(f"{table}_no_delete", table)
    if postgres():
        drop_trigger(f"{table}_no_truncate", table)


def _trigger(
    name: str,
    table: str,
    event: str,
    statements: str,
    *,
    timing: str,
    when: str | None,
    per_row: bool,
) -> None:
    if postgres():
        body = statements if when is None else f"IF ({when}) THEN\n{statements}\nEND IF;"
        returned = "NULL" if not per_row else "OLD" if event == "DELETE" else "NEW"
        level = "ROW" if per_row else "STATEMENT"
        op.execute(f"""
            CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql {_postgres_search_path()} AS $trigger$
            BEGIN
                {body}
                RETURN {returned};
            END;
            $trigger$
        """)
        op.execute(f"CREATE TRIGGER {name} {timing} {event} ON {table} FOR EACH {level} EXECUTE FUNCTION {name}()")
    else:
        condition = "" if when is None else f" WHEN {when}"
        op.execute(f"CREATE TRIGGER {name} {timing} {event} ON {table}{condition} BEGIN\n{statements}\nEND;")


def _postgres_search_path() -> str:
    # Trigger predicates must resolve the migration's tables even when the caller changes search_path.
    context = op.get_context()
    if context.as_sql:
        return "SET search_path FROM CURRENT"
    schema = op.get_bind().exec_driver_sql("SELECT current_schema()").scalar_one()
    if not isinstance(schema, str):
        raise TypeError("PostgreSQL migration requires an active schema")
    quoted = context.dialect.identifier_preparer.quote_identifier(schema)
    return f"SET search_path TO pg_catalog, {quoted}, pg_temp"
