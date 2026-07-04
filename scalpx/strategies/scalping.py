"""Multi-indicator Scalping Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class ScalpingStrategy(StrategyBase):
    """Fast scalping with RSI + EMA + volume confirmation.

    Uses short-period RSI and fast/slow EMA for quick entries.
    Requires volume confirmation for higher-quality signals.
    """

    name = "Scalping"
    strategy_id = "scalping"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        rsi_period = self.params.get("rsi_period", 7)
        ema_fast = self.params.get("ema_fast", 5)
        ema_slow = self.params.get("ema_slow", 13)

        rsi_col = f"rsi_{rsi_period}" if rsi_period != 14 else "rsi"
        if rsi_col not in df.columns and "rsi" in df.columns:
            rsi_col = "rsi"
        if rsi_col not in df.columns:
            return SignalResult.hold(self.name, f"Missing RSI column")

        fc = f"ema_{ema_fast}"
        sc = f"ema_{ema_slow}"
        if fc not in df.columns or sc not in df.columns:
            return SignalResult.hold(self.name, f"Missing EMA columns {fc}/{sc}")

        rsi = safe_val(df[rsi_col], -1)
        rsi_prev = safe_val(df[rsi_col], -2)
        ef = safe_val(df[fc], -1)
        es = safe_val(df[sc], -1)
        ef_prev = safe_val(df[fc], -2)
        es_prev = safe_val(df[sc], -2)
        close = safe_val(df["close"], -1)

        if any(v is None for v in [rsi, rsi_prev, ef, es, ef_prev, es_prev, close]):
            return SignalResult.hold(self.name, "NaN values")

        from scalpx.strategies.base import check_volume, crossed_above, crossed_below

        # Buy: EMA cross up + RSI turning up from oversold
        if crossed_above(ef, ef_prev, es, es_prev) and rsi > rsi_prev and rsi < 50:
            conf = 55
            if rsi < 30:
                conf += 15
            if check_volume(df, 1.2):
                conf += 15
            return SignalResult(Direction.BUY, min(90, conf),
                f"Scalp BUY: EMA {ema_fast}/{ema_slow} cross, RSI={rsi:.1f}", self.name)

        # Sell: EMA cross down + RSI turning down from overbought
        if crossed_below(ef, ef_prev, es, es_prev) and rsi < rsi_prev and rsi > 50:
            conf = 55
            if rsi > 70:
                conf += 15
            if check_volume(df, 1.2):
                conf += 15
            return SignalResult(Direction.SELL, min(90, conf),
                f"Scalp SELL: EMA {ema_fast}/{ema_slow} cross, RSI={rsi:.1f}", self.name)

        return SignalResult.hold(self.name, f"No scalp signal (RSI={rsi:.1f})")
