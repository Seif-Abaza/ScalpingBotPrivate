"""Dollar-Cost Averaging strategy."""

from __future__ import annotations

import logging
from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.core.types import OrderSide, OrderType, Signal

logger = logging.getLogger("scalpx.strategy.dca")


class DCAStrategy(BaseStrategy):
    name = "dca"
    description = "DCA with increasing size on price drops."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.initial_amount = self.params.get("initial_buy_amount", 100)
        self.multiplier = self.params.get("dca_amount_multiplier", 1.5)
        self.max_orders = self.params.get("max_dca_orders", 5)
        self.deviation = self.params.get("dca_deviation_percent", 1.5)
        self._dca_levels: dict[str, list[float]] = {}

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        close = df["close"].iloc[-1]
        levels = self._dca_levels.get(symbol, [])

        if not levels:
            # First entry
            self._dca_levels[symbol] = [close]
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name, reason="DCA initial entry",
                reason_code="DCA_INITIAL", price=close,
                amount=self.initial_amount,
                order_type=OrderType.MARKET,
            )

        last_entry = levels[-1]
        drop_pct = ((last_entry - close) / last_entry) * 100

        if drop_pct >= self.deviation and len(levels) < self.max_orders:
            level_amount = self.initial_amount * (self.multiplier ** len(levels))
            self._dca_levels[symbol].append(close)
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name,
                reason=f"DCA level {len(levels)}: price dropped {drop_pct:.2f}%",
                reason_code=f"DCA_LEVEL_{len(levels)}",
                price=close, amount=level_amount,
                order_type=OrderType.MARKET,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        return None  # DCA typically held long-term