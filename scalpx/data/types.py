"""Market data types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class OHLCV:
    """Single candlestick bar."""
    timestamp: float
    open: float
    high: float
    low: float
    close: float
    volume: float

    @property
    def is_bullish(self) -> bool:
        return self.close > self.open

    @property
    def is_bearish(self) -> bool:
        return self.close < self.open

    @property
    def body_size(self) -> float:
        return abs(self.close - self.open)

    @property
    def range_size(self) -> float:
        return self.high - self.low

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
        }


@dataclass
class Ticker:
    """Ticker snapshot."""
    symbol: str
    last: float = 0.0
    bid: float = 0.0
    ask: float = 0.0
    volume: float = 0.0
    quote_volume: float = 0.0
    change_pct: float = 0.0
    high: float = 0.0
    low: float = 0.0
    timestamp: float = 0.0

    @property
    def spread(self) -> float:
        """Bid-ask spread."""
        if self.bid > 0 and self.ask > 0:
            return self.ask - self.bid
        return 0.0

    @property
    def spread_pct(self) -> float:
        """Spread as percentage of mid-price."""
        mid = (self.bid + self.ask) / 2
        if mid > 0:
            return self.spread / mid * 100
        return 0.0

    @property
    def mid_price(self) -> float:
        if self.bid > 0 and self.ask > 0:
            return (self.bid + self.ask) / 2
        return self.last

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "last": self.last,
            "bid": self.bid,
            "ask": self.ask,
            "volume": self.volume,
            "quote_volume": self.quote_volume,
            "change_pct": self.change_pct,
            "spread": self.spread,
            "timestamp": self.timestamp,
        }


@dataclass
class OrderBookLevel:
    """Single price level in the order book."""
    price: float
    size: float

    @property
    def notional(self) -> float:
        return self.price * self.size

    def to_dict(self) -> dict[str, float]:
        return {"price": self.price, "size": self.size}


@dataclass
class OrderBook:
    """Full order book snapshot."""
    symbol: str
    bids: list[OrderBookLevel] = field(default_factory=list)
    asks: list[OrderBookLevel] = field(default_factory=list)
    timestamp: float = 0.0

    @property
    def best_bid(self) -> float:
        return self.bids[0].price if self.bids else 0.0

    @property
    def best_ask(self) -> float:
        return self.asks[0].price if self.asks else 0.0

    @property
    def mid_price(self) -> float:
        if self.best_bid > 0 and self.best_ask > 0:
            return (self.best_bid + self.best_ask) / 2
        return 0.0

    @property
    def spread(self) -> float:
        if self.best_bid > 0 and self.best_ask > 0:
            return self.best_ask - self.best_bid
        return 0.0

    @property
    def bid_depth(self) -> float:
        """Total bid volume."""
        return sum(l.size for l in self.bids)

    @property
    def ask_depth(self) -> float:
        """Total ask volume."""
        return sum(l.size for l in self.asks)

    @property
    def imbalance(self) -> float:
        """Order book imbalance: positive = more bids, negative = more asks."""
        total = self.bid_depth + self.ask_depth
        if total <= 0:
            return 0.0
        return (self.bid_depth - self.ask_depth) / total

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "best_bid": self.best_bid,
            "best_ask": self.best_ask,
            "mid_price": self.mid_price,
            "spread": self.spread,
            "bid_depth": self.bid_depth,
            "ask_depth": self.ask_depth,
            "imbalance": self.imbalance,
            "timestamp": self.timestamp,
        }
