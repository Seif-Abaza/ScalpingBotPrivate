"""Mean Reversion strategy using Z-Score."""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.core.types import OrderSide, OrderType, Signal


class MeanReversionStrategy(BaseStrategy):
    name = "mean_reversion"
    description = "Enter when price deviates significantly from its mean (Z-Score)."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.lookback = self.params.get("lookback", 50)
        self.entry_z = self.params.get("entry_z_score", 2.0)
        self.exit_z = self.params.get("exit_z_score", 0.5)

    def _z_score(self, series: pd.Series, lookback: int) -> pd.Series:
        mean = series.rolling(lookback).mean()
        std = series.rolling(lookback).std()
        return (series - mean) / std

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        z = self._z_score(df["close"], self.lookback)
        if z.iloc[-1] < -self.entry_z and z.iloc[-2] >= -self.entry_z:
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=min(abs(z.iloc[-1]) / self.entry_z, 2.0),
                strategy=self.name,
                reason=f"Z-Score {z.iloc[-1]:.2f} < -{self.entry_z} (oversold)",
                reason_code="MR_ZSCORE_BUY", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        z = self._z_score(df["close"], self.lookback)
        if z.iloc[-1] > self.entry_z and z.iloc[-2] <= self.entry_z:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=min(abs(z.iloc[-1]) / self.entry_z, 2.0),
                strategy=self.name,
                reason=f"Z-Score {z.iloc[-1]:.2f} > {self.entry_z} (overbought)",
                reason_code="MR_ZSCORE_SELL", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None