"""Common declarative registry for all Alembic-managed tables."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared migration metadata."""
