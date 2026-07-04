"""Abstract base class for exchange adapters."""

from __future__ import annotations

import abc
import logging
from typing import Any

import pandas as pd

from scalpx.core.types import (
    BalanceInfo,
    MarginMode,
    OrderRequest,
    OrderResult,
    OrderSide,
    OrderType,
    PositionInfo,
    PositionMode,
    TickerInfo,
)

log = logging.getLogger("scalpx.exchange.base")


class BaseExchange(abc.ABC):
    """Abstract exchange adapter interface.

    All exchange implementations must inherit from this class and
    implement every abstract method.
    """

    def __init__(self, api_key: str, api_secret: str, sandbox: bool = True, **kwargs: Any):
        log.debug("ENTER BaseExchange.__init__ | api_key=%s***, sandbox=%s", api_key[:4], sandbox)
        self.api_key = api_key
        self.api_secret = api_secret
        self.sandbox = sandbox
        self._connected = False
        log.debug("EXIT BaseExchange.__init__ | initialized, sandbox=%s", sandbox)

    @property
    @abc.abstractmethod
    def exchange_id(self) -> str:
        """Exchange identifier (e.g. 'bybit')."""

    @abc.abstractmethod
    async def connect(self) -> None:
        """Initialize connection and load markets."""

    @abc.abstractmethod
    async def disconnect(self) -> None:
        """Clean up connection."""

    @property
    def is_connected(self) -> bool:
        return self._connected

    # ─── Market Data ─────────────────────────────────────────────────────

    @abc.abstractmethod
    async def fetch_balance(self, currency: str = "USDT") -> BalanceInfo:
        """Fetch account balance."""

    @abc.abstractmethod
    async def fetch_ticker(self, symbol: str) -> TickerInfo:
        """Fetch single ticker."""

    @abc.abstractmethod
    async def fetch_tickers(self, symbols: list[str] | None = None) -> dict[str, dict[str, Any]]:
        """Fetch all or selected tickers."""

    @abc.abstractmethod
    async def fetch_ohlcv(
        self, symbol: str, timeframe: str = "1m", limit: int = 200
    ) -> pd.DataFrame | None:
        """Fetch OHLCV candle data as DataFrame."""

    @abc.abstractmethod
    async def fetch_order_book(self, symbol: str, depth: int = 20) -> dict[str, Any]:
        """Fetch order book."""

    # ─── Order Management ────────────────────────────────────────────────

    @abc.abstractmethod
    async def create_order(self, request: OrderRequest) -> OrderResult:
        """Create an order from an OrderRequest."""

    @abc.abstractmethod
    async def cancel_order(self, order_id: str, symbol: str) -> OrderResult:
        """Cancel an open order."""

    @abc.abstractmethod
    async def modify_order(
        self,
        order_id: str,
        symbol: str,
        price: float | None = None,
        amount: float | None = None,
        stop_price: float | None = None,
    ) -> OrderResult:
        """Modify an existing order."""

    @abc.abstractmethod
    async def fetch_open_orders(self, symbol: str | None = None) -> list[OrderResult]:
        """Fetch all open orders."""

    @abc.abstractmethod
    async def fetch_order(self, order_id: str, symbol: str) -> OrderResult:
        """Fetch a single order by ID."""

    # ─── Position Management ─────────────────────────────────────────────

    @abc.abstractmethod
    async def fetch_positions(self, symbols: list[str] | None = None) -> list[PositionInfo]:
        """Fetch all open positions."""

    @abc.abstractmethod
    async def close_position(self, symbol: str, side: str, amount: float) -> OrderResult:
        """Close a position (reduce-only market order)."""

    # ─── Account Settings ────────────────────────────────────────────────

    @abc.abstractmethod
    async def set_leverage(self, symbol: str, leverage: int) -> None:
        """Set leverage for a symbol."""

    @abc.abstractmethod
    async def set_margin_mode(self, symbol: str, mode: MarginMode) -> None:
        """Set margin mode (isolated/cross)."""

    @abc.abstractmethod
    async def set_position_mode(self, mode: PositionMode) -> None:
        """Set position mode (one-way/hedge)."""

    # ─── Helpers ─────────────────────────────────────────────────────────

    def amount_to_precision(self, symbol: str, amount: float) -> float:
        """Round amount to exchange precision. Override if needed."""
        log.debug("ENTER BaseExchange.amount_to_precision | symbol=%s, amount=%s", symbol, amount)
        result = amount
        log.debug("EXIT BaseExchange.amount_to_precision | returned=%s", result)
        return result

    def price_to_precision(self, symbol: str, price: float) -> float:
        """Round price to exchange precision. Override if needed."""
        log.debug("ENTER BaseExchange.price_to_precision | symbol=%s, price=%s", symbol, price)
        result = price
        log.debug("EXIT BaseExchange.price_to_precision | returned=%s", result)
        return result

    async def validate_connection(self) -> dict[str, Any]:
        """Test connection by fetching balance."""
        log.debug("ENTER BaseExchange.validate_connection")
        try:
            bal = await self.fetch_balance()
            result = {"ok": True, "balance": {"free": bal.free, "total": bal.total}}
            log.debug("EXIT BaseExchange.validate_connection | returned=%s", result)
            return result
        except Exception as e:
            result = {"ok": False, "error": str(e)}
            log.debug("EXIT BaseExchange.validate_connection | returned=%s", result)
            return result
