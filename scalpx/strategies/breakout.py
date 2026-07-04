"""Breakout strategy."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.volatility import ATR
from scalpx.core.types import OrderSide, OrderType, Signal


class BreakoutStrategy(BaseStrategy):
    name = "breakout"
    description = "Enter on confirmed breakout of N-period high/low with volume confirmation."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.lookback = self.params.get("lookback_periods", 20)
        self.vol_mult = self.params.get("volume_multiplier", 1.5)
        self.confirmation = self.params.get("confirmation_candles", 2)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        high_channel = df["high"].iloc[-(self.lookback + 1):-1].max()
        avg_volume = df["volume"].iloc[-(self.lookback + 1):-1].mean()
        current_close = df["close"].iloc[-1]
        current_volume = df["volume"].iloc[-1]

        if (
            current_close > high_channel
            and current_volume > avg_volume * self.vol_mult
        ):
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name,
                reason=f"Breakout above {self.lookback}-period high ({high_channel:.2f})",
                reason_code="BREAKOUT_UP", price=current_close,
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        low_channel = df["low"].iloc[-(self.lookback + 1):-1].min()
        avg_volume = df["volume"].iloc[-(self.lookback + 1):-1].mean()
        current_close = df["close"].iloc[-1]
        current_volume = df["volume"].iloc[-1]

        if (
            current_close < low_channel
            and current_volume > avg_volume * self.vol_mult
        ):
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name,
                reason=f"Breakdown below {self.lookback}-period low ({low_channel:.2f})",
                reason_code="BREAKOUT_DOWN", price=current_close,
                order_type=OrderType.MARKET,
            )
        return None