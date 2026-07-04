"""Momentum indicators: RSI, MACD, CCI, Stochastic, ADX."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scalpx.indicators.base import BaseIndicator


class RSI(BaseIndicator):
    name = "rsi"
    category = "momentum"

    def __init__(self, period: int = 14, column: str = "close") -> None:
        self.period = period
        self.column = column

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        delta = result[self.column].diff()
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)

        avg_gain = gain.ewm(alpha=1.0 / self.period, min_periods=self.period).mean()
        avg_loss = loss.ewm(alpha=1.0 / self.period, min_periods=self.period).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)
        result["rsi"] = 100 - (100 / (1 + rs))
        return result


class MACD(BaseIndicator):
    name = "macd"
    category = "momentum"

    def __init__(
        self, fast: int = 12, slow: int = 26, signal: int = 9, column: str = "close"
    ) -> None:
        self.fast = fast
        self.slow = slow
        self.signal = signal
        self.column = column

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        ema_fast = result[self.column].ewm(span=self.fast, adjust=False).mean()
        ema_slow = result[self.column].ewm(span=self.slow, adjust=False).mean()
        result["macd_line"] = ema_fast - ema_slow
        result["macd_signal"] = result["macd_line"].ewm(span=self.signal, adjust=False).mean()
        result["macd_histogram"] = result["macd_line"] - result["macd_signal"]
        return result


class CCI(BaseIndicator):
    name = "cci"
    category = "momentum"

    def __init__(self, period: int = 20) -> None:
        self.period = period

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        tp = (result["high"] + result["low"] + result["close"]) / 3
        sma = tp.rolling(self.period).mean()
        mad = tp.rolling(self.period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
        result["cci"] = (tp - sma) / (0.015 * mad)
        return result


class Stochastic(BaseIndicator):
    name = "stochastic"
    category = "momentum"

    def __init__(self, k_period: int = 14, d_period: int = 3, smooth: int = 3) -> None:
        self.k_period = k_period
        self.d_period = d_period
        self.smooth = smooth

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        lowest_low = result["low"].rolling(self.k_period).min()
        highest_high = result["high"].rolling(self.k_period).max()
        raw_k = ((result["close"] - lowest_low) / (highest_high - lowest_low)) * 100
        result["stoch_k"] = raw_k.rolling(self.smooth).mean()
        result["stoch_d"] = result["stoch_k"].rolling(self.d_period).mean()
        return result


class ADX(BaseIndicator):
    name = "adx"
    category = "momentum"

    def __init__(self, period: int = 14) -> None:
        self.period = period

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        high = result["high"]
        low = result["low"]
        close = result["close"]

        plus_dm = high.diff()
        minus_dm = -low.diff()
        plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
        minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

        tr = pd.concat([
            high - low,
            abs(high - close.shift(1)),
            abs(low - close.shift(1)),
        ], axis=1).max(axis=1)

        atr = tr.ewm(span=self.period, adjust=False).mean()
        plus_di = 100 * (plus_dm.ewm(span=self.period, adjust=False).mean() / atr)
        minus_di = 100 * (minus_dm.ewm(span=self.period, adjust=False).mean() / atr)

        dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
        result["adx"] = dx.ewm(span=self.period, adjust=False).mean()
        result["plus_di"] = plus_di
        result["minus_di"] = minus_di
        return result