"""SuperTrend Momentum Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class SuperTrendMomentum(StrategyBase):
    """SuperTrend direction flip with distance-based confidence."""

    name = "SuperTrend Momentum"
    strategy_id = "supertrend_momentum"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        p = self.params.get("period", 10)
        m = self.params.get("multiplier", 3.0)
        col = f"supertrend_dir_{p}_{m}"
        val_col = f"supertrend_{p}_{m}"

        if col not in df.columns:
            return SignalResult.hold(self.name, f"Missing column: {col}")

        dc = safe_val(df[col], -1)
        dp = safe_val(df[col], -2)
        if dc is None or dp is None:
            return SignalResult.hold(self.name, "NaN in SuperTrend direction")

        dist_pct = 0
        if val_col in df.columns:
            st_val = safe_val(df[val_col], -1)
            close = safe_val(df["close"], -1)
            if st_val and close and st_val > 0:
                dist_pct = abs(close - st_val) / st_val * 100

        dist_score = min(25, int(dist_pct * 5))

        if dc == 1 and dp == -1:
            return SignalResult(Direction.BUY, 60 + dist_score,
                f"SuperTrend flipped bullish (dist={dist_pct:.2f}%)", self.name)
        if dc == -1 and dp == 1:
            return SignalResult(Direction.SELL, 60 + dist_score,
                f"SuperTrend flipped bearish (dist={dist_pct:.2f}%)", self.name)

        return SignalResult.hold(self.name, f"SuperTrend direction={dc}")
