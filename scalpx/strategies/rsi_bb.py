"""RSI + Bollinger Bands Mean Reversion."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class RSIBBReversion(StrategyBase):
    """RSI + Bollinger Bands mean reversion with RSI turning confirmation."""

    name = "RSI + BB Reversion"
    strategy_id = "rsi_reversion"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "rsi" not in df.columns:
            return SignalResult.hold(self.name, "Missing 'rsi' column")

        rsi = safe_val(df["rsi"], -1)
        rsi_p = safe_val(df["rsi"], -2)
        if rsi is None or rsi_p is None:
            return SignalResult.hold(self.name, "NaN in RSI values")

        lo = self.params.get("oversold", 30)
        hi = self.params.get("overbought", 70)

        if "bb_lower" not in df.columns or "bb_upper" not in df.columns:
            return SignalResult.hold(self.name, "Missing BB columns")

        bl = safe_val(df["bb_lower"], -1)
        bu = safe_val(df["bb_upper"], -1)
        close = safe_val(df["close"], -1)
        if any(v is None for v in [bl, bu, close]):
            return SignalResult.hold(self.name, "NaN in BB/close values")

        bb_range = bu - bl
        if bb_range <= 0:
            return SignalResult.hold(self.name, "Invalid BB range")

        proximity_pct = self.params.get("bb_proximity_pct", 0.8)
        near_lower = close <= bl * (1 + proximity_pct / 100)
        near_upper = close >= bu * (1 - proximity_pct / 100)

        rsi_turning_up = rsi > lo and rsi_p <= lo
        rsi_turning_down = rsi < hi and rsi_p >= hi

        if rsi_turning_up and near_lower:
            rsi_score = max(0, (lo - rsi_p) * 2)
            bb_score = int((1 - (close - bl) / bb_range) * 30) if close >= bl else 30
            conf = 50 + rsi_score + bb_score
            return SignalResult(Direction.BUY, min(95, conf),
                f"RSI turning up {rsi_p:.1f}→{rsi:.1f} near BB lower", self.name)

        if rsi_turning_down and near_upper:
            rsi_score = max(0, (rsi_p - hi) * 2)
            bb_score = int((close - bl) / bb_range * 30) if bu >= close else 30
            conf = 50 + rsi_score + bb_score
            return SignalResult(Direction.SELL, min(95, conf),
                f"RSI turning down {rsi_p:.1f}→{rsi:.1f} near BB upper", self.name)

        return SignalResult.hold(self.name, f"RSI={rsi:.1f} | No reversal pattern")
