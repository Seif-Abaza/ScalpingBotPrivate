"""Mean Reversion Strategy."""

from __future__ import annotations
import pandas as pd
import numpy as np
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class MeanReversionStrategy(StrategyBase):
    """Statistical mean reversion using z-score.

    Buys when price is significantly below the mean (z < -threshold),
    sells when significantly above (z > threshold).
    """

    name = "Mean Reversion"
    strategy_id = "mean_reversion"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        z_threshold = self.params.get("z_threshold", 2.0)
        lookback = self.params.get("lookback", 50)

        if len(df) < lookback:
            return SignalResult.hold(self.name, f"Need {lookback} candles")

        close = safe_val(df["close"], -1)
        if close is None:
            return SignalResult.hold(self.name, "No close price")

        # Calculate z-score
        prices = df["close"].iloc[-lookback:].dropna()
        if len(prices) < 20:
            return SignalResult.hold(self.name, "Insufficient data for z-score")

        mean = prices.mean()
        std = prices.std()
        if std == 0:
            return SignalResult.hold(self.name, "Zero std deviation")

        z_score = (close - mean) / std

        # RSI for confirmation
        rsi = safe_val(df["rsi"], -1) if "rsi" in df.columns else None

        if z_score < -z_threshold:
            conf = 55 + min(30, int(abs(z_score - z_threshold) * 15))
            if rsi is not None and rsi < 35:
                conf += 10
            return SignalResult(Direction.BUY, min(90, conf),
                f"Mean reversion BUY: z={z_score:.2f}, mean={mean:.4f}, RSI={rsi:.1f if rsi else 'N/A'}", self.name)

        if z_score > z_threshold:
            conf = 55 + min(30, int(abs(z_score - z_threshold) * 15))
            if rsi is not None and rsi > 65:
                conf += 10
            return SignalResult(Direction.SELL, min(90, conf),
                f"Mean reversion SELL: z={z_score:.2f}, mean={mean:.4f}, RSI={rsi:.1f if rsi else 'N/A'}", self.name)

        return SignalResult.hold(self.name, f"z-score={z_score:.2f} within threshold")
