"""VWAP Pullback Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class VWAPPullback(StrategyBase):
    """VWAP crossover with EMA confirmation."""

    name = "VWAP Pullback"
    strategy_id = "vwap_pullback"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "vwap" not in df.columns:
            return SignalResult.hold(self.name, "Missing 'vwap' column")

        close_now = safe_val(df["close"], -1)
        close_prev = safe_val(df["close"], -2)
        vwap_now = safe_val(df["vwap"], -1)
        if any(v is None for v in [close_now, close_prev, vwap_now]):
            return SignalResult.hold(self.name, "NaN in close/VWAP values")

        ema_col = self.params.get("ema_col", "ema_9")
        ema_val = safe_val(df[ema_col], -1) if ema_col in df.columns else vwap_now
        if ema_val is None:
            ema_val = vwap_now

        vwap_dist_pct = abs(close_now - vwap_now) / vwap_now * 100 if vwap_now else 0

        if close_now > vwap_now and close_prev <= vwap_now and ema_val > vwap_now:
            conf = 55 + min(25, int(vwap_dist_pct * 10))
            return SignalResult(Direction.BUY, min(85, conf),
                f"Price crossed above VWAP ({vwap_now:.4f}), EMA confirms", self.name)

        if close_now < vwap_now and close_prev >= vwap_now and ema_val < vwap_now:
            conf = 55 + min(25, int(vwap_dist_pct * 10))
            return SignalResult(Direction.SELL, min(85, conf),
                f"Price crossed below VWAP ({vwap_now:.4f}), EMA confirms", self.name)

        return SignalResult.hold(self.name, "No VWAP crossover")
