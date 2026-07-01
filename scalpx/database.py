"""SQLAlchemy engine, session factory, and initialization helpers."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase, Session
from config import DATABASE_URL
import logging

log = logging.getLogger("scalpx.db")

engine = create_engine(DATABASE_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def init_db():
    from scalpx.models import (
        Trade, Position, Strategy, RiskConfig,
        DailyPnl, BotState, CoinAllocation, BacktestResult,
    )
    Base.metadata.create_all(bind=engine)
    log.info("Database tables created at %s", DATABASE_URL)

def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
