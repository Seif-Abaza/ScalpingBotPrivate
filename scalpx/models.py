"""SQLAlchemy ORM models for all persistent data."""

import json
from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    Float,
    String,
    Boolean,
    DateTime,
    Date,
    Text,
    ForeignKey,
)
from sqlalchemy.orm import relationship
from scalpx.database import Base


class Trade(Base):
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
    strategy = Column(String(60), nullable=True)
    trading_mode = Column(String(10), default="spot")
    status = Column(String(15), default="open", index=True)
    order_id = Column(String(80), nullable=True)
    fees = Column(Float, default=0.0)
    entry_info_json = Column(Text, nullable=True)
    opened_at = Column(DateTime, default=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    position = relationship("Position", back_populates="trade", uselist=False)

    def to_dict(self):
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
            "strategy": self.strategy,
            "trading_mode": self.trading_mode,
            "status": self.status,
            "order_id": self.order_id,
            "fees": self.fees,
            "opened_at": str(self.opened_at) if self.opened_at else None,
            "closed_at": str(self.closed_at) if self.closed_at else None,
        }
        if self.entry_info_json:
            try:
                d["entry_info"] = json.loads(self.entry_info_json)
            except (json.JSONDecodeError, TypeError):
                d["entry_info"] = None
        return d


class TradeLog(Base):
    """Event-by-event trade log with full indicator snapshots."""

    __tablename__ = "trade_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_id = Column(Integer, ForeignKey("trades.id"), nullable=False, index=True)
    event_type = Column(
        String(30), nullable=False, index=True
    )  # entry, exit, stop_loss, take_profit, trailing_stop
    symbol = Column(String(30), nullable=False, index=True)
    side = Column(String(10), nullable=True)
    price = Column(Float, nullable=False)
    size = Column(Float, nullable=True)
    pnl = Column(Float, nullable=True)
    pnl_pct = Column(Float, nullable=True)
    strategy = Column(String(60), nullable=True)
    indicator_snapshot_json = Column(
        Text, nullable=True
    )  # Full indicator state at event time
    metadata_json = Column(Text, nullable=True)  # Additional event-specific data
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    def to_dict(self):
        d = {
            "id": self.id,
            "trade_id": self.trade_id,
            "event_type": self.event_type,
            "symbol": self.symbol,
            "side": self.side,
            "price": self.price,
            "size": self.size,
            "pnl": self.pnl,
            "pnl_pct": self.pnl_pct,
            "strategy": self.strategy,
            "created_at": str(self.created_at) if self.created_at else None,
        }
        if self.indicator_snapshot_json:
            try:
                d["indicator_snapshot"] = json.loads(self.indicator_snapshot_json)
            except (json.JSONDecodeError, TypeError):
                d["indicator_snapshot"] = None
        if self.metadata_json:
            try:
                d["metadata"] = json.loads(self.metadata_json)
            except (json.JSONDecodeError, TypeError):
                d["metadata"] = None
        return d


class Position(Base):
    __tablename__ = "positions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_id = Column(Integer, ForeignKey("trades.id"), nullable=False)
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
    entry_info_json = Column(Text, nullable=True)
    highest_price = Column(Float, nullable=True)
    lowest_price = Column(Float, nullable=True)
    opened_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    trade = relationship("Trade", back_populates="position")

    def to_dict(self):
        d = {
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
            "opened_at": str(self.opened_at) if self.opened_at else None,
        }
        if self.entry_info_json:
            try:
                d["entry_info"] = json.loads(self.entry_info_json)
            except (json.JSONDecodeError, TypeError):
                d["entry_info"] = None
        return d


class Strategy(Base):
    __tablename__ = "strategies"
    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(String(60), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    enabled = Column(Boolean, default=True)
    params_json = Column(Text, default="{}")
    buy_conditions_json = Column(Text, default="[]")
    sell_conditions_json = Column(Text, default="[]")
    is_custom = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        import json

        return {
            "id": self.strategy_id,
            "name": self.name,
            "enabled": self.enabled,
            "params": json.loads(self.params_json or "{}"),
            "buy_conditions": json.loads(self.buy_conditions_json or "[]"),
            "sell_conditions": json.loads(self.sell_conditions_json or "[]"),
            "is_custom": self.is_custom,
        }

    @staticmethod
    def from_dict(d: dict) -> "Strategy":
        import json

        return Strategy(
            strategy_id=d["id"],
            name=d.get("name", d["id"]),
            enabled=d.get("enabled", True),
            params_json=json.dumps(d.get("params", {})),
            buy_conditions_json=json.dumps(d.get("buy_conditions", [])),
            sell_conditions_json=json.dumps(d.get("sell_conditions", [])),
            is_custom=d.get("id", "").startswith("custom_"),
        )


class RiskConfig(Base):
    __tablename__ = "risk_configs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    investment_amount = Column(Float, default=100.0)
    max_risk_per_trade = Column(Float, default=1.0)
    daily_loss_limit = Column(Float, default=3.0)
    max_drawdown = Column(Float, default=10.0)
    max_open_trades = Column(Integer, default=5)
    use_trailing_stop = Column(Boolean, default=True)
    trailing_stop_pct = Column(Float, default=0.3)
    risk_reward_ratio = Column(Float, default=2.0)
    sl_atr_multiplier = Column(Float, default=1.5)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "investment_amount": self.investment_amount,
            "max_risk_per_trade": self.max_risk_per_trade,
            "daily_loss_limit": self.daily_loss_limit,
            "max_drawdown": self.max_drawdown,
            "max_open_trades": self.max_open_trades,
            "use_trailing_stop": self.use_trailing_stop,
            "trailing_stop_pct": self.trailing_stop_pct,
            "risk_reward_ratio": self.risk_reward_ratio,
            "sl_atr_multiplier": self.sl_atr_multiplier,
        }


class DailyPnl(Base):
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

    def to_dict(self):
        return {
            "date": str(self.date),
            "pnl": self.pnl,
            "pnl_pct": self.pnl_pct,
            "starting_balance": self.starting_balance,
            "ending_balance": self.ending_balance,
            "total_trades": self.total_trades,
            "wins": self.wins,
            "losses": self.losses,
        }


class BotState(Base):
    __tablename__ = "bot_states"
    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(50), unique=True, nullable=False)
    value_json = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CoinAllocation(Base):
    __tablename__ = "coin_allocations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(Date, nullable=False, index=True)
    symbol = Column(String(30), nullable=False)
    score = Column(Float, default=0.0)
    weight = Column(Float, default=0.0)
    target_amount = Column(Float, default=0.0)
    target_pct = Column(Float, default=0.0)
    volatility = Column(Float, default=0.0)
    volume = Column(Float, default=0.0)
    spread = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "date": str(self.date),
            "symbol": self.symbol,
            "score": self.score,
            "weight": self.weight,
            "target_amount": self.target_amount,
            "target_pct": self.target_pct,
            "volatility": self.volatility,
            "volume": self.volume,
            "spread": self.spread,
        }


class BacktestResult(Base):
    __tablename__ = "backtest_results"
    id = Column(Integer, primary_key=True, autoincrement=True)
    pairs_json = Column(Text, nullable=False)  # JSON list of pair strings
    strategies_json = Column(Text, nullable=False)  # JSON list of strategy IDs
    timeframe = Column(String(10), nullable=False)
    limit_candles = Column(Integer, default=500)
    total_trades = Column(Integer, default=0)
    win_rate = Column(Float, default=0.0)  # 0.0 – 100.0
    total_pnl = Column(Float, default=0.0)
    max_drawdown = Column(Float, default=0.0)  # 0.0 – 100.0
    sharpe_ratio = Column(Float, default=0.0)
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
            "skipped_pairs": json.loads(self.skipped_pairs_json or "[]"),
            "timestamp": self.created_at.isoformat() if self.created_at else None,
        }
