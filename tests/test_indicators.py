from __future__ import annotations

import pytest
import pandas as pd
import numpy as np

from scalpx.indicators.engine import IndicatorEngine


@pytest.fixture
def sample_df():
    np.random.seed(42)
    n = 100
    close = 100 + np.cumsum(np.random.randn(n) * 0.5)
    high = close + np.abs(np.random.randn(n) * 0.3)
    low = close - np.abs(np.random.randn(n) * 0.3)
    opn = close + np.random.randn(n) * 0.2
    volume = np.random.uniform(1000, 10000, n)
    return pd.DataFrame(
        {
            "open": opn,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        }
    )


def _categories(available: list[dict]) -> set[str]:
    return {d["category"] for d in available}


def _keys(available: list[dict]) -> set[str]:
    return {d["key"] for d in available}


class TestIndicatorEngine:
    def test_available_returns_list(self):
        available = IndicatorEngine.available()
        assert isinstance(available, list)
        assert len(available) > 0

    def test_available_returns_dicts(self):
        available = IndicatorEngine.available()
        for item in available:
            assert isinstance(item, dict)
            assert "key" in item
            assert "name" in item
            assert "category" in item

    def test_available_has_categories(self):
        available = IndicatorEngine.available()
        cats = _categories(available)
        assert "trend" in cats
        assert "momentum" in cats
        assert "volatility" in cats
        assert "volume" in cats

    def test_compute_basic(self, sample_df):
        engine = IndicatorEngine()
        result = engine.compute(sample_df)
        assert isinstance(result, pd.DataFrame)
        assert len(result) == len(sample_df)

    def test_compute_preserves_original_columns(self, sample_df):
        engine = IndicatorEngine()
        result = engine.compute(sample_df)
        for col in sample_df.columns:
            assert col in result.columns

    def test_compute_adds_indicators(self, sample_df):
        engine = IndicatorEngine()
        original_cols = list(sample_df.columns)
        result = engine.compute(sample_df)
        assert len(result.columns) > len(original_cols)

    def test_compute_empty_df(self):
        engine = IndicatorEngine()
        empty_df = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        result = engine.compute(empty_df)
        assert isinstance(result, pd.DataFrame)
        assert len(result) == 0

    def test_compute_preserves_index(self, sample_df):
        engine = IndicatorEngine()
        result = engine.compute(sample_df)
        assert result.index.equals(sample_df.index)

    def test_available_trend_indicators(self):
        available = IndicatorEngine.available()
        keys = _keys(available)
        assert "ema_5" in keys
        assert "sma_10" in keys
        assert "macd" in keys
        assert "supertrend_10_3.0" in keys
        assert "adx" in keys

    def test_available_momentum_indicators(self):
        available = IndicatorEngine.available()
        keys = _keys(available)
        assert "rsi" in keys
        assert "stoch_k" in keys
        assert "willr" in keys

    def test_available_volatility_indicators(self):
        available = IndicatorEngine.available()
        keys = _keys(available)
        assert "atr" in keys
        assert "bb_upper" in keys
        assert "kc_upper" in keys
