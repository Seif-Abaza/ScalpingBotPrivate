"""MACD Momentum — Scalping-optimized."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class MACDMomentum(StrategyBase):
    """MACD histogram zero-cross with magnitude and velocity checks."""

    name = "MACD Momentum"
    strategy_id = "macd_momentum"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "macd_hist" not in df.columns:
            return SignalResult.hold(self.name, "Missing 'macd_hist' column")

        h = safe_val(df["macd_hist"], -1)
        hp = safe_val(df["macd_hist"], -2)
        if h is None or hp is None:
            return SignalResult.hold(self.name, "NaN in MACD histogram")

        min_magnitude = self.params.get("min_histogram_magnitude", 0)
        if min_magnitude > 0 and abs(h) < min_magnitude and abs(hp) < min_magnitude:
            return SignalResult.hold(self.name, f"Histogram magnitude below threshold — noise")

        velocity = abs(h - hp)

        if h > 0 and hp <= 0:
            macd_confirm = True
            if "macd" in df.columns and "macd_signal" in df.columns:
                macd_val = safe_val(df["macd"], -1)
                sig_val = safe_val(df["macd_signal"], -1)
                if macd_val is not None and sig_val is not None:
                    macd_confirm = macd_val > sig_val
            conf = 55 + min(30, int(velocity * 1000))
            reason = "MACD histogram crossed above zero"
            if not macd_confirm:
                conf -= 15
                reason += " (MACD line weak)"
            return SignalResult(Direction.BUY, min(90, conf), reason, self.name)

        if h < 0 and hp >= 0:
            macd_confirm = True
            if "macd" in df.columns and "macd_signal" in df.columns:
                macd_val = safe_val(df["macd"], -1)
                sig_val = safe_val(df["macd_signal"], -1)
                if macd_val is not None and sig_val is not None:
                    macd_confirm = macd_val < sig_val
            conf = 55 + min(30, int(velocity * 1000))
            reason = "MACD histogram crossed below zero"
            if not macd_confirm:
                conf -= 15
                reason += " (MACD line weak)"
            return SignalResult(Direction.SELL, min(90, conf), reason, self.name)

        return SignalResult.hold(self.name, "No MACD histogram crossover")
