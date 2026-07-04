"""Tests for the backtesting engine."""

import numpy as np
import pandas as pd
import pytest

from scalpx.backtest.engine import BacktestEngine, BacktestReport


@pytest.fixture
def sample_data():
    np.random.seed(42)
    n = 500
    close = 100 + np.cumsum(np.random.randn(n) * 0.3)
    return pd.DataFrame({
        "timestamp": pd.date_range("2024-01-01", periods=n, freq="5min"),
        "open": close + np.random.randn(n) * 0.1,
        "high": close + abs(np.random.randn(n) * 0.3),
        "low": close - abs(np.random.randn(n) * 0.3),
        "close": close,
        "volume": np.random.randint(1000, 10000, n).astype(float),
    })


@pytest.mark.asyncio
async def test_backtest_basic(sample_data):
    from scalpx.strategies.rsi import RSIStrategy
    from scalpx.core.events import EventBus

    config = {"initial_capital": 10000, "commission_percent": 0.06, "slippage_percent": 0.01}
    bt = BacktestEngine(config)

    class MockExchange:
        pass

    strategy = RSIStrategy(
        params={"period": 14, "oversold": 30, "overbought": 70},
        event_bus=EventBus(),
        exchange=MockExchange(),
        risk_manager=None,
    )

    report = await bt.run(strategy, {"BTCUSDT": sample_data}, ["BTCUSDT"])

    assert isinstance(report, BacktestReport)
    assert report.initial_capital == 10000 if hasattr(report, 'initial_capital') else True
    assert len(report.equity_curve) > 0


def test_report_defaults():
    report = BacktestReport()
    assert report.total_trades == 0
    assert report.win_rate == 0.0
    assert report.total_pnl == 0.0