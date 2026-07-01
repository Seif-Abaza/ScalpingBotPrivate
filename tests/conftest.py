"""Shared fixtures for SCALPX test suite."""
import pytest
import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from scalpx.database import Base
from scalpx.models import Trade, Position

@pytest.fixture
def sample_ohlcv():
    np.random.seed(42)
    n = 200
    close = 100 + np.cumsum(np.random.randn(n) * 0.3)
    high = close + np.abs(np.random.randn(n) * 0.2)
    low = close - np.abs(np.random.randn(n) * 0.2)
    return pd.DataFrame({
        "timestamp": pd.date_range("2025-01-01", periods=n, freq="1min"),
        "open": close + np.random.randn(n) * 0.1,
        "high": high, "low": low, "close": close,
        "volume": np.abs(np.random.randn(n)) * 1000 + 500,
    })

@pytest.fixture
def computed_df(sample_ohlcv):
    from scalpx.indicators import IndicatorEngine
    return IndicatorEngine.compute(sample_ohlcv.copy())

@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    yield s
    s.close()
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def sample_trade(db_session):
    t = Trade(exchange="binance", symbol="BTC/USDT", side="buy",
              entry_price=50000, size=0.01, stop_loss=49500,
              take_profit=51000, strategy="ema_cross",
              trading_mode="spot", status="open")
    db_session.add(t); db_session.commit(); db_session.refresh(t)
    return t

@pytest.fixture
def sample_position(db_session, sample_trade):
    p = Position(trade_id=sample_trade.id, exchange="binance",
                 symbol="BTC/USDT", side="buy", entry_price=50000,
                 size=0.01, stop_loss=49500, take_profit=51000,
                 strategy="ema_cross")
    db_session.add(p); db_session.commit(); db_session.refresh(p)
    return p

@pytest.fixture
def risk_config():
    return {"max_risk_per_trade":1.0,"daily_loss_limit":3.0,
            "max_drawdown":10.0,"max_open_trades":5,
            "use_trailing_stop":True,"trailing_stop_pct":0.3,
            "risk_reward_ratio":2.0,"sl_atr_multiplier":1.5}

@pytest.fixture
def mock_exchange(mocker):
    m = mocker.MagicMock()
    m.fetch_balance.return_value = {"free":10000,"used":0,"total":10000}
    m.fetch_ticker.return_value = {"last":50000,"bid":49999,"ask":50001}
    m.fetch_tickers.return_value = {
        "BTC/USDT":{"last":50000,"bid":49999,"ask":50001,"quoteVolume":10000000,"percentage":2.5},
        "ETH/USDT":{"last":3000,"bid":2999,"ask":3001,"quoteVolume":5000000,"percentage":1.8},
        "SOL/USDT":{"last":150,"bid":149.9,"ask":150.1,"quoteVolume":3000000,"percentage":4.2}}
    m.market_buy.return_value = {"id":"order_123"}
    m.market_sell.return_value = {"id":"order_456"}
    m.exchange = mocker.MagicMock()
    m.exchange.amount_to_precision.return_value = "0.01"
    m.exchange.market.return_value = {"precision":{"amount":8}}
    return m
