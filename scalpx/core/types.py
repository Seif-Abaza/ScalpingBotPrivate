"""Core type definitions used across the framework."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
import time


class Direction(str, Enum):
    """Trade direction."""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class OrderSide(str, Enum):
    """Order side."""
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    """Order type."""
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"
    POST_ONLY = "post_only"
    IOC = "ioc"
    FOK = "fok"
    CLOSE_ON_TRIGGER = "close_on_trigger"


class OrderStatus(str, Enum):
    """Order lifecycle status."""
    PENDING = "pending"
    SUBMITTED = "submitted"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"
    ERROR = "error"


class PositionSide(str, Enum):
    """Position side (for hedge mode)."""
    LONG = "long"
    SHORT = "short"
    BOTH = "both"


class MarginMode(str, Enum):
    """Margin mode."""
    ISOLATED = "isolated"
    CROSS = "cross"


class PositionMode(str, Enum):
    """Position mode."""
    ONE_WAY = "one_way"
    HEDGE = "hedge"


@dataclass
class SignalResult:
    """Structured signal output from strategies."""
    direction: Direction
    confidence: int  # 0-100
    reason: str
    strategy_name: str
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    @property
    def is_actionable(self) -> bool:
        """Signal is strong enough to act on."""
        return self.direction != Direction.HOLD and self.confidence >= 50

    def to_dict(self) -> dict[str, Any]:
        return {
            "direction": self.direction.value,
            "confidence": self.confidence,
            "reason": self.reason,
            "strategy": self.strategy_name,
            "metadata": self.metadata,
            "timestamp": self.timestamp,
        }

    @staticmethod
    def hold(strategy_name: str, reason: str = "No signal") -> SignalResult:
        return SignalResult(Direction.HOLD, 0, reason, strategy_name)


@dataclass
class OrderRequest:
    """Request to create an order."""
    symbol: str
    side: OrderSide
    order_type: OrderType
    amount: float
    price: float | None = None
    stop_price: float | None = None
    take_profit: float | None = None
    stop_loss: float | None = None
    trailing_stop: float | None = None
    reduce_only: bool = False
    close_on_trigger: bool = False
    time_in_force: str = "GTC"
    post_only: bool = False
    client_order_id: str = ""
    leverage: int | None = None
    margin_mode: MarginMode | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class OrderResult:
    """Result from order execution."""
    order_id: str
    client_order_id: str = ""
    symbol: str = ""
    side: str = ""
    order_type: str = ""
    status: OrderStatus = OrderStatus.SUBMITTED
    price: float = 0.0
    average: float = 0.0
    amount: float = 0.0
    filled: float = 0.0
    remaining: float = 0.0
    cost: float = 0.0
    fee: float = 0.0
    fee_currency: str = ""
    timestamp: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class PositionInfo:
    """Current position information."""
    symbol: str
    side: PositionSide
    size: float
    entry_price: float
    mark_price: float = 0.0
    liquidation_price: float = 0.0
    unrealized_pnl: float = 0.0
    leverage: int = 1
    margin_mode: MarginMode = MarginMode.CROSS
    stop_loss: float | None = None
    take_profit: float | None = None
    trailing_stop: float | None = None
    opened_at: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BalanceInfo:
    """Account balance information."""
    free: float = 0.0
    used: float = 0.0
    total: float = 0.0
    currency: str = "USDT"
    unrealized_pnl: float = 0.0


@dataclass
class TickerInfo:
    """Ticker data."""
    symbol: str
    last: float = 0.0
    bid: float = 0.0
    ask: float = 0.0
    high: float = 0.0
    low: float = 0.0
    volume: float = 0.0
    quote_volume: float = 0.0
    change_pct: float = 0.0
    timestamp: float = 0.0
