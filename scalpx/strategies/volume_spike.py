"""Volume Spike Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class VolumeSpikeStrategy(StrategyBase):
    """Detects volume anomalies and trades in the direction of the spike.

    A volume spike is defined as current volume > multiplier * average volume.
    Direction is determined by candle direction (bullish/bearish candle).
    """

    name = "Volume Spike"
    strategy_id = "volume_spike"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        spike_mult = self.params.get("spike_multiplier", 2.5)
        lookback = self.params.get("lookback", 20)

        if "volume" not in df.columns:
            return SignalResult.hold(self.name, "No volume data")

        vol_now = safe_val(df["volume"], -1)
        if vol_now is None:
            return SignalResult.hold(self.name, "NaN volume")

        avg_vol = df["volume"].iloc[-lookback:].mean()
        if pd.isna(avg_vol) or avg_vol == 0:
            return SignalResult.hold(self.name, "Zero avg volume")

        vol_ratio = vol_now / avg_vol

        if vol_ratio < spike_mult:
            return SignalResult.hold(self.name, f"Volume ratio {vol_ratio:.2f}x < {spike_mult}x threshold")

        close = safe_val(df["close"], -1)
        open_price = safe_val(df["open"], -1) if "open" in df.columns else None
        if close is None or open_price is None:
            return SignalResult.hold(self.name, "Missing OHLC data")

        # Direction from candle body
        bullish = close > open_price
        conf = 55 + min(30, int((vol_ratio - spike_mult) * 10))

        # RSI confirmation
        rsi = safe_val(df["rsi"], -1) if "rsi" in df.columns else None
        if rsi is not None:
            if bullish and rsi < 60:
                conf += 10
            elif not bullish and rsi > 40:
                conf += 10

        if bullish:
            return SignalResult(Direction.BUY, min(90, conf),
                f"Volume spike {vol_ratio:.1f}x avg (bullish candle)", self.name)
        else:
            return SignalResult(Direction.SELL, min(90, conf),
                f"Volume spike {vol_ratio:.1f}x avg (bearish candle)", self.name)
