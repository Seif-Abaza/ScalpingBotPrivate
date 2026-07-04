"""Momentum indicators — RSI, MACD, Stochastic, CCI, Williams %R, MFI, ROC, TRIX, Ultimate Oscillator."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pandas_ta as ta

from scalpx.indicators.base import BaseIndicator


class MomentumIndicators(BaseIndicator):
    """All momentum indicators."""

    name = "Momentum"
    category = "momentum"

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        c = df["close"]
        h = df["high"]
        lo = df["low"]
        v = df["volume"]

        # RSI
        df["rsi"] = ta.rsi(c, length=14)
        df["rsi_7"] = ta.rsi(c, length=7)

        # MACD
        macd = ta.macd(c)
        if macd is not None and len(macd.columns) >= 3:
            df["macd"] = macd.iloc[:, 0]
            df["macd_signal"] = macd.iloc[:, 2]
            df["macd_hist"] = macd.iloc[:, 1]

        # Stochastic
        st = ta.stoch(h, lo, c)
        if st is not None and len(st.columns) >= 2:
            df["stoch_k"] = st.iloc[:, 0]
            df["stoch_d"] = st.iloc[:, 1]

        # CCI
        df["cci"] = ta.cci(h, lo, c, length=20)

        # Williams %R
        df["willr"] = ta.willr(h, lo, c, length=14)

        # MFI
        df["mfi"] = ta.mfi(h, lo, c, v, length=14)

        # ROC
        df["roc"] = ta.roc(c, length=10)

        # TRIX
        trix = ta.trix(c, length=15)
        if trix is not None and len(trix.columns) >= 1:
            df["trix"] = trix.iloc[:, 0]
            df["trix_signal"] = trix.iloc[:, 1] if len(trix.columns) >= 2 else np.nan
            df["trix_hist"] = trix.iloc[:, 2] if len(trix.columns) >= 3 else np.nan

        # Ultimate Oscillator
        uo = ta.uo(h, lo, c)
        if uo is not None:
            df["uo"] = uo

        return df
