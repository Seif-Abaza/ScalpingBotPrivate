"""RSI strategy."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.momentum import RSI as RSIIndicator
from scalpx.core.types import OrderSide, OrderType, Signal


class RSIStrategy(BaseStrategy):
    name = "rsi"
    description = "Buy when RSI drops below oversold, sell when above overbought."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.period = self.params.get("period", 14)
        self.oversold = self.params.get("oversold", 30)
        self.overbought = self.params.get("overbought", 70)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = RSIIndicator(self.period).calculate(df)
        rsi_val = result["rsi"].iloc[-1]
        prev_rsi = result["rsi"].iloc[-2]

        if rsi_val < self.oversold and prev_rsi >= self.oversold:
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name, reason=f"RSI={rsi_val:.1f} < {self.oversold}",
                reason_code="RSI_OVERSOLD", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = RSIIndicator(self.period).calculate(df)
        rsi_val = result["rsi"].iloc[-1]
        prev_rsi = result["rsi"].iloc[-2]

        if rsi_val > self.overbought and prev_rsi <= self.overbought:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name, reason=f"RSI={rsi_val:.1f} > {self.overbought}",
                reason_code="RSI_OVERBOUGHT", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None