"""EMA Crossover (9/21) — Scalping-optimized."""

from __future__ import annotations
from typing import Dict, Optional
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val, crossed_above, crossed_below
from scalpx.core.types import Direction, SignalResult


class EMACrossover(StrategyBase):
    """EMA Crossover with spread filter and slope confirmation."""

    name = "EMA Crossover (9/21)"
    strategy_id = "ema_cross"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        fast_period = self.params.get("fast", 9)
        slow_period = self.params.get("slow", 21)
        fc, sc = f"ema_{fast_period}", f"ema_{slow_period}"

        if fc not in df.columns or sc not in df.columns:
            return SignalResult.hold(self.name, f"Missing columns: {fc}/{sc}")

        cf = safe_val(df[fc], -1)
        cs = safe_val(df[sc], -1)
        pf = safe_val(df[fc], -2)
        ps = safe_val(df[sc], -2)

        if any(v is None for v in [cf, cs, pf, ps]):
            return SignalResult.hold(self.name, "NaN in EMA values")

        price = safe_val(df["close"], -1) or 1
        spread_pct = abs(cf - cs) / price * 100
        min_spread = self.params.get("min_spread_pct", 0.05)
        if spread_pct < min_spread:
            return SignalResult.hold(self.name, f"EMA spread {spread_pct:.3f}% below {min_spread}% — choppy")

        spread_score = min(30, int(spread_pct / 0.1 * 10))

        if crossed_above(cf, pf, cs, ps):
            conf = 55 + spread_score
            return SignalResult(Direction.BUY, min(90, conf),
                f"EMA {fast_period} crossed above {slow_period} (spread={spread_pct:.3f}%)", self.name)

        if crossed_below(cf, pf, cs, ps):
            conf = 55 + spread_score
            return SignalResult(Direction.SELL, min(90, conf),
                f"EMA {fast_period} crossed below {slow_period} (spread={spread_pct:.3f}%)", self.name)

        return SignalResult.hold(self.name, "No crossover detected")
