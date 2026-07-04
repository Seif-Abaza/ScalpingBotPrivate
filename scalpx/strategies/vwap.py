"""VWAP strategy."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.trend import VWAPIndicator
from scalpx.core.types import OrderSide, OrderType, Signal


class VWAPStrategy(BaseStrategy):
    name = "vwap"
    description = "Buy below VWAP, sell above VWAP."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = VWAPIndicator().calculate(df)
        close = df["close"].iloc[-1]
        vwap = result["vwap"].iloc[-1]
        prev_close = df["close"].iloc[-2]
        prev_vwap = result["vwap"].iloc[-2]

        if close > vwap and prev_close <= prev_vwap:
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name, reason="Price crossed above VWAP",
                reason_code="VWAP_CROSS_UP", price=close,
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        result = VWAPIndicator().calculate(df)
        close = df["close"].iloc[-1]
        vwap = result["vwap"].iloc[-1]
        prev_close = df["close"].iloc[-2]
        prev_vwap = result["vwap"].iloc[-2]

        if close < vwap and prev_close >= prev_vwap:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name, reason="Price crossed below VWAP",
                reason_code="VWAP_CROSS_DOWN", price=close,
                order_type=OrderType.MARKET,
            )
        return None