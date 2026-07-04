"""SQLAlchemy engine, session factory, and initialization."""

from __future__ import annotations

import logging
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase, Session

log = logging.getLogger("scalpx.database")

_engine = None
_SessionLocal = None


class Base(DeclarativeBase):
    """Base class for all ORM models."""
    pass


def get_engine(url: str = "sqlite:///scalpx.db"):
    """Get or create the SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = create_engine(url, echo=False, future=True)
        log.info("Database engine created: %s", url)
    return _engine


def get_session() -> sessionmaker:
    """Get the session factory."""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _SessionLocal


def init_db(url: str = "sqlite:///scalpx.db"):
    """Initialize database and create all tables."""
    engine = get_engine(url)
    # Import all models to register them
    from scalpx.database.models import Trade, Position, Order, Signal, DailyPnl, BotState, BacktestResult
    Base.metadata.create_all(bind=engine)
    log.info("Database tables created")


def get_db() -> Generator[Session, None, None]:
    """Dependency injection for database sessions."""
    session_factory = get_session()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
