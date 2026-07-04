"""ATR Breakout Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class ATRBreakoutStrategy(StrategyBase):
    """ATR-based breakout detection.

    Identifies when price moves more than ATR * multiplier from the recent
    close, indicating a potential breakout with momentum.
    """

    name = "ATR Breakout"
    strategy_id = "atr_breakout"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "atr" not in df.columns:
            return SignalResult.hold(self.name, "Missing 'atr' column")

        atr_period = self.params.get("atr_period", 14)
        atr_mult = self.params.get("atr_multiplier", 1.5)
        confirm = self.params.get("confirmation_candles", 1)

        atr = safe_val(df["atr"], -1)
        close = safe_val(df["close"], -1)
        close_prev = safe_val(df["close"], -(confirm + 1))

        if any(v is None for v in [atr, close, close_prev]):
            return SignalResult.hold(self.name, "NaN values")

        if atr <= 0:
            return SignalResult.hold(self.name, "Zero ATR")

        move = close - close_prev
        threshold = atr * atr_mult

        # Volume confirmation
        from scalpx.strategies.base import check_volume
        vol_ok = check_volume(df, 1.3)

        if move > threshold:
            conf = 55 + min(25, int((move / threshold - 1) * 30))
            if vol_ok:
                conf += 15
            return SignalResult(Direction.BUY, min(90, conf),
                f"ATR breakout up: move={move:.4f} > threshold={threshold:.4f} ({atr_mult}x ATR), vol={'ok' if vol_ok else 'low'}", self.name)

        if move < -threshold:
            conf = 55 + min(25, int((abs(move) / threshold - 1) * 30))
            if vol_ok:
                conf += 15
            return SignalResult(Direction.SELL, min(90, conf),
                f"ATR breakout down: move={move:.4f} > threshold={threshold:.4f} ({atr_mult}x ATR), vol={'ok' if vol_ok else 'low'}", self.name)

        return SignalResult.hold(self.name, f"Move {move:.4f} within ATR threshold {threshold:.4f}")
