"""EMA Cross strategy."""

from __future__ import annotations

from typing import Any, Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.trend import EMA
from scalpx.core.types import OrderSide, OrderType, Signal


class EMACrossStrategy(BaseStrategy):
    name = "ema_cross"
    description = "Buy when fast EMA crosses above slow EMA, sell on cross below."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.fast_period = self.params.get("fast_period", 9)
        self.slow_period = self.params.get("slow_period", 21)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        ema_fast = EMA(self.fast_period).calculate(df)
        ema_slow = EMA(self.slow_period).calculate(df)

        fast_col = f"ema_{self.fast_period}"
        slow_col = f"ema_{self.slow_period}"

        # Cross above: current fast > slow AND previous fast <= slow
        if (
            ema_fast[fast_col].iloc[-1] > ema_slow[slow_col].iloc[-1]
            and ema_fast[fast_col].iloc[-2] <= ema_slow[slow_col].iloc[-2]
        ):
            return Signal(
                symbol=symbol,
                side=OrderSide.BUY,
                strength=1.0,
                strategy=self.name,
                reason=f"EMA {self.fast_period} crossed above EMA {self.slow_period}",
                reason_code="EMA_CROSS_UP",
                price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        ema_fast = EMA(self.fast_period).calculate(df)
        ema_slow = EMA(self.slow_period).calculate(df)

        fast_col = f"ema_{self.fast_period}"
        slow_col = f"ema_{self.slow_period}"

        if (
            ema_fast[fast_col].iloc[-1] < ema_slow[slow_col].iloc[-1]
            and ema_fast[fast_col].iloc[-2] >= ema_slow[slow_col].iloc[-2]
        ):
            return Signal(
                symbol=symbol,
                side=OrderSide.SELL,
                strength=1.0,
                strategy=self.name,
                reason=f"EMA {self.fast_period} crossed below EMA {self.slow_period}",
                reason_code="EMA_CROSS_DOWN",
                price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None