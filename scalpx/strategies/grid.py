"""Grid trading strategy."""

from __future__ import annotations

import logging
from typing import Any, Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.indicators.volatility import ATR
from scalpx.core.types import OrderSide, OrderType, Signal, OrderRequest, TimeInForce

logger = logging.getLogger("scalpx.strategy.grid")


class GridStrategy(BaseStrategy):
    name = "grid"
    description = "Place a grid of buy/sell limit orders around the current price."

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.grid_count = self.params.get("grid_count", 10)
        self.spacing_pct = self.params.get("grid_spacing_percent", 0.5)
        self._active_grids: dict[str, list[str]] = {}

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        """Grid strategy doesn't use standard signals — it manages grid orders."""
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        return None

    async def on_tick(self, symbol: str) -> None:
        """Manage grid orders."""
        if not self.enabled:
            return

        if symbol in self._active_grids and self._active_grids[symbol]:
            return  # Grid already active

        try:
            ticker = await self.exchange.get_ticker(symbol)
            mid_price = ticker.mid
            half_grid = self.grid_count // 2

            for i in range(-half_grid, half_grid + 1):
                if i == 0:
                    continue
                offset = mid_price * (self.spacing_pct / 100) * i
                price = mid_price + offset
                side = OrderSide.BUY if i < 0 else OrderSide.SELL

                request = OrderRequest(
                    symbol=symbol,
                    side=side,
                    order_type=OrderType.LIMIT,
                    amount=1.0,  # Should be calculated from investment config
                    price=round(price, 2),
                    time_in_force=TimeInForce.GTC,
                    strategy=self.name,
                    reason=f"Grid order level {i}",
                    reason_code=f"GRID_LEVEL_{i}",
                )
                order = await self.exchange.place_order(request)
                if order:
                    self._active_grids.setdefault(symbol, []).append(order.id)
                    logger.info("Grid %s order placed @ %.2f", side.value, price)

        except Exception as e:
            logger.error("Grid strategy error for %s: %s", symbol, e)