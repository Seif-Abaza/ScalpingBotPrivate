"""Tests for technical indicators."""

import numpy as np
import pandas as pd
import pytest

from scalpx.indicators.trend import EMA, SMA, SuperTrend, VWAPIndicator
from scalpx.indicators.momentum import RSI, MACD, Stochastic, ADX, CCI
from scalpx.indicators.volatility import ATR, BollingerBands, KeltnerChannel
from scalpx.indicators.volume import OBV


@pytest.fixture
def sample_df():
    np.random.seed(42)
    n = 200
    close = 100 + np.cumsum(np.random.randn(n) * 0.5)
    return pd.DataFrame({
        "open": close + np.random.randn(n) * 0.1,
        "high": close + abs(np.random.randn(n) * 0.5),
        "low": close - abs(np.random.randn(n) * 0.5),
        "close": close,
        "volume": np.random.randint(1000, 10000, n).astype(float),
    })


def test_ema(sample_df):
    result = EMA(period=20).calculate(sample_df)
    assert "ema_20" in result.columns
    assert len(result) == len(sample_df)
    assert not result["ema_20"].isna().all()


def test_sma(sample_df):
    result = SMA(period=20).calculate(sample_df)
    assert "sma_20" in result.columns
    # First 19 values should be NaN
    assert result["sma_20"].iloc[:19].isna().all()
    assert not result["sma_20"].iloc[19:].isna().any()


def test_rsi(sample_df):
    result = RSI(period=14).calculate(sample_df)
    assert "rsi" in result.columns
    valid = result["rsi"].dropna()
    assert (valid >= 0).all()
    assert (valid <= 100).all()


def test_macd(sample_df):
    result = MACD(fast=12, slow=26, signal=9).calculate(sample_df)
    assert "macd_line" in result.columns
    assert "macd_signal" in result.columns
    assert "macd_histogram" in result.columns


def test_atr(sample_df):
    result = ATR(period=14).calculate(sample_df)
    assert "atr" in result.columns
    assert "atr_percent" in result.columns
    assert (result["atr"].dropna() >= 0).all()


def test_bollinger(sample_df):
    result = BollingerBands(period=20, std_dev=2.0).calculate(sample_df)
    assert "bb_upper" in result.columns
    assert "bb_middle" in result.columns
    assert "bb_lower" in result.columns
    # Upper should always be above lower
    valid = result.dropna(subset=["bb_upper", "bb_lower"])
    assert (valid["bb_upper"] >= valid["bb_lower"]).all()


def test_supertrend(sample_df):
    result = SuperTrend(atr_period=10, multiplier=3.0).calculate(sample_df)
    assert "supertrend" in result.columns
    assert "supertrend_direction" in result.columns
    # Direction should be 1 or -1
    valid = result["supertrend_direction"].dropna()
    assert set(valid.unique()).issubset({-1, 1})


def test_stochastic(sample_df):
    result = Stochastic(k_period=14, d_period=3).calculate(sample_df)
    assert "stoch_k" in result.columns
    assert "stoch_d" in result.columns


def test_adx(sample_df):
    result = ADX(period=14).calculate(sample_df)
    assert "adx" in result.columns
    assert "plus_di" in result.columns
    assert "minus_di" in result.columns


def test_cci(sample_df):
    result = CCI(period=20).calculate(sample_df)
    assert "cci" in result.columns


def test_obv(sample_df):
    result = OBV().calculate(sample_df)
    assert "obv" in result.columns
    assert len(result) == len(sample_df)


def test_vwap(sample_df):
    result = VWAPIndicator().calculate(sample_df)
    assert "vwap" in result.columns


def test_keltner(sample_df):
    result = KeltnerChannel().calculate(sample_df)
    assert "keltner_upper" in result.columns
    assert "keltner_middle" in result.columns
    assert "keltner_lower" in result.columns