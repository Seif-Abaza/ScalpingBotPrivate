"""Trend indicators: EMA, SMA, SuperTrend, Ichimoku, VWAP."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scalpx.indicators.base import BaseIndicator


class SMA(BaseIndicator):
    name = "sma"
    category = "trend"

    def __init__(self, period: int = 20, column: str = "close") -> None:
        self.period = period
        self.column = column

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        result[f"sma_{self.period}"] = result[self.column].rolling(window=self.period).mean()
        return result


class EMA(BaseIndicator):
    name = "ema"
    category = "trend"

    def __init__(self, period: int = 20, column: str = "close") -> None:
        self.period = period
        self.column = column

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        result[f"ema_{self.period}"] = (
            result[self.column].ewm(span=self.period, adjust=False).mean()
        )
        return result


class SuperTrend(BaseIndicator):
    name = "supertrend"
    category = "trend"

    def __init__(self, atr_period: int = 10, multiplier: float = 3.0) -> None:
        self.atr_period = atr_period
        self.multiplier = multiplier

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        hl2 = (result["high"] + result["low"]) / 2

        tr = pd.DataFrame({
            "hl": result["high"] - result["low"],
            "hc": abs(result["high"] - result["close"].shift(1)),
            "lc": abs(result["low"] - result["close"].shift(1)),
        }).max(axis=1)
        atr = tr.ewm(span=self.atr_period, adjust=False).mean()

        upper_band = hl2 + (self.multiplier * atr)
        lower_band = hl2 - (self.multiplier * atr)

        supertrend = pd.Series(0.0, index=result.index)
        direction = pd.Series(1, index=result.index)

        for i in range(1, len(result)):
            if result["close"].iloc[i] > upper_band.iloc[i - 1]:
                direction.iloc[i] = 1
            elif result["close"].iloc[i] < lower_band.iloc[i - 1]:
                direction.iloc[i] = -1
            else:
                direction.iloc[i] = direction.iloc[i - 1]

            if direction.iloc[i] == 1:
                supertrend.iloc[i] = lower_band.iloc[i]
            else:
                supertrend.iloc[i] = upper_band.iloc[i]

        result["supertrend"] = supertrend
        result["supertrend_direction"] = direction
        return result


class Ichimoku(BaseIndicator):
    name = "ichimoku"
    category = "trend"

    def __init__(
        self, tenkan: int = 9, kijun: int = 26, senkou_b: int = 52, displacement: int = 26
    ) -> None:
        self.tenkan = tenkan
        self.kijun = kijun
        self.senkou_b = senkou_b
        self.displacement = displacement

    def _mid(self, series: pd.Series, period: int) -> pd.Series:
        return (series.rolling(period).max() + series.rolling(period).min()) / 2

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        result["tenkan_sen"] = self._mid(result["close"], self.tenkan)
        result["kijun_sen"] = self._mid(result["close"], self.kijun)
        result["senkou_a"] = ((result["tenkan_sen"] + result["kijun_sen"]) / 2).shift(
            self.displacement
        )
        result["senkou_b"] = self._mid(result["close"], self.senkou_b).shift(self.displacement)
        result["chikou"] = result["close"].shift(-self.displacement)
        return result


class VWAPIndicator(BaseIndicator):
    name = "vwap"
    category = "trend"

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        result = df.copy()
        typical_price = (result["high"] + result["low"] + result["close"]) / 3
        cumulative_tp_vol = (typical_price * result["volume"]).cumsum()
        cumulative_vol = result["volume"].cumsum()
        result["vwap"] = cumulative_tp_vol / cumulative_vol
        return result