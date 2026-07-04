"""MACD strategy."""

from __future__ import annotations

from typing import Any, Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.momentum import MACD as MACDIndicator
from scalpx.core.types import OrderSide, OrderType, Signal


class MACDStrategy(BaseStrategy):
    name = "macd"
    description = "Buy on MACD bullish crossover, sell on bearish crossover."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.fast = self.params.get("fast_period", 12)
        self.slow = self.params.get("slow_period", 26)
        self.signal_p = self.params.get("signal_period", 9)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = MACDIndicator(self.fast, self.slow, self.signal_p).calculate(df)
        macd = result["macd_line"]
        signal = result["macd_signal"]

        if macd.iloc[-1] > signal.iloc[-1] and macd.iloc[-2] <= signal.iloc[-2]:
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name, reason="MACD bullish crossover",
                reason_code="MACD_CROSS_UP", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = MACDIndicator(self.fast, self.slow, self.signal_p).calculate(df)
        macd = result["macd_line"]
        signal = result["macd_signal"]

        if macd.iloc[-1] < signal.iloc[-1] and macd.iloc[-2] >= signal.iloc[-2]:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name, reason="MACD bearish crossover",
                reason_code="MACD_CROSS_DOWN", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None