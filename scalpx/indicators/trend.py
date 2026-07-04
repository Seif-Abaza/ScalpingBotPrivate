"""Trend indicators — EMA, SMA, SuperTrend, Ichimoku, ADX, Parabolic SAR."""

from __future__ import annotations

import pandas as pd
import pandas_ta as ta

from scalpx.indicators.base import BaseIndicator


class TrendIndicators(BaseIndicator):
    """All trend-following indicators."""

    name = "Trend"
    category = "trend"

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        c = df["close"]
        h = df["high"]
        lo = df["low"]

        # EMAs
        for p in (5, 8, 9, 13, 21, 34, 55, 100, 200):
            df[f"ema_{p}"] = ta.ema(c, length=p)

        # SMAs
        for p in (10, 20, 50, 100, 200):
            df[f"sma_{p}"] = ta.sma(c, length=p)

        # EMA Ribbon
        ema_cols = [f"ema_{p}" for p in (5, 8, 13, 21, 34)]
        present = [col for col in ema_cols if col in df.columns]
        if present:
            df["ema_ribbon_avg"] = df[present].mean(axis=1)
            df["ema_ribbon_spread"] = df[present].max(axis=1) - df[present].min(axis=1)

        # Parabolic SAR
        psar = ta.psar(h, lo, c)
        if psar is not None:
            df["psar"] = psar.iloc[:, 0]

        # SuperTrend
        for period, mult in [(10, 3.0), (7, 2.0)]:
            st_data = ta.supertrend(h, lo, c, length=period, multiplier=mult)
            if st_data is not None and len(st_data.columns) >= 2:
                df[f"supertrend_{period}_{mult}"] = st_data.iloc[:, 0]
                df[f"supertrend_dir_{period}_{mult}"] = st_data.iloc[:, 1]

        # Ichimoku
        ichi = ta.ichimoku(h, lo, c)
        if ichi is not None and isinstance(ichi, tuple):
            ichi_df = ichi[0]
            if ichi_df is not None:
                for idx, name in enumerate(["tenkan", "kijun", "senkou_a", "senkou_b", "chikou"]):
                    if idx < len(ichi_df.columns):
                        df[f"ichi_{name}"] = ichi_df.iloc[:, idx]

        # ADX
        adx_data = ta.adx(h, lo, c, length=14)
        if adx_data is not None and len(adx_data.columns) >= 3:
            df["adx"] = adx_data.iloc[:, 0]
            df["di_plus"] = adx_data.iloc[:, 1]
            df["di_minus"] = adx_data.iloc[:, 2]

        return df
