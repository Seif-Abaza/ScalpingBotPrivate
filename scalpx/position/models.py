"""Position data models."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PositionStatus(str, Enum):
    """Position lifecycle status."""
    OPEN = "open"
    PARTIALLY_CLOSED = "partially_closed"
    CLOSED = "closed"
    STOPPED_OUT = "stopped_out"
    TAKE_PROFIT_HIT = "take_profit_hit"
    TIMED_OUT = "timed_out"


@dataclass
class TakeProfitLevel:
    """A single take-profit level for partial exits."""
    pct: float          # Percentage of position to close at this level
    target_atr: float   # Target in ATR multiples
    price: float = 0.0  # Calculated TP price (filled by PositionManager)
    filled: bool = False
    filled_at: float = 0.0
    filled_price: float = 0.0
    filled_size: float = 0.0


@dataclass
class Position:
    """Represents an open trading position with full lifecycle tracking.

    Supports partial take-profit, trailing stops, breakeven, scaling, and timeouts.
    """
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    symbol: str = ""
    side: str = "long"  # "long" or "short"
    entry_price: float = 0.0
    current_price: float = 0.0
    size: float = 0.0
    remaining_size: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    stop_loss: float = 0.0
    take_profit: float = 0.0
    trailing_stop: float | None = None
    trailing_stop_activated: bool = False
    highest_price: float = 0.0
    lowest_price: float = float("inf")
    strategy: str = ""
    opened_at: float = field(default_factory=time.time)
    closed_at: float = 0.0
    leverage: int = 1
    margin_mode: str = "isolated"
    status: PositionStatus = PositionStatus.OPEN
    fees: float = 0.0

    # Partial take-profit levels
    tp_levels: list[TakeProfitLevel] = field(default_factory=list)

    # Scaling
    scale_entries: list[dict[str, Any]] = field(default_factory=list)
    max_scale_ins: int = 0

    # Breakeven
    breakeven_activated: bool = False

    # Metadata
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.remaining_size == 0:
            self.remaining_size = self.size
        if self.highest_price == 0:
            self.highest_price = self.entry_price
        if self.lowest_price == float("inf"):
            self.lowest_price = self.entry_price

    @property
    def is_open(self) -> bool:
        return self.status in (PositionStatus.OPEN, PositionStatus.PARTIALLY_CLOSED)

    @property
    def is_long(self) -> bool:
        return self.side == "long"

    @property
    def is_short(self) -> bool:
        return self.side == "short"

    @property
    def pnl_pct(self) -> float:
        """Unrealized PnL as percentage of entry."""
        if self.entry_price <= 0:
            return 0.0
        if self.is_long:
            return (self.current_price - self.entry_price) / self.entry_price * 100
        return (self.entry_price - self.current_price) / self.entry_price * 100

    @property
    def duration_seconds(self) -> float:
        """How long the position has been open."""
        end = self.closed_at if self.closed_at > 0 else time.time()
        return end - self.opened_at

    @property
    def notional_value(self) -> float:
        """Notional value of the position."""
        return self.remaining_size * self.current_price

    def update_price(self, price: float) -> None:
        """Update current price and recalculate PnL."""
        self.current_price = price
        self.highest_price = max(self.highest_price, price)
        self.lowest_price = min(self.lowest_price, price)

        if self.is_long:
            self.unrealized_pnl = (price - self.entry_price) * self.remaining_size
        else:
            self.unrealized_pnl = (self.entry_price - price) * self.remaining_size

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "symbol": self.symbol,
            "side": self.side,
            "entry_price": self.entry_price,
            "current_price": self.current_price,
            "size": self.size,
            "remaining_size": self.remaining_size,
            "unrealized_pnl": self.unrealized_pnl,
            "realized_pnl": self.realized_pnl,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "trailing_stop": self.trailing_stop,
            "pnl_pct": self.pnl_pct,
            "leverage": self.leverage,
            "strategy": self.strategy,
            "status": self.status.value,
            "opened_at": self.opened_at,
            "duration_seconds": self.duration_seconds,
            "breakeven_activated": self.breakeven_activated,
            "fees": self.fees,
        }
