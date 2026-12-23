"""SQLAlchemy engine and session management for SQLite persistence."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """Base class for ORM models."""


def _build_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, future=True)


engine = _build_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def init_db() -> None:
    """Create database tables if they do not exist and ensure optional columns exist."""
    from app.database import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    if engine.url.drivername.startswith("sqlite"):
        with engine.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(email_analyses)"))}
            if "extra_json" not in cols:
                conn.execute(text("ALTER TABLE email_analyses ADD COLUMN extra_json TEXT"))


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and always close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
