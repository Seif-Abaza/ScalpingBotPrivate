"""Bollinger Bands strategy."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.volatility import BollingerBands as BBIndicator
from scalpx.core.types import OrderSide, OrderType, Signal


class BollingerStrategy(BaseStrategy):
    name = "bollinger"
    description = "Buy at lower band, sell at upper band (mean reversion)."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.period = self.params.get("period", 20)
        self.std_dev = self.params.get("std_dev", 2.0)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = BBIndicator(self.period, self.std_dev).calculate(df)
        close = df["close"].iloc[-1]
        lower = result["bb_lower"].iloc[-1]

        if close <= lower:
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name, reason="Price touched lower Bollinger Band",
                reason_code="BB_LOWER_TOUCH", price=close,
                order_type=OrderType.LIMIT,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = BBIndicator(self.period, self.std_dev).calculate(df)
        close = df["close"].iloc[-1]
        upper = result["bb_upper"].iloc[-1]

        if close >= upper:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name, reason="Price touched upper Bollinger Band",
                reason_code="BB_UPPER_TOUCH", price=close,
                order_type=OrderType.LIMIT,
            )
        return None