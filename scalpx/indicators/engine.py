"""Indicator Engine — orchestrates all indicator categories."""

from __future__ import annotations

import logging

import pandas as pd

from scalpx.indicators.trend import TrendIndicators
from scalpx.indicators.momentum import MomentumIndicators
from scalpx.indicators.volatility import VolatilityIndicators
from scalpx.indicators.volume import VolumeIndicators

log = logging.getLogger("scalpx.indicators")


class IndicatorEngine:
    """Computes all technical indicators by delegating to category engines.

    Usage:
        engine = IndicatorEngine()
        df = engine.compute(df)
    """

    def __init__(self):
        self._engines = [
            TrendIndicators(),
            MomentumIndicators(),
            VolatilityIndicators(),
            VolumeIndicators(),
        ]

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute all indicators on the given DataFrame.

        Args:
            df: OHLCV DataFrame with columns: open, high, low, close, volume.

        Returns:
            DataFrame with all indicator columns added.
        """
        if df is None or len(df) < 5:
            return df

        for engine in self._engines:
            try:
                df = engine.compute(df)
                log.debug("Computed indicators: %s", engine.name)
            except Exception as e:
                log.error("Indicator compute failed for %s: %s", engine.name, e)

        log.debug("All indicators ready: %d columns, %d rows", len(df.columns), len(df))
        return df

    @staticmethod
    def available() -> list[dict]:
        """List all available indicators with metadata."""
        return [
            # Trend
            {"key": "ema_5", "name": "EMA 5", "category": "trend"},
            {"key": "ema_8", "name": "EMA 8", "category": "trend"},
            {"key": "ema_9", "name": "EMA 9", "category": "trend"},
            {"key": "ema_13", "name": "EMA 13", "category": "trend"},
            {"key": "ema_21", "name": "EMA 21", "category": "trend"},
            {"key": "ema_34", "name": "EMA 34", "category": "trend"},
            {"key": "ema_55", "name": "EMA 55", "category": "trend"},
            {"key": "ema_100", "name": "EMA 100", "category": "trend"},
            {"key": "ema_200", "name": "EMA 200", "category": "trend"},
            {"key": "sma_10", "name": "SMA 10", "category": "trend"},
            {"key": "sma_20", "name": "SMA 20", "category": "trend"},
            {"key": "sma_50", "name": "SMA 50", "category": "trend"},
            {"key": "sma_100", "name": "SMA 100", "category": "trend"},
            {"key": "sma_200", "name": "SMA 200", "category": "trend"},
            {"key": "ema_ribbon_avg", "name": "EMA Ribbon Avg", "category": "trend"},
            {"key": "ema_ribbon_spread", "name": "EMA Ribbon Spread", "category": "trend"},
            {"key": "psar", "name": "Parabolic SAR", "category": "trend"},
            {"key": "supertrend_10_3.0", "name": "SuperTrend (10,3)", "category": "trend"},
            {"key": "supertrend_7_2.0", "name": "SuperTrend (7,2)", "category": "trend"},
            {"key": "supertrend_dir_10_3.0", "name": "SuperTrend Dir (10,3)", "category": "trend"},
            {"key": "supertrend_dir_7_2.0", "name": "SuperTrend Dir (7,2)", "category": "trend"},
            {"key": "ichi_tenkan", "name": "Ichimoku Tenkan", "category": "trend"},
            {"key": "ichi_kijun", "name": "Ichimoku Kijun", "category": "trend"},
            {"key": "ichi_senkou_a", "name": "Ichimoku Senkou A", "category": "trend"},
            {"key": "ichi_senkou_b", "name": "Ichimoku Senkou B", "category": "trend"},
            {"key": "ichi_chikou", "name": "Ichimoku Chikou", "category": "trend"},
            {"key": "adx", "name": "ADX (14)", "category": "trend"},
            {"key": "di_plus", "name": "DI+ (14)", "category": "trend"},
            {"key": "di_minus", "name": "DI- (14)", "category": "trend"},
            # Momentum
            {"key": "rsi", "name": "RSI (14)", "category": "momentum"},
            {"key": "rsi_7", "name": "RSI (7) Fast", "category": "momentum"},
            {"key": "macd", "name": "MACD Line", "category": "momentum"},
            {"key": "macd_signal", "name": "MACD Signal", "category": "momentum"},
            {"key": "macd_hist", "name": "MACD Histogram", "category": "momentum"},
            {"key": "stoch_k", "name": "Stochastic %K", "category": "momentum"},
            {"key": "stoch_d", "name": "Stochastic %D", "category": "momentum"},
            {"key": "cci", "name": "CCI (20)", "category": "momentum"},
            {"key": "willr", "name": "Williams %R", "category": "momentum"},
            {"key": "mfi", "name": "Money Flow Index", "category": "momentum"},
            {"key": "roc", "name": "Rate of Change", "category": "momentum"},
            {"key": "trix", "name": "TRIX", "category": "momentum"},
            {"key": "trix_signal", "name": "TRIX Signal", "category": "momentum"},
            {"key": "trix_hist", "name": "TRIX Histogram", "category": "momentum"},
            {"key": "uo", "name": "Ultimate Oscillator", "category": "momentum"},
            # Volatility
            {"key": "bb_upper", "name": "BB Upper", "category": "volatility"},
            {"key": "bb_middle", "name": "BB Middle", "category": "volatility"},
            {"key": "bb_lower", "name": "BB Lower", "category": "volatility"},
            {"key": "bb_width", "name": "BB Width", "category": "volatility"},
            {"key": "bb_pctb", "name": "BB %B", "category": "volatility"},
            {"key": "atr", "name": "ATR (14)", "category": "volatility"},
            {"key": "dc_upper", "name": "Donchian Upper", "category": "volatility"},
            {"key": "dc_middle", "name": "Donchian Middle", "category": "volatility"},
            {"key": "dc_lower", "name": "Donchian Lower", "category": "volatility"},
            {"key": "kc_upper", "name": "Keltner Upper", "category": "volatility"},
            {"key": "kc_middle", "name": "Keltner Middle", "category": "volatility"},
            {"key": "kc_lower", "name": "Keltner Lower", "category": "volatility"},
            # Volume
            {"key": "vwap", "name": "VWAP", "category": "volume"},
            {"key": "obv", "name": "OBV", "category": "volume"},
            {"key": "vol_sma20", "name": "Volume SMA 20", "category": "volume"},
            {"key": "vol_sma50", "name": "Volume SMA 50", "category": "volume"},
            {"key": "vol_ratio", "name": "Volume Ratio", "category": "volume"},
            {"key": "ad_line", "name": "Accum/Dist Line", "category": "volume"},
            # Pivots
            {"key": "pivot", "name": "Pivot Point", "category": "pivot"},
            {"key": "r1", "name": "Resistance 1", "category": "pivot"},
            {"key": "r2", "name": "Resistance 2", "category": "pivot"},
            {"key": "r3", "name": "Resistance 3", "category": "pivot"},
            {"key": "s1", "name": "Support 1", "category": "pivot"},
            {"key": "s2", "name": "Support 2", "category": "pivot"},
            {"key": "s3", "name": "Support 3", "category": "pivot"},
            # Fibonacci
            {"key": "fib_0", "name": "Fib 0%", "category": "fibonacci"},
            {"key": "fib_236", "name": "Fib 23.6%", "category": "fibonacci"},
            {"key": "fib_382", "name": "Fib 38.2%", "category": "fibonacci"},
            {"key": "fib_500", "name": "Fib 50%", "category": "fibonacci"},
            {"key": "fib_618", "name": "Fib 61.8%", "category": "fibonacci"},
            {"key": "fib_786", "name": "Fib 78.6%", "category": "fibonacci"},
            {"key": "fib_1000", "name": "Fib 100%", "category": "fibonacci"},
            # Heikin Ashi
            {"key": "ha_open", "name": "Heikin Ashi Open", "category": "heikin"},
            {"key": "ha_close", "name": "Heikin Ashi Close", "category": "heikin"},
            {"key": "ha_high", "name": "Heikin Ashi High", "category": "heikin"},
            {"key": "ha_low", "name": "Heikin Ashi Low", "category": "heikin"},
        ]
