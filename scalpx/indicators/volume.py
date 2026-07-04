"""Volume indicators — OBV, VWAP, Volume SMA, Volume Ratio, AD Line."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pandas_ta as ta

from scalpx.indicators.base import BaseIndicator


class VolumeIndicators(BaseIndicator):
    """All volume-based indicators."""

    name = "Volume"
    category = "volume"

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        c = df["close"]
        h = df["high"]
        lo = df["low"]
        v = df["volume"]

        # OBV
        df["obv"] = ta.obv(c, v)

        # VWAP
        tp = (h + lo + c) / 3
        df["vwap"] = (tp * v).cumsum() / v.cumsum().replace(0, np.nan)

        # Volume SMA
        df["vol_sma20"] = ta.sma(v, length=20)
        df["vol_sma50"] = ta.sma(v, length=50)
        if "vol_sma20" in df.columns:
            df["vol_ratio"] = v / df["vol_sma20"].replace(0, np.nan)

        # AD Line
        df["ad_line"] = ta.ad(h, lo, c, v)

        # Pivots
        h_shifted = df["high"].shift(1)
        l_shifted = df["low"].shift(1)
        c_shifted = df["close"].shift(1)
        pp = (h_shifted + l_shifted + c_shifted) / 3
        df["pivot"] = pp
        df["r1"] = 2 * pp - l_shifted
        df["s1"] = 2 * pp - h_shifted
        df["r2"] = pp + (h_shifted - l_shifted)
        df["s2"] = pp - (h_shifted - l_shifted)
        df["r3"] = h_shifted + 2 * (pp - l_shifted)
        df["s3"] = l_shifted - 2 * (h_shifted - pp)

        # Fibonacci
        if len(df) >= 50:
            w = df.tail(50)
            hi, lo_val = w["high"].max(), w["low"].min()
            diff = hi - lo_val
            for name, ratio in [(0, 0), (236, 0.236), (382, 0.382), (500, 0.5),
                                (618, 0.618), (786, 0.786), (1000, 1.0)]:
                df[f"fib_{name}"] = hi - diff * ratio

        # Heikin Ashi
        ha_close = (df["open"] + df["high"] + df["low"] + df["close"]) / 4
        ha_open = pd.Series(index=df.index, dtype=float)
        ha_open.iloc[0] = (df["open"].iloc[0] + df["close"].iloc[0]) / 2
        for i in range(1, len(df)):
            ha_open.iloc[i] = (ha_open.iloc[i - 1] + ha_close.iloc[i - 1]) / 2
        df["ha_open"] = ha_open
        df["ha_close"] = ha_close
        df["ha_high"] = pd.concat([df["high"], ha_open, ha_close], axis=1).max(axis=1)
        df["ha_low"] = pd.concat([df["low"], ha_open, ha_close], axis=1).min(axis=1)

        return df
