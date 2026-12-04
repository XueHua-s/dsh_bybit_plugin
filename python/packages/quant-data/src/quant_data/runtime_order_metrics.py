"""Read the session's committed order monitoring projection without holding a writer lock."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, ForeignKeyConstraint, Integer, String, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base

_READ = (
    "SELECT not_rejected, rejected, risk_rejections, paper_protections, emergency_transitions,"
    " authorization_protections FROM runtime_order_totals WHERE environment = :environment AND session_id = :session"
)


class RuntimeOrderTotals(Base):
    __tablename__ = "runtime_order_totals"
    environment: Mapped[str] = mapped_column(String(16), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    not_rejected: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    rejected: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    risk_rejections: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    paper_protections: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    emergency_transitions: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    authorization_protections: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")


class FirstOrderResponse(Base):
    __tablename__ = "runtime_first_order_responses"
    __table_args__ = (
        ForeignKeyConstraint(
            ("environment", "session_id"), ("runtime_order_totals.environment", "runtime_order_totals.session_id")
        ),
        CheckConstraint("rejected IN (0, 1)", name="ck_runtime_response_rejected"),
    )
    command_id: Mapped[str] = mapped_column(String(36), ForeignKey("execution_commands.id"), primary_key=True)
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False)
    rejected: Mapped[int] = mapped_column(Integer, nullable=False)


@dataclass(frozen=True, slots=True)
class OrderTotals:
    not_rejected: int
    rejected: int
    risk_rejections: int
    paper_protections: int
    emergency_transitions: int
    authorization_protections: int

    @property
    def rejection_rate(self) -> float | None:
        eligible = self.not_rejected + self.rejected
        return self.rejected / eligible if eligible else None


def read_order_totals(database: Path, environment: str, session_id: str) -> OrderTotals | None:
    """A bounded point lookup. A busy, absent, or older database has no observation."""
    try:
        uri = database.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.05)) as db:
            row = db.execute(_READ, {"environment": environment, "session": session_id}).fetchone()
            if row is not None and all(type(value) is int and value >= 0 for value in row):
                return OrderTotals(*row)
    except (OSError, sqlite3.Error):
        return None
    return None


def read_postgres_order_totals(engine: Engine, environment: str, session_id: str) -> OrderTotals | None:
    """Read the committed projection without using the execution ownership connection."""
    try:
        with engine.begin() as db:
            db.exec_driver_sql("SET LOCAL statement_timeout = '250ms'")
            row = db.execute(text(_READ), {"environment": environment, "session": session_id}).one_or_none()
            if row is not None and all(type(value) is int and value >= 0 for value in row):
                return OrderTotals(*row)
    except SQLAlchemyError:
        pass
    return None
