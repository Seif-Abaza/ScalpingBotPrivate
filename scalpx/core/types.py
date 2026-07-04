"""Core type definitions for the SCALPX framework."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Optional


class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"
    STOP_MARKET = "stop_market"
    TAKE_PROFIT = "take_profit"
    TAKE_PROFIT_MARKET = "take_profit_market"
    TRAILING_STOP = "trailing_stop"


class OrderStatus(str, Enum):
    PENDING = "pending"
    OPEN = "open"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


class PositionSide(str, Enum):
    LONG = "long"
    SHORT = "short"
    BOTH = "both"


class PositionMode(str, Enum):
    ONE_WAY = "one_way"
    HEDGE = "hedge"


class MarginMode(str, Enum):
    ISOLATED = "isolated"
    CROSS = "cross"


class TimeInForce(str, Enum):
    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"
    POST_ONLY = "PO"


@dataclass
class OHLCV:
    symbol: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    timeframe: str = "1m"

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "timestamp": self.timestamp.isoformat(),
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
            "timeframe": self.timeframe,
        }


@dataclass
class Ticker:
    symbol: str
    timestamp: datetime
    bid: float
    ask: float
    last: float
    volume_24h: float = 0.0
    high_24h: float = 0.0
    low_24h: float = 0.0
    change_24h: float = 0.0

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2

    @property
    def spread(self) -> float:
        return self.ask - self.bid

    @property
    def spread_percent(self) -> float:
        return (self.spread / self.mid * 100) if self.mid > 0 else 0.0


@dataclass
class Trade:
    id: str
    symbol: str
    timestamp: datetime
    price: float
    amount: float
    side: OrderSide
    fee: float = 0.0
    fee_currency: str = "USDT"


@dataclass
class Balance:
    currency: str
    total: float
    available: float
    locked: float = 0.0


@dataclass
class Signal:
    symbol: str
    side: OrderSide
    strength: float = 1.0
    strategy: str = ""
    reason: str = ""
    reason_code: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    price: float = 0.0
    order_type: OrderType = OrderType.LIMIT
    amount: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None


@dataclass
class OrderRequest:
    symbol: str
    side: OrderSide
    order_type: OrderType
    amount: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    time_in_force: TimeInForce = TimeInForce.GTC
    reduce_only: bool = False
    close_on_trigger: bool = False
    post_only: bool = False
    client_order_id: str = field(default_factory=lambda: f"scalpx_{uuid.uuid4().hex[:12]}")
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    trailing_stop_callback: Optional[float] = None
    leverage: Optional[int] = None
    margin_mode: Optional[MarginMode] = None
    reason: str = ""
    reason_code: str = ""
    strategy: str = ""


@dataclass
class Order:
    id: str
    client_order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    status: OrderStatus
    amount: float
    filled: float = 0.0
    remaining: float = 0.0
    price: Optional[float] = None
    average_price: Optional[float] = None
    stop_price: Optional[float] = None
    time_in_force: TimeInForce = TimeInForce.GTC
    reduce_only: bool = False
    fee: float = 0.0
    fee_currency: str = "USDT"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    strategy: str = ""
    reason: str = ""
    reason_code: str = ""
    leverage: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Position:
    symbol: str
    side: PositionSide
    size: float
    entry_price: float
    mark_price: float = 0.0
    liquidation_price: float = 0.0
    leverage: int = 1
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    margin_mode: MarginMode = MarginMode.ISOLATED
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    strategy: str = ""
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    trailing_stop_active: bool = False
    trailing_stop_callback: Optional[float] = None
    breakeven_active: bool = False
    partial_tp_levels_hit: list[int] = field(default_factory=list)

    @property
    def notional_value(self) -> float:
        return abs(self.size * self.mark_price)

    @property
    def pnl_percent(self) -> float:
        if self.entry_price == 0:
            return 0.0
        if self.side == PositionSide.LONG:
            return ((self.mark_price - self.entry_price) / self.entry_price) * 100
        else:
            return ((self.entry_price - self.mark_price) / self.entry_price) * 100