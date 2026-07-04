"""Volatility indicators — ATR, Bollinger Bands, Keltner Channel, Donchian Channel."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pandas_ta as ta

from scalpx.indicators.base import BaseIndicator


class VolatilityIndicators(BaseIndicator):
    """All volatility indicators."""

    name = "Volatility"
    category = "volatility"

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        c = df["close"]
        h = df["high"]
        lo = df["low"]

        # ATR
        df["atr"] = ta.atr(h, lo, c, length=14)

        # Bollinger Bands
        bb = ta.bbands(c, length=20, std=2)
        if bb is not None and len(bb.columns) >= 3:
            df["bb_lower"] = bb.iloc[:, 0]
            df["bb_middle"] = bb.iloc[:, 1]
            df["bb_upper"] = bb.iloc[:, 2]
            df["bb_width"] = (df["bb_upper"] - df["bb_lower"]) / df["bb_middle"]
            df["bb_pctb"] = (c - df["bb_lower"]) / (
                df["bb_upper"] - df["bb_lower"]
            ).replace(0, np.nan)

        # Donchian Channel
        dc = ta.donchian(h, lo)
        if dc is not None and len(dc.columns) >= 3:
            df["dc_lower"] = dc.iloc[:, 0]
            df["dc_middle"] = dc.iloc[:, 1]
            df["dc_upper"] = dc.iloc[:, 2]

        # Keltner Channel
        kc = ta.kc(h, lo, c)
        if kc is not None and len(kc.columns) >= 3:
            df["kc_upper"] = kc.iloc[:, 0]
            df["kc_middle"] = kc.iloc[:, 1]
            df["kc_lower"] = kc.iloc[:, 2]

        return df
