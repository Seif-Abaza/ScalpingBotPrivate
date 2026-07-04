"""Tests for exchange adapters."""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch


class TestExchangeFactory:
    """Test exchange factory creation."""

    def test_create_bybit(self):
        from scalpx.exchange.factory import ExchangeFactory
        exchange = ExchangeFactory.create(
            "bybit",
            api_key="test_key",
            api_secret="test_secret",
            sandbox=True,
        )
        assert exchange is not None

    def test_create_unknown_raises(self):
        from scalpx.exchange.factory import ExchangeFactory
        with pytest.raises(ValueError):
            ExchangeFactory.create("unknown_exchange", api_key="", api_secret="")


class TestExchangeBase:
    """Test base exchange interface."""

    def test_base_has_required_methods(self):
        from scalpx.exchange.base import BaseExchange
        required = [
            "connect", "disconnect", "fetch_balance", "fetch_ticker",
            "fetch_tickers", "fetch_ohlcv", "create_order", "cancel_order",
            "set_leverage", "set_margin_mode", "fetch_positions",
        ]
        for method in required:
            assert hasattr(BaseExchange, method), f"Missing method: {method}"
