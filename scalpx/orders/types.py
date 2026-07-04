"""Order data types — enums and dataclasses for order lifecycle."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class OrderType(str, Enum):
    """Supported order types."""
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"
    POST_ONLY = "post_only"
    IOC = "ioc"
    FOK = "fok"


class OrderSide(str, Enum):
    """Order side."""
    BUY = "buy"
    SELL = "sell"


class OrderStatus(str, Enum):
    """Order lifecycle status."""
    PENDING = "pending"
    OPEN = "open"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


@dataclass
class OrderRequest:
    """Request to create an order.

    Used as the standard input to OrderManager.create_order().
    """
    symbol: str
    side: OrderSide
    order_type: OrderType
    size: float
    price: float | None = None
    stop_price: float | None = None
    take_profit: float | None = None
    stop_loss: float | None = None
    trailing_stop: float | None = None
    reduce_only: bool = False
    close_on_trigger: bool = False
    time_in_force: str = "GTC"
    client_order_id: str | None = None
    leverage: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class OrderResult:
    """Result from order execution.

    Standardized output from exchange adapters and OrderManager.
    """
    order_id: str
    symbol: str = ""
    side: str = ""
    order_type: str = ""
    size: float = 0.0
    price: float = 0.0
    filled_size: float = 0.0
    average_price: float = 0.0
    status: OrderStatus = OrderStatus.OPEN
    fees: float = 0.0
    fee_currency: str = ""
    timestamp: float = 0.0
    client_order_id: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def is_complete(self) -> bool:
        """Whether the order is in a terminal state."""
        return self.status in (
            OrderStatus.FILLED,
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
            OrderStatus.EXPIRED,
        )

    @property
    def is_filled(self) -> bool:
        """Whether the order is fully filled."""
        return self.status == OrderStatus.FILLED

    @property
    def remaining(self) -> float:
        """Remaining unfilled size."""
        return max(0.0, self.size - self.filled_size)

    def to_dict(self) -> dict[str, Any]:
        return {
            "order_id": self.order_id,
            "symbol": self.symbol,
            "side": self.side,
            "order_type": self.order_type,
            "size": self.size,
            "price": self.price,
            "filled_size": self.filled_size,
            "average_price": self.average_price,
            "status": self.status.value,
            "fees": self.fees,
            "timestamp": self.timestamp,
        }
