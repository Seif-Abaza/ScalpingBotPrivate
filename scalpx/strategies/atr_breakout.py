"""ATR Breakout strategy."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.volatility import ATR
from scalpx.core.types import OrderSide, OrderType, Signal


class ATRBreakoutStrategy(BaseStrategy):
    name = "atr_breakout"
    description = "Enter when price breaks ATR-based levels."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.atr_period = self.params.get("atr_period", 14)
        self.multiplier = self.params.get("multiplier", 1.5)
        self.lookback = self.params.get("lookback", 20)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        atr_result = ATR(self.atr_period).calculate(df)
        atr_val = atr_result["atr"].iloc[-1]

        prev_high = df["high"].iloc[-(self.lookback + 1):-1].max()
        breakout_level = prev_high + (atr_val * self.multiplier)

        if df["close"].iloc[-1] > breakout_level:
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name,
                reason=f"ATR breakout above {breakout_level:.2f} (ATR={atr_val:.2f})",
                reason_code="ATR_BREAKOUT_UP",
                price=df["close"].iloc[-1],
                stop_loss=df["close"].iloc[-1] - (atr_val * self.multiplier),
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        atr_result = ATR(self.atr_period).calculate(df)
        atr_val = atr_result["atr"].iloc[-1]

        prev_low = df["low"].iloc[-(self.lookback + 1):-1].min()
        breakdown_level = prev_low - (atr_val * self.multiplier)

        if df["close"].iloc[-1] < breakdown_level:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name,
                reason=f"ATR breakdown below {breakdown_level:.2f} (ATR={atr_val:.2f})",
                reason_code="ATR_BREAKOUT_DOWN",
                price=df["close"].iloc[-1],
                stop_loss=df["close"].iloc[-1] + (atr_val * self.multiplier),
                order_type=OrderType.MARKET,
            )
        return None