"""Grid Trading Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class GridStrategy(StrategyBase):
    """Grid trading — places buy/sell orders at configurable price levels.

    Buys when price drops to a grid level, sells when price rises to next level.
    Supports configurable grid spacing, number of levels, and order sizing.
    """

    name = "Grid Trading"
    strategy_id = "grid"

    def __init__(self, params=None):
        super().__init__(params)
        self._grid_levels: list[float] = []
        self._filled_levels: set[int] = set()
        self._reference_price: float | None = None

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        close = safe_val(df["close"], -1)
        if close is None:
            return SignalResult.hold(self.name, "No close price")

        grid_levels = self.params.get("grid_levels", 5)
        spacing_pct = self.params.get("grid_spacing_pct", 0.5)

        # Initialize grid on first call
        if self._reference_price is None:
            self._reference_price = close
            self._build_grid(close, grid_levels, spacing_pct)

        # Check if price hit a grid level
        for i, level in enumerate(self._grid_levels):
            if i in self._filled_levels:
                continue
            prev_close = safe_val(df["close"], -2)
            if prev_close is None:
                continue

            # Buy signal: price drops to level from above
            if close <= level and prev_close > level:
                self._filled_levels.add(i)
                conf = 60 + min(20, int(abs(close - level) / close * 10000))
                return SignalResult(Direction.BUY, min(85, conf),
                    f"Grid buy at level {i} ({level:.4f})", self.name)

            # Sell signal: price rises to level from below
            if close >= level and prev_close < level and i > grid_levels:
                self._filled_levels.add(i)
                conf = 60 + min(20, int(abs(close - level) / close * 10000))
                return SignalResult(Direction.SELL, min(85, conf),
                    f"Grid sell at level {i} ({level:.4f})", self.name)

        # Reset grid if too many levels filled
        if len(self._filled_levels) >= grid_levels * 2 - 1:
            self._reference_price = close
            self._filled_levels.clear()
            self._build_grid(close, grid_levels, spacing_pct)

        return SignalResult.hold(self.name, "No grid level hit")

    def _build_grid(self, reference: float, levels: int, spacing_pct: float) -> None:
        """Build grid levels around reference price."""
        self._grid_levels = []
        spacing = reference * spacing_pct / 100
        # Buy levels (below reference)
        for i in range(1, levels + 1):
            self._grid_levels.append(reference - spacing * i)
        # Sell levels (above reference)
        for i in range(1, levels + 1):
            self._grid_levels.append(reference + spacing * i)
        self._grid_levels.sort()
