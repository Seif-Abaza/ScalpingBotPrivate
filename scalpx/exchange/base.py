"""Abstract base exchange adapter."""

from __future__ import annotations

import abc
from typing import Any, Optional

from scalpx.core.types import (
    Balance, OHLCV, Order, OrderRequest, Position, Ticker, Trade,
)


class BaseExchange(abc.ABC):
    """Base exchange adapter — all exchange implementations must inherit this."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.name: str = config.get("id", "unknown")
        self.testnet: bool = config.get("testnet", True)

    @abc.abstractmethod
    async def initialize(self) -> None:
        """Initialize connection, authenticate, configure."""
        ...

    @abc.abstractmethod
    async def close(self) -> None:
        """Close all connections."""
        ...

    # ── Market Data ───────────────────────────────────────

    @abc.abstractmethod
    async def get_ticker(self, symbol: str) -> Ticker:
        ...

    @abc.abstractmethod
    async def get_ohlcv(
        self, symbol: str, timeframe: str = "1m", limit: int = 200
    ) -> list[OHLCV]:
        ...

    @abc.abstractmethod
    async def get_orderbook(self, symbol: str, limit: int = 20) -> dict[str, Any]:
        ...

    @abc.abstractmethod
    async def get_recent_trades(self, symbol: str, limit: int = 50) -> list[Trade]:
        ...

    @abc.abstractmethod
    async def get_funding_rate(self, symbol: str) -> dict[str, Any]:
        ...

    @abc.abstractmethod
    async def get_open_interest(self, symbol: str) -> dict[str, Any]:
        ...

    # ── Orders ────────────────────────────────────────────

    @abc.abstractmethod
    async def place_order(self, request: OrderRequest) -> Order:
        ...

    @abc.abstractmethod
    async def cancel_order(self, symbol: str, order_id: str) -> bool:
        ...

    @abc.abstractmethod
    async def cancel_all_orders(self, symbol: str) -> bool:
        ...

    @abc.abstractmethod
    async def modify_order(
        self, symbol: str, order_id: str, price: Optional[float] = None,
        amount: Optional[float] = None, stop_price: Optional[float] = None,
    ) -> Order:
        ...

    @abc.abstractmethod
    async def get_order(self, symbol: str, order_id: str) -> Order:
        ...

    @abc.abstractmethod
    async def get_open_orders(self, symbol: Optional[str] = None) -> list[Order]:
        ...

    # ── Positions ─────────────────────────────────────────

    @abc.abstractmethod
    async def get_positions(self, symbol: Optional[str] = None) -> list[Position]:
        ...

    @abc.abstractmethod
    async def set_leverage(self, symbol: str, leverage: int) -> bool:
        ...

    @abc.abstractmethod
    async def set_margin_mode(self, symbol: str, mode: str) -> bool:
        ...

    @abc.abstractmethod
    async def set_position_mode(self, symbol: str, hedge: bool) -> bool:
        ...

    # ── Account ───────────────────────────────────────────

    @abc.abstractmethod
    async def get_balance(self, currency: str = "USDT") -> Balance:
        ...

    # ── WebSocket ─────────────────────────────────────────

    @abc.abstractmethod
    async def subscribe_ticker(self, symbol: str, callback: Any) -> None:
        ...

    @abc.abstractmethod
    async def subscribe_ohlcv(self, symbol: str, timeframe: str, callback: Any) -> None:
        ...

    @abc.abstractmethod
    async def subscribe_orderbook(self, symbol: str, callback: Any) -> None:
        ...

    @abc.abstractmethod
    async def subscribe_trades(self, symbol: str, callback: Any) -> None:
        ...

    @abc.abstractmethod
    async def subscribe_positions(self, callback: Any) -> None:
        ...

    @abc.abstractmethod
    async def subscribe_orders(self, callback: Any) -> None:
        ...