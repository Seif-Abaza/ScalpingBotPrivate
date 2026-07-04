"""SQLAlchemy ORM models for all persistent data."""

from __future__ import annotations

import json
from datetime import datetime, date
from typing import Optional

from sqlalchemy import (
    Column, Integer, Float, String, Boolean, DateTime, Date, Text,
    ForeignKey, Index,
)
from sqlalchemy.orm import relationship

from scalpx.database.engine import Base


class Trade(Base):
    """Completed or open trade record."""
    __tablename__ = "trades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    exchange = Column(String(20), nullable=False)
    symbol = Column(String(30), nullable=False, index=True)
    side = Column(String(10), nullable=False)
    entry_price = Column(Float, nullable=False)
    exit_price = Column(Float, nullable=True)
    size = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    pnl = Column(Float, default=0.0)
    pnl_pct = Column(Float, default=0.0)
    fees = Column(Float, default=0.0)
    strategy = Column(String(60), nullable=True)
    trading_mode = Column(String(10), default="spot")
    status = Column(String(15), default="open", index=True)
    order_id = Column(String(80), nullable=True)
    entry_info_json = Column(Text, nullable=True)
    opened_at = Column(DateTime, default=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)

    positions = relationship("Position", back_populates="trade", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="trade", cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        d = {
            "id": self.id,
            "exchange": self.exchange,
            "symbol": self.symbol,
            "side": self.side,
            "entry_price": self.entry_price,
            "exit_price": self.exit_price,
            "size": self.size,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "pnl": self.pnl,
            "pnl_pct": self.pnl_pct,
            "fees": self.fees,
            "strategy": self.strategy,
            "trading_mode": self.trading_mode,
            "status": self.status,
            "order_id": self.order_id,
            "opened_at": str(self.opened_at) if self.opened_at else None,
            "closed_at": str(self.closed_at) if self.closed_at else None,
        }
        if self.entry_info_json:
            try:
                d["entry_info"] = json.loads(self.entry_info_json)
            except (json.JSONDecodeError, TypeError):
                d["entry_info"] = None
        return d


class Position(Base):
    """Position snapshot linked to a trade."""
    __tablename__ = "positions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_id = Column(Integer, ForeignKey("trades.id"), nullable=False, index=True)
    exchange = Column(String(20), nullable=False)
    symbol = Column(String(30), nullable=False)
    side = Column(String(10), nullable=False)
    entry_price = Column(Float, nullable=False)
    current_price = Column(Float, nullable=True)
    size = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=False)
    take_profit = Column(Float, nullable=False)
    unrealized_pnl = Column(Float, default=0.0)
    strategy = Column(String(60), nullable=True)
    trailing_activated = Column(Boolean, default=False)
    highest_price = Column(Float, nullable=True)
    lowest_price = Column(Float, nullable=True)
    leverage = Column(Integer, default=1)
    margin_mode = Column(String(10), default="isolated")
    opened_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    trade = relationship("Trade", back_populates="positions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trade_id": self.trade_id,
            "exchange": self.exchange,
            "symbol": self.symbol,
            "side": self.side,
            "entry_price": self.entry_price,
            "current_price": self.current_price,
            "size": self.size,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "unrealized_pnl": self.unrealized_pnl,
            "strategy": self.strategy,
            "trailing_activated": self.trailing_activated,
            "highest_price": self.highest_price,
            "lowest_price": self.lowest_price,
            "leverage": self.leverage,
            "margin_mode": self.margin_mode,
            "opened_at": str(self.opened_at) if self.opened_at else None,
        }


class Order(Base):
    """Order record."""
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_id = Column(Integer, ForeignKey("trades.id"), nullable=True, index=True)
    exchange = Column(String(20), nullable=False)
    order_id = Column(String(80), nullable=False, unique=True, index=True)
    symbol = Column(String(30), nullable=False, index=True)
    side = Column(String(10), nullable=False)
    order_type = Column(String(20), nullable=False)
    price = Column(Float, nullable=True)
    amount = Column(Float, nullable=False)
    filled = Column(Float, default=0.0)
    average_price = Column(Float, nullable=True)
    status = Column(String(20), default="pending", index=True)
    fee = Column(Float, default=0.0)
    fee_currency = Column(String(10), default="")
    reduce_only = Column(Boolean, default=False)
    raw_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    trade = relationship("Trade", back_populates="orders")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trade_id": self.trade_id,
            "exchange": self.exchange,
            "order_id": self.order_id,
            "symbol": self.symbol,
            "side": self.side,
            "order_type": self.order_type,
            "price": self.price,
            "amount": self.amount,
            "filled": self.filled,
            "average_price": self.average_price,
            "status": self.status,
            "fee": self.fee,
            "reduce_only": self.reduce_only,
            "created_at": str(self.created_at) if self.created_at else None,
        }


class Signal(Base):
    """Strategy signal log."""
    __tablename__ = "signals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(30), nullable=False, index=True)
    strategy = Column(String(60), nullable=False)
    direction = Column(String(10), nullable=False)
    confidence = Column(Integer, default=0)
    reason = Column(Text, nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    def to_dict(self) -> dict:
        d = {
            "id": self.id,
            "symbol": self.symbol,
            "strategy": self.strategy,
            "direction": self.direction,
            "confidence": self.confidence,
            "reason": self.reason,
            "created_at": str(self.created_at) if self.created_at else None,
        }
        if self.metadata_json:
            try:
                d["metadata"] = json.loads(self.metadata_json)
            except (json.JSONDecodeError, TypeError):
                d["metadata"] = None
        return d


class DailyPnl(Base):
    """Daily PnL summary."""
    __tablename__ = "daily_pnl"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(Date, unique=True, nullable=False, index=True)
    starting_balance = Column(Float, nullable=False)
    ending_balance = Column(Float, nullable=False)
    pnl = Column(Float, default=0.0)
    pnl_pct = Column(Float, default=0.0)
    total_trades = Column(Integer, default=0)
    wins = Column(Integer, default=0)
    losses = Column(Integer, default=0)
    best_trade = Column(Float, default=0.0)
    worst_trade = Column(Float, default=0.0)
    exchange = Column(String(20), nullable=True)

    def to_dict(self) -> dict:
        return {
            "date": str(self.date),
            "starting_balance": self.starting_balance,
            "ending_balance": self.ending_balance,
            "pnl": self.pnl,
            "pnl_pct": self.pnl_pct,
            "total_trades": self.total_trades,
            "wins": self.wins,
            "losses": self.losses,
            "best_trade": self.best_trade,
            "worst_trade": self.worst_trade,
        }


class BotState(Base):
    """Key-value store for bot state persistence."""
    __tablename__ = "bot_states"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(50), unique=True, nullable=False)
    value_json = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class BacktestResult(Base):
    """Backtest run result."""
    __tablename__ = "backtest_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pairs_json = Column(Text, nullable=False)
    strategies_json = Column(Text, nullable=False)
    timeframe = Column(String(10), nullable=False)
    limit_candles = Column(Integer, default=500)
    total_trades = Column(Integer, default=0)
    win_rate = Column(Float, default=0.0)
    total_pnl = Column(Float, default=0.0)
    max_drawdown = Column(Float, default=0.0)
    sharpe_ratio = Column(Float, default=0.0)
    sortino_ratio = Column(Float, default=0.0)
    profit_factor = Column(Float, default=0.0)
    expectancy = Column(Float, default=0.0)
    skipped_pairs_json = Column(Text, default="[]")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "pairs": json.loads(self.pairs_json),
            "strategies": json.loads(self.strategies_json),
            "timeframe": self.timeframe,
            "total_trades": self.total_trades,
            "win_rate": self.win_rate,
            "total_pnl": self.total_pnl,
            "max_drawdown": self.max_drawdown,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "profit_factor": self.profit_factor,
            "expectancy": self.expectancy,
            "skipped_pairs": json.loads(self.skipped_pairs_json or "[]"),
            "timestamp": self.created_at.isoformat() if self.created_at else None,
        }
