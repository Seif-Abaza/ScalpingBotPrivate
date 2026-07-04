"""Repository pattern for clean data access."""

from __future__ import annotations

import logging
from datetime import datetime, date
from typing import Optional

from sqlalchemy.orm import Session

from scalpx.database.models import Trade, Position, Order, Signal, DailyPnl, BotState, BacktestResult

log = logging.getLogger("scalpx.repository")


class TradeRepository:
    """Data access for trades."""

    def __init__(self, db: Session):
        self.db = db

    def create(self, **kwargs) -> Trade:
        trade = Trade(**kwargs)
        self.db.add(trade)
        self.db.commit()
        self.db.refresh(trade)
        return trade

    def get(self, trade_id: int) -> Optional[Trade]:
        return self.db.query(Trade).filter_by(id=trade_id).first()

    def get_open(self, symbol: str = None) -> list[Trade]:
        q = self.db.query(Trade).filter_by(status="open")
        if symbol:
            q = q.filter_by(symbol=symbol)
        return q.all()

    def get_recent(self, limit: int = 100) -> list[Trade]:
        return self.db.query(Trade).order_by(Trade.id.desc()).limit(limit).all()

    def close(self, trade_id: int, exit_price: float, pnl: float, pnl_pct: float, fees: float = 0.0):
        trade = self.get(trade_id)
        if trade:
            trade.exit_price = exit_price
            trade.pnl = pnl
            trade.pnl_pct = pnl_pct
            trade.fees = fees
            trade.status = "closed"
            trade.closed_at = datetime.utcnow()
            self.db.commit()

    def count_today(self) -> int:
        today = date.today()
        return self.db.query(Trade).filter(
            Trade.opened_at >= datetime(today.year, today.month, today.day)
        ).count()


class OrderRepository:
    """Data access for orders."""

    def __init__(self, db: Session):
        self.db = db

    def create(self, **kwargs) -> Order:
        order = Order(**kwargs)
        self.db.add(order)
        self.db.commit()
        self.db.refresh(order)
        return order

    def get_by_exchange_id(self, order_id: str) -> Optional[Order]:
        return self.db.query(Order).filter_by(order_id=order_id).first()

    def update_status(self, order_id: str, status: str, filled: float = None, average: float = None):
        order = self.get_by_exchange_id(order_id)
        if order:
            order.status = status
            if filled is not None:
                order.filled = filled
            if average is not None:
                order.average_price = average
            order.updated_at = datetime.utcnow()
            self.db.commit()

    def get_open_orders(self, symbol: str = None) -> list[Order]:
        q = self.db.query(Order).filter(Order.status.in_(["pending", "open", "partial"]))
        if symbol:
            q = q.filter_by(symbol=symbol)
        return q.all()


class PositionRepository:
    """Data access for positions."""

    def __init__(self, db: Session):
        self.db = db

    def create(self, **kwargs) -> Position:
        pos = Position(**kwargs)
        self.db.add(pos)
        self.db.commit()
        self.db.refresh(pos)
        return pos

    def get(self, position_id: int) -> Optional[Position]:
        return self.db.query(Position).filter_by(id=position_id).first()

    def get_by_trade(self, trade_id: int) -> Optional[Position]:
        return self.db.query(Position).filter_by(trade_id=trade_id).first()

    def get_open(self, symbol: str = None) -> list[Position]:
        q = self.db.query(Position).join(Trade).filter(Trade.status == "open")
        if symbol:
            q = q.filter(Position.symbol == symbol)
        return q.all()

    def update_price(self, position_id: int, current_price: float, unrealized_pnl: float,
                     highest: float = None, lowest: float = None):
        pos = self.get(position_id)
        if pos:
            pos.current_price = current_price
            pos.unrealized_pnl = unrealized_pnl
            if highest is not None:
                pos.highest_price = highest
            if lowest is not None:
                pos.lowest_price = lowest
            pos.updated_at = datetime.utcnow()
            self.db.commit()

    def delete(self, position_id: int):
        pos = self.get(position_id)
        if pos:
            self.db.delete(pos)
            self.db.commit()


class SignalRepository:
    """Data access for strategy signals."""

    def __init__(self, db: Session):
        self.db = db

    def log(self, symbol: str, strategy: str, direction: str, confidence: int,
            reason: str = "", metadata: dict = None) -> Signal:
        import json
        sig = Signal(
            symbol=symbol,
            strategy=strategy,
            direction=direction,
            confidence=confidence,
            reason=reason,
            metadata_json=json.dumps(metadata) if metadata else None,
        )
        self.db.add(sig)
        self.db.commit()
        self.db.refresh(sig)
        return sig

    def get_recent(self, symbol: str = None, limit: int = 50) -> list[Signal]:
        q = self.db.query(Signal)
        if symbol:
            q = q.filter_by(symbol=symbol)
        return q.order_by(Signal.id.desc()).limit(limit).all()
