"""DCA (Dollar-Cost Averaging) Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class DCAStrategy(StrategyBase):
    """Dollar-cost averaging on dips with safety orders.

    Places base order, then safety orders at increasing price deviations.
    Each safety order is larger by the multiplier factor.
    """

    name = "DCA"
    strategy_id = "dca"

    def __init__(self, params=None):
        super().__init__(params)
        self._safety_order_count: int = 0
        self._last_entry_price: float | None = None

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        close = safe_val(df["close"], -1)
        if close is None:
            return SignalResult.hold(self.name, "No close price")

        max_safety = self.params.get("max_safety_orders", 3)
        deviation_pct = self.params.get("price_deviation_pct", 1.0)

        # Initial/base order
        if self._last_entry_price is None:
            self._last_entry_price = close
            self._safety_order_count = 0
            return SignalResult(Direction.BUY, 60, "DCA base order", self.name)

        # Check for safety order trigger
        drop_pct = (self._last_entry_price - close) / self._last_entry_price * 100

        if drop_pct >= deviation_pct * (self._safety_order_count + 1) and self._safety_order_count < max_safety:
            self._safety_order_count += 1
            self._last_entry_price = close  # Update average
            multiplier = self.params.get("multiplier", 1.5)
            conf = 55 + min(25, int(drop_pct * 5))
            return SignalResult(Direction.BUY, min(85, conf),
                f"DCA safety order #{self._safety_order_count} (drop={drop_pct:.2f}%, mult={multiplier}x)", self.name)

        # Reset after recovery (price above average by take-profit %)
        if self._last_entry_price and close > self._last_entry_price * 1.02:
            self._safety_order_count = 0
            self._last_entry_price = None

        return SignalResult.hold(self.name, f"No DCA trigger (drop={drop_pct:.2f}%)")
