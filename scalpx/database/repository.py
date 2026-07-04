"""Database repository using SQLAlchemy."""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from scalpx.database.models import Base, OrderModel, TradeModel, SignalModel, PerformanceModel
from scalpx.core.types import Order

logger = logging.getLogger("scalpx.database")


class DatabaseRepository:
    """Repository pattern for database operations."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.url = config.get("url", "sqlite:///data/scalpx.db")

        if self.url.startswith("${"):
            import os
            env_key = self.url.strip("${} ")
            self.url = os.environ.get(env_key, "sqlite:///data/scalpx.db")

        self._engine = None
        self._session_factory = None

    async def initialize(self) -> None:
        """Create engine and tables."""
        import os
        # Ensure directory exists for sqlite
        if self.url.startswith("sqlite:///"):
            db_path = self.url.replace("sqlite:///", "")
            db_dir = os.path.dirname(db_path)
            if db_dir:
                os.makedirs(db_dir, exist_ok=True)

        self._engine = create_engine(
            self.url,
            echo=self.config.get("echo", False),
            pool_size=self.config.get("pool_size", 5),
        )
        Base.metadata.create_all(self._engine)
        self._session_factory = sessionmaker(bind=self._engine)
        logger.info("Database initialized: %s", self.url)

    async def close(self) -> None:
        if self._engine:
            self._engine.dispose()

    def _get_session(self) -> Session:
        return self._session_factory()

    async def save_order(self, order: Order) -> None:
        try:
            with self._get_session() as session:
                model = OrderModel(
                    order_id=order.id,
                    client_order_id=order.client_order_id,
                    symbol=order.symbol,
                    side=order.side.value if order.side else "",
                    order_type=order.order_type.value if order.order_type else "",
                    status=order.status.value if order.status else "",
                    amount=order.amount,
                    filled=order.filled,
                    price=order.price,
                    average_price=order.average_price,
                    stop_price=order.stop_price,
                    fee=order.fee,
                    strategy=order.strategy,
                    reason=order.reason,
                    reason_code=order.reason_code,
                    leverage=order.leverage,
                )
                session.merge(model)
                session.commit()
        except Exception as e:
            logger.error("Failed to save order: %s", e)

    async def save_trade(
        self, trade_id: str, order_id: str, symbol: str, side: str,
        price: float, amount: float, fee: float, pnl: float,
        strategy: str, reason_code: str,
    ) -> None:
        try:
            with self._get_session() as session:
                model = TradeModel(
                    trade_id=trade_id,
                    order_id=order_id,
                    symbol=symbol,
                    side=side,
                    price=price,
                    amount=amount,
                    fee=fee,
                    pnl=pnl,
                    strategy=strategy,
                    reason_code=reason_code,
                )
                session.add(model)
                session.commit()
        except Exception as e:
            logger.error("Failed to save trade: %s", e)

    async def save_signal(
        self, symbol: str, side: str, strength: float,
        strategy: str, reason: str, reason_code: str,
        price: float, executed: bool = False,
    ) -> None:
        try:
            with self._get_session() as session:
                model = SignalModel(
                    symbol=symbol, side=side, strength=strength,
                    strategy=strategy, reason=reason, reason_code=reason_code,
                    price=price, executed=executed,
                )
                session.add(model)
                session.commit()
        except Exception as e:
            logger.error("Failed to save signal: %s", e)

    async def get_trades(
        self, symbol: Optional[str] = None, strategy: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict]:
        with self._get_session() as session:
            query = session.query(TradeModel)
            if symbol:
                query = query.filter(TradeModel.symbol == symbol)
            if strategy:
                query = query.filter(TradeModel.strategy == strategy)
            trades = query.order_by(TradeModel.created_at.desc()).limit(limit).all()
            return [
                {
                    "trade_id": t.trade_id, "symbol": t.symbol,
                    "side": t.side, "price": t.price, "amount": t.amount,
                    "pnl": t.pnl, "strategy": t.strategy,
                    "reason_code": t.reason_code,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in trades
            ]

    async def get_performance_summary(self, days: int = 30) -> dict:
        with self._get_session() as session:
            cutoff = datetime.now(timezone.utc) - timedelta(days=days)
            trades = session.query(TradeModel).filter(
                TradeModel.created_at >= cutoff
            ).all()

            total_pnl = sum(t.pnl for t in trades)
            wins = len([t for t in trades if t.pnl > 0])
            total = len(trades)

            return {
                "period_days": days,
                "total_trades": total,
                "total_pnl": total_pnl,
                "win_rate": (wins / total * 100) if total > 0 else 0,
                "avg_pnl": total_pnl / total if total > 0 else 0,
            }