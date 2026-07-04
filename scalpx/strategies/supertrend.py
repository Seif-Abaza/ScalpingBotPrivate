"""SuperTrend strategy."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.trend import SuperTrend as STIndicator
from scalpx.core.types import OrderSide, OrderType, Signal


class SuperTrendStrategy(BaseStrategy):
    name = "supertrend"
    description = "Buy on SuperTrend bullish flip, sell on bearish flip."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.atr_period = self.params.get("atr_period", 10)
        self.multiplier = self.params.get("multiplier", 3.0)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = STIndicator(self.atr_period, self.multiplier).calculate(df)
        direction = result["supertrend_direction"]

        if direction.iloc[-1] == 1 and direction.iloc[-2] == -1:
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name, reason="SuperTrend flipped bullish",
                reason_code="ST_FLIP_UP", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = STIndicator(self.atr_period, self.multiplier).calculate(df)
        direction = result["supertrend_direction"]

        if direction.iloc[-1] == -1 and direction.iloc[-2] == 1:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name, reason="SuperTrend flipped bearish",
                reason_code="ST_FLIP_DOWN", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None