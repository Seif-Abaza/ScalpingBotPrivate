"""Breakout Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class BreakoutStrategy(StrategyBase):
    """Support/resistance breakout with volume confirmation.

    Identifies breakout from recent high/low with volume surge confirmation.
    """

    name = "Breakout"
    strategy_id = "breakout"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        lookback = self.params.get("lookback", 20)
        confirm_candles = self.params.get("confirmation_candles", 2)
        vol_mult = self.params.get("volume_multiplier", 1.5)

        if len(df) < lookback + confirm_candles:
            return SignalResult.hold(self.name, "Insufficient data")

        close = safe_val(df["close"], -1)
        if close is None:
            return SignalResult.hold(self.name, "No close price")

        # Calculate recent high/low
        recent = df.iloc[-(lookback + 1):-1]
        recent_high = recent["high"].max()
        recent_low = recent["low"].min()

        # Volume check
        from scalpx.strategies.base import check_volume
        vol_ok = check_volume(df, vol_mult)

        # Breakout above resistance
        if close > recent_high:
            # Confirm with multiple candles
            above_count = sum(1 for i in range(confirm_candles)
                            if safe_val(df["close"], -(i + 1)) is not None
                            and safe_val(df["close"], -(i + 1)) > recent_high)
            if above_count == 0:  # Just broke out
                conf = 55
                if vol_ok:
                    conf += 20
                breakout_pct = (close - recent_high) / recent_high * 100
                conf += min(15, int(breakout_pct * 10))
                return SignalResult(Direction.BUY, min(90, conf),
                    f"Breakout above {recent_high:.4f} ({breakout_pct:.2f}%), vol={'ok' if vol_ok else 'low'}", self.name)

        # Breakdown below support
        if close < recent_low:
            below_count = sum(1 for i in range(confirm_candles)
                            if safe_val(df["close"], -(i + 1)) is not None
                            and safe_val(df["close"], -(i + 1)) < recent_low)
            if below_count == 0:
                conf = 55
                if vol_ok:
                    conf += 20
                breakout_pct = (recent_low - close) / recent_low * 100
                conf += min(15, int(breakout_pct * 10))
                return SignalResult(Direction.SELL, min(90, conf),
                    f"Breakdown below {recent_low:.4f} ({breakout_pct:.2f}%), vol={'ok' if vol_ok else 'low'}", self.name)

        return SignalResult.hold(self.name, f"No breakout (range={recent_low:.4f}-{recent_high:.4f})")
