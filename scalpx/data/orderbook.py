"""Order book management — aggregation, depth analysis, and updates."""

from __future__ import annotations

import logging
import time
from typing import Any

from scalpx.data.types import OrderBook, OrderBookLevel

log = logging.getLogger("scalpx.data.orderbook")


class OrderBookManager:
    """Manages order book snapshots and provides analysis utilities.

    Maintains in-memory order books for multiple symbols and offers
    methods for depth analysis, spread monitoring, and liquidity checks.
    """

    def __init__(self, max_depth: int = 20):
        self._max_depth = max_depth
        self._books: dict[str, OrderBook] = {}
        self._update_count: dict[str, int] = {}

    def update(self, symbol: str, bids: list[list[float]], asks: list[list[float]], timestamp: float | None = None) -> OrderBook:
        """Update order book with new bid/ask data.

        Args:
            symbol: Trading pair
            bids: List of [price, size] pairs
            asks: List of [price, size] pairs
            timestamp: Unix timestamp (defaults to now)

        Returns:
            Updated OrderBook
        """
        ts = timestamp or time.time()

        bid_levels = [OrderBookLevel(price=b[0], size=b[1]) for b in bids[:self._max_depth]]
        ask_levels = [OrderBookLevel(price=a[0], size=a[1]) for a in asks[:self._max_depth]]

        # Sort: bids descending, asks ascending
        bid_levels.sort(key=lambda x: x.price, reverse=True)
        ask_levels.sort(key=lambda x: x.price)

        book = OrderBook(
            symbol=symbol,
            bids=bid_levels,
            asks=ask_levels,
            timestamp=ts,
        )

        self._books[symbol] = book
        self._update_count[symbol] = self._update_count.get(symbol, 0) + 1

        return book

    def get(self, symbol: str) -> OrderBook | None:
        """Get current order book for a symbol."""
        return self._books.get(symbol)

    def get_mid_price(self, symbol: str) -> float:
        """Get mid-price for a symbol."""
        book = self._books.get(symbol)
        return book.mid_price if book else 0.0

    def get_spread(self, symbol: str) -> float:
        """Get bid-ask spread for a symbol."""
        book = self._books.get(symbol)
        return book.spread if book else 0.0

    def get_spread_pct(self, symbol: str) -> float:
        """Get spread as percentage of mid-price."""
        book = self._books.get(symbol)
        if not book or book.mid_price <= 0:
            return 0.0
        return book.spread / book.mid_price * 100

    def get_imbalance(self, symbol: str) -> float:
        """Get order book imbalance (-1 to +1)."""
        book = self._books.get(symbol)
        return book.imbalance if book else 0.0

    def get_depth(self, symbol: str, side: str = "both", levels: int = 5) -> dict[str, Any]:
        """Get order book depth summary.

        Args:
            symbol: Trading pair
            side: "bid", "ask", or "both"
            levels: Number of levels to include

        Returns:
            Dict with depth information
        """
        book = self._books.get(symbol)
        if not book:
            return {}

        result: dict[str, Any] = {"symbol": symbol}

        if side in ("bid", "both"):
            bids = book.bids[:levels]
            result["bids"] = {
                "levels": [l.to_dict() for l in bids],
                "total_size": sum(l.size for l in bids),
                "total_notional": sum(l.notional for l in bids),
                "best_price": bids[0].price if bids else 0,
            }

        if side in ("ask", "both"):
            asks = book.asks[:levels]
            result["asks"] = {
                "levels": [l.to_dict() for l in asks],
                "total_size": sum(l.size for l in asks),
                "total_notional": sum(l.notional for l in asks),
                "best_price": asks[0].price if asks else 0,
            }

        return result

    def get_liquidity(self, symbol: str, side: str, target_size: float) -> dict[str, Any]:
        """Calculate how much price impact a given size would have.

        Args:
            symbol: Trading pair
            side: "buy" or "sell"
            target_size: Size to execute

        Returns:
            Dict with liquidity analysis
        """
        book = self._books.get(symbol)
        if not book:
            return {"error": "no book"}

        levels = book.asks if side == "buy" else book.bids
        if not levels:
            return {"error": "empty book"}

        filled = 0.0
        cost = 0.0
        worst_price = levels[0].price

        for level in levels:
            if filled >= target_size:
                break
            take = min(level.size, target_size - filled)
            cost += take * level.price
            filled += take
            worst_price = level.price

        avg_price = cost / filled if filled > 0 else 0
        slippage = abs(avg_price - levels[0].price) / levels[0].price * 100 if levels[0].price > 0 else 0

        return {
            "symbol": symbol,
            "side": side,
            "target_size": target_size,
            "fillable_size": filled,
            "fill_pct": filled / target_size * 100 if target_size > 0 else 0,
            "average_price": avg_price,
            "worst_price": worst_price,
            "slippage_pct": slippage,
            "cost": cost,
        }

    def get_all_symbols(self) -> list[str]:
        """Get all symbols with order book data."""
        return list(self._books.keys())

    def get_stats(self) -> dict[str, Any]:
        """Get order book manager statistics."""
        return {
            "symbols": len(self._books),
            "total_updates": sum(self._update_count.values()),
            "updates_per_symbol": dict(self._update_count),
        }
