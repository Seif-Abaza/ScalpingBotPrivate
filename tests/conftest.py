"""Shared fixtures for SCALPX test suite."""

import pytest
import numpy as np
import pandas as pd
from unittest.mock import MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from hypothesis import settings, HealthCheck
from scalpx.database import Base
from scalpx.models import Trade, Position

# ---------------------------------------------------------------------------
# Hypothesis project-wide profile
# ---------------------------------------------------------------------------
settings.register_profile(
    "ci",
    max_examples=100,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("ci")


@pytest.fixture
def sample_ohlcv():
    np.random.seed(42)
    n = 200
    close = 100 + np.cumsum(np.random.randn(n) * 0.3)
    high = close + np.abs(np.random.randn(n) * 0.2)
    low = close - np.abs(np.random.randn(n) * 0.2)
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01", periods=n, freq="1min"),
            "open": close + np.random.randn(n) * 0.1,
            "high": high,
            "low": low,
            "close": close,
            "volume": np.abs(np.random.randn(n)) * 1000 + 500,
        }
    )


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
    t = Trade(
        exchange="bybit",
        symbol="BTC/USDT",
        side="buy",
        entry_price=50000,
        size=0.01,
        stop_loss=49500,
        take_profit=51000,
        strategy="ema_cross",
        trading_mode="spot",
        status="open",
    )
    db_session.add(t)
    db_session.commit()
    db_session.refresh(t)
    return t


@pytest.fixture
def sample_position(db_session, sample_trade):
    p = Position(
        trade_id=sample_trade.id,
        exchange="bybit",
        symbol="BTC/USDT",
        side="buy",
        entry_price=50000,
        size=0.01,
        stop_loss=49500,
        take_profit=51000,
        strategy="ema_cross",
    )
    db_session.add(p)
    db_session.commit()
    db_session.refresh(p)
    return p


@pytest.fixture
def risk_config():
    return {
        "investment_amount": 10000.0,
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
def mock_exchange(mocker):
    m = mocker.MagicMock()
    m.fetch_balance.return_value = {"free": 10000, "used": 0, "total": 10000}
    m.fetch_ticker.return_value = {"last": 50000, "bid": 49999, "ask": 50001}
    m.fetch_tickers.return_value = {
        "BTC/USDT": {
            "last": 50000,
            "bid": 49999,
            "ask": 50001,
            "quoteVolume": 10000000,
            "percentage": 2.5,
        },
        "ETH/USDT": {
            "last": 3000,
            "bid": 2999,
            "ask": 3001,
            "quoteVolume": 5000000,
            "percentage": 1.8,
        },
        "SOL/USDT": {
            "last": 150,
            "bid": 149.9,
            "ask": 150.1,
            "quoteVolume": 3000000,
            "percentage": 4.2,
        },
    }
    m.market_buy.return_value = {"id": "order_123"}
    m.market_sell.return_value = {"id": "order_456"}
    m.exchange = mocker.MagicMock()
    m.exchange.amount_to_precision.return_value = "0.01"
    m.exchange.market.return_value = {"precision": {"amount": 8}}
    return m


# ---------------------------------------------------------------------------
# BacktestEngine fixture
# BacktestEngine may not exist yet; skip gracefully if the module is absent.
# ---------------------------------------------------------------------------
try:
    from scalpx.backtest import BacktestEngine as _BacktestEngine  # noqa: F401

    _BACKTEST_AVAILABLE = True
except ImportError:
    _BACKTEST_AVAILABLE = False


@pytest.fixture
def backtest_engine(risk_config):
    """Return a BacktestEngine with a mock ExchangeManager and real sub-components.

    Skips automatically when scalpx.backtest has not been implemented yet.
    """
    if not _BACKTEST_AVAILABLE:
        pytest.skip("scalpx.backtest not available yet")

    from scalpx.backtest import BacktestEngine
    from scalpx.indicators import IndicatorEngine
    from scalpx.risk import RiskManager

    mock_em = MagicMock()
    real_ind = IndicatorEngine()
    real_rm = RiskManager(risk_config)
    return BacktestEngine(mock_em, real_ind, real_rm)


# ---------------------------------------------------------------------------
# Flask test client fixture
# Wraps the Flask `app` from run.py; skips if run.py cannot be imported.
# ---------------------------------------------------------------------------
try:
    from run import app as _flask_app  # noqa: F401

    _FLASK_AVAILABLE = True
except ImportError:
    _FLASK_AVAILABLE = False


@pytest.fixture
def flask_test_client():
    """Return a Flask test client with TESTING mode and CSRF disabled.

    Skips automatically when run.py cannot be imported (e.g. missing deps).
    """
    if not _FLASK_AVAILABLE:
        pytest.skip("Flask app from run.py not available")

    from run import app as flask_app

    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False

    with flask_app.test_client() as client:
        yield client
