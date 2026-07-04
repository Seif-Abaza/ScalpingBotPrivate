"""Bollinger Bands Bounce/Breakout Strategy."""

from __future__ import annotations
import pandas as pd
from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class BollingerStrategy(StrategyBase):
    """Bollinger Bands bounce (mean reversion) and breakout signals.

    Bounce: Buy at lower band, sell at upper band.
    Breakout: Buy on upper band break with volume, sell on lower band break.
    """

    name = "Bollinger Bands"
    strategy_id = "bollinger"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        required = ["bb_upper", "bb_middle", "bb_lower", "bb_pctb"]
        for c in required:
            if c not in df.columns:
                return SignalResult.hold(self.name, f"Missing column: {c}")

        close = safe_val(df["close"], -1)
        bb_u = safe_val(df["bb_upper"], -1)
        bb_m = safe_val(df["bb_middle"], -1)
        bb_l = safe_val(df["bb_lower"], -1)
        pctb = safe_val(df["bb_pctb"], -1)
        pctb_prev = safe_val(df["bb_pctb"], -2)

        if any(v is None for v in [close, bb_u, bb_m, bb_l, pctb, pctb_prev]):
            return SignalResult.hold(self.name, "NaN in BB values")

        bb_width = safe_val(df.get("bb_width", pd.Series()), -1) or 0
        mode = self.params.get("mode", "bounce")  # bounce | breakout

        if mode == "bounce":
            # Buy: price near lower band and turning up
            if pctb < 0.1 and pctb > pctb_prev:
                conf = 60 + min(25, int((0.1 - pctb) * 200))
                return SignalResult(Direction.BUY, min(90, conf),
                    f"BB bounce: %B={pctb:.3f} turning up from lower band", self.name)
            # Sell: price near upper band and turning down
            if pctb > 0.9 and pctb < pctb_prev:
                conf = 60 + min(25, int((pctb - 0.9) * 200))
                return SignalResult(Direction.SELL, min(90, conf),
                    f"BB bounce: %B={pctb:.3f} turning down from upper band", self.name)
        else:
            # Breakout: price breaks band with expansion
            if close > bb_u and pctb > 1.0 and pctb_prev <= 1.0:
                conf = 55 + min(30, int(bb_width * 100))
                return SignalResult(Direction.BUY, min(90, conf),
                    f"BB breakout above upper (width={bb_width:.4f})", self.name)
            if close < bb_l and pctb < 0.0 and pctb_prev >= 0.0:
                conf = 55 + min(30, int(bb_width * 100))
                return SignalResult(Direction.SELL, min(90, conf),
                    f"BB breakout below lower (width={bb_width:.4f})", self.name)

        return SignalResult.hold(self.name, f"No BB signal (%B={pctb:.3f})")
