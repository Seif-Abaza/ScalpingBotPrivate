"""Volatility indicators: ATR, Bollinger Bands, Keltner Channel."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scalpx.indicators.base import BaseIndicator


class ATR(BaseIndicator):
    name = "atr"
    category = "volatility"

    def __init__(self, period: int = 14) -> None:
        self.period = period

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        tr = pd.concat([
            result["high"] - result["low"],
            abs(result["high"] - result["close"].shift(1)),
            abs(result["low"] - result["close"].shift(1)),
        ], axis=1).max(axis=1)
        result["atr"] = tr.ewm(span=self.period, adjust=False).mean()
        result["atr_percent"] = (result["atr"] / result["close"]) * 100
        return result


class BollingerBands(BaseIndicator):
    name = "bollinger"
    category = "volatility"

    def __init__(self, period: int = 20, std_dev: float = 2.0, column: str = "close") -> None:
        self.period = period
        self.std_dev = std_dev
        self.column = column

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        sma = result[self.column].rolling(self.period).mean()
        std = result[self.column].rolling(self.period).std()
        result["bb_upper"] = sma + (self.std_dev * std)
        result["bb_middle"] = sma
        result["bb_lower"] = sma - (self.std_dev * std)
        result["bb_width"] = (result["bb_upper"] - result["bb_lower"]) / result["bb_middle"]
        result["bb_percent"] = (result["close"] - result["bb_lower"]) / (
            result["bb_upper"] - result["bb_lower"]
        )
        return result


class KeltnerChannel(BaseIndicator):
    name = "keltner"
    category = "volatility"

    def __init__(self, ema_period: int = 20, atr_period: int = 10, multiplier: float = 2.0) -> None:
        self.ema_period = ema_period
        self.atr_period = atr_period
        self.multiplier = multiplier

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        ema = result["close"].ewm(span=self.ema_period, adjust=False).mean()
        tr = pd.concat([
            result["high"] - result["low"],
            abs(result["high"] - result["close"].shift(1)),
            abs(result["low"] - result["close"].shift(1)),
        ], axis=1).max(axis=1)
        atr = tr.ewm(span=self.atr_period, adjust=False).mean()
        result["keltner_upper"] = ema + (self.multiplier * atr)
        result["keltner_middle"] = ema
        result["keltner_lower"] = ema - (self.multiplier * atr)
        return result