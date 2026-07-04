"""Volume Spike strategy."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.core.types import OrderSide, OrderType, Signal


class VolumeSpikeStrategy(BaseStrategy):
    name = "volume_spike"
    description = "Enter on volume spikes with price confirmation."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.vol_mult = self.params.get("volume_multiplier", 2.0)
        self.lookback = self.params.get("lookback", 20)
        self.price_change_min = self.params.get("price_change_min", 0.5)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        avg_vol = df["volume"].iloc[-(self.lookback + 1):-1].mean()
        current_vol = df["volume"].iloc[-1]
        price_change = ((df["close"].iloc[-1] - df["open"].iloc[-1]) / df["open"].iloc[-1]) * 100

        if current_vol > avg_vol * self.vol_mult and price_change > self.price_change_min:
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=min(current_vol / avg_vol, 3.0),
                strategy=self.name,
                reason=f"Volume spike {current_vol / avg_vol:.1f}x, price +{price_change:.2f}%",
                reason_code="VOL_SPIKE_UP", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        avg_vol = df["volume"].iloc[-(self.lookback + 1):-1].mean()
        current_vol = df["volume"].iloc[-1]
        price_change = ((df["open"].iloc[-1] - df["close"].iloc[-1]) / df["open"].iloc[-1]) * 100

        if current_vol > avg_vol * self.vol_mult and price_change > self.price_change_min:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=min(current_vol / avg_vol, 3.0),
                strategy=self.name,
                reason=f"Volume spike {current_vol / avg_vol:.1f}x, price -{price_change:.2f}%",
                reason_code="VOL_SPIKE_DOWN", price=df["close"].iloc[-1],
                order_type=OrderType.MARKET,
            )
        return None