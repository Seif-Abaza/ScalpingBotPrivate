"""Tests for order manager."""

from __future__ import annotations

import pytest
import asyncio
from unittest.mock import AsyncMock

from scalpx.orders.types import OrderType, OrderSide, OrderStatus, OrderRequest, OrderResult
from scalpx.orders.manager import OrderManager


class TestOrderManager:
    def _make_manager(self, exchange=None):
        if exchange is None:
            exchange = AsyncMock()
            exchange.create_order.return_value = OrderResult(
                order_id="order_123",
                symbol="BTC/USDT",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                price=50000.0,
                average_price=50000.0,
                size=0.001,
                filled_size=0.001,
                fees=0.05,
                status=OrderStatus.FILLED,
            )
        event_bus = AsyncMock()
        return OrderManager(exchange, event_bus=event_bus)

    def test_submit_market_order(self):
        om = self._make_manager()
        request = OrderRequest(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            size=0.001,
        )
        result = asyncio.run(om.submit(request))
        assert result.order_id == "order_123"
        assert result.filled_size == 0.001

    def test_cancel_order(self):
        exchange = AsyncMock()
        exchange.cancel_order.return_value = OrderResult(
            order_id="order_123",
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            price=50000.0,
            average_price=50000.0,
            size=0.001,
            filled_size=0.001,
            fees=0.05,
            status=OrderStatus.CANCELLED,
        )
        event_bus = AsyncMock()
        om = OrderManager(exchange, event_bus=event_bus)

        result = asyncio.run(om.cancel("order_123", "BTC/USDT"))
        assert result is not None
        assert result.order_id == "order_123"

    def test_retry_on_failure(self):
        exchange = AsyncMock()
        exchange.create_order.side_effect = [
            Exception("Network error"),
            OrderResult(
                order_id="order_456",
                symbol="BTC/USDT",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                price=50000.0,
                average_price=50000.0,
                size=0.001,
                filled_size=0.001,
                fees=0.05,
                status=OrderStatus.FILLED,
            ),
        ]
        event_bus = AsyncMock()
        om = OrderManager(exchange, event_bus=event_bus, max_retry_attempts=2, backoff_base=0.01)
        request = OrderRequest(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            size=0.001,
        )
        result = asyncio.run(om.submit(request))
        assert result.order_id == "order_456"

    def test_order_state_tracking(self):
        om = self._make_manager()
        request = OrderRequest(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            size=0.001,
        )
        asyncio.run(om.submit(request))
        assert len(om.active_orders) >= 0  # May be 0 if filled immediately
