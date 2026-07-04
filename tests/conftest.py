"""Shared test fixtures."""

from __future__ import annotations

import time
import pytest
import pandas as pd
import numpy as np
from unittest.mock import MagicMock

from scalpx.core.events import EventBus
from scalpx.core.types import Direction, SignalResult


@pytest.fixture
def event_bus():
    """Fresh EventBus instance."""
    return EventBus()


@pytest.fixture
def sample_ohlcv():
    """Generate sample OHLCV DataFrame with 200 candles."""
    np.random.seed(42)
    n = 200
    base_price = 50000.0
    prices = base_price + np.cumsum(np.random.randn(n) * 100)
    df = pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-01", periods=n, freq="1min"),
            "open": prices,
            "high": prices + np.abs(np.random.randn(n) * 50),
            "low": prices - np.abs(np.random.randn(n) * 50),
            "close": prices + np.random.randn(n) * 30,
            "volume": np.random.uniform(100, 10000, n),
        }
    )
    return df


@pytest.fixture
def sample_ohlcv_with_indicators(sample_ohlcv):
    """Sample OHLCV with indicators computed."""
    from scalpx.indicators.engine import IndicatorEngine

    return IndicatorEngine().compute(sample_ohlcv)


@pytest.fixture
def mock_exchange():
    """Mock exchange adapter."""
    exchange = MagicMock()
    exchange.connect.return_value = None
    exchange.fetch_balance.return_value = {"free": 10000.0, "used": 0.0, "total": 10000.0}
    exchange.fetch_ticker.return_value = {
        "symbol": "BTC/USDT",
        "last": 50000.0,
        "bid": 49999.0,
        "ask": 50001.0,
        "volume": 1000.0,
    }
    exchange.create_order.return_value = {
        "id": "test_order_123",
        "symbol": "BTC/USDT",
        "side": "buy",
        "type": "market",
        "price": 50000.0,
        "average": 50000.0,
        "amount": 0.001,
        "filled": 0.001,
        "remaining": 0.0,
        "cost": 50.0,
        "fee": {"cost": 0.05, "currency": "USDT"},
        "status": "closed",
    }
    exchange.fetch_ohlcv.return_value = [
        [1704067200000, 50000, 50100, 49900, 50050, 100],
        [1704067260000, 50050, 50150, 49950, 50100, 120],
    ]
    return exchange


@pytest.fixture
def risk_config():
    """Standard risk configuration for tests."""
    return {
        "investment_amount": 100.0,
        "max_risk_per_trade": 1.0,
        "daily_loss_limit": 3.0,
        "max_drawdown": 10.0,
        "max_open_trades": 5,
        "use_trailing_stop": True,
        "trailing_stop_pct": 0.3,
        "risk_reward_ratio": 2.0,
        "sl_atr_multiplier": 1.5,
    }


@pytest.fixture
def percentage_trigger_config():
    """Percentage trigger strategy config."""
    return {
        "name": "percentage_trigger",
        "id": "percentage_trigger",
        "enabled": True,
        "params": {
            "reference_price": "last_trade",
            "buy_drop_percent": 1.0,
            "sell_rise_percent": 1.0,
            "reverse_after_fill": True,
            "cooldown_seconds": 15,
        },
    }
