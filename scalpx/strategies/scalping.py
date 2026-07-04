"""Pure scalping strategy — tight spread capture."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.momentum import RSI
from scalpx.indicators.volatility import BollingerBands
from scalpx.core.types import OrderSide, OrderType, Signal

logger = logging.getLogger("scalpx.strategy.scalping")


class ScalpingStrategy(BaseStrategy):
    name = "scalping"
    description = "Quick scalps on short timeframes using BB + RSI."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.spread_target = self.params.get("spread_target", 0.1)
        self.max_hold = self.params.get("max_hold_seconds", 300)
        self._entries: dict[str, datetime] = {}

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        bb = BollingerBands(20, 2.0).calculate(df)
        rsi = RSI(14).calculate(df)

        close = df["close"].iloc[-1]
        bb_lower = bb["bb_lower"].iloc[-1]
        rsi_val = rsi["rsi"].iloc[-1]

        if close <= bb_lower and rsi_val < 35:
            self._entries[symbol] = datetime.now(timezone.utc)
            return Signal(
                symbol=symbol, side=OrderSide.BUY, strength=1.0,
                strategy=self.name,
                reason=f"Scalp buy: BB lower touch, RSI={rsi_val:.1f}",
                reason_code="SCALP_BUY", price=close,
                order_type=OrderType.LIMIT,
                take_profit=close * (1 + self.spread_target / 100),
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        bb = BollingerBands(20, 2.0).calculate(df)
        rsi = RSI(14).calculate(df)

        close = df["close"].iloc[-1]
        bb_upper = bb["bb_upper"].iloc[-1]
        rsi_val = rsi["rsi"].iloc[-1]

        if close >= bb_upper and rsi_val > 65:
            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name,
                reason=f"Scalp sell: BB upper touch, RSI={rsi_val:.1f}",
                reason_code="SCALP_SELL", price=close,
                order_type=OrderType.LIMIT,
            )

        # Time-based exit
        if symbol in self._entries:
            held = (datetime.now(timezone.utc) - self._entries[symbol]).total_seconds()
            if held > self.max_hold:
                return Signal(
                    symbol=symbol, side=OrderSide.SELL, strength=0.5,
                    strategy=self.name,
                    reason=f"Max hold time exceeded ({held:.0f}s)",
                    reason_code="SCALP_TIMEOUT", price=close,
                    order_type=OrderType.MARKET,
                )
        return None