"""
Complete Technical Indicator Engine — 60+ indicators
EMA, SMA, RSI, MACD, Bollinger Bands, ATR, Stochastic, Parabolic SAR,
VWAP, SuperTrend, Ichimoku Cloud, ADX, CCI, Williams %R, MFI, OBV,
Donchian Channel, Keltner Channel, Pivot Points, Fibonacci, Heikin Ashi,
EMA Ribbon, Volume SMA, Volume Ratio, Accumulation/Distribution,
ROC, TRIX, Ultimate Oscillator
"""

import numpy as np
import pandas as pd
import pandas_ta as ta


class IndicatorEngine:
    @staticmethod
    def compute(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or len(df) < 5:
            return df
        c, h, lo, v = df["close"], df["high"], df["low"], df["volume"]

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

        # RSI
        df["rsi"] = ta.rsi(c, length=14)
        df["rsi_7"] = ta.rsi(c, length=7)

        # MACD
        macd = ta.macd(c)
        if macd is not None and len(macd.columns) >= 3:
            df["macd"] = macd.iloc[:, 0]
            df["macd_signal"] = macd.iloc[:, 2]
            df["macd_hist"] = macd.iloc[:, 1]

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

        # ATR
        df["atr"] = ta.atr(h, lo, c, length=14)

        # Stochastic
        st = ta.stoch(h, lo, c)
        if st is not None and len(st.columns) >= 2:
            df["stoch_k"] = st.iloc[:, 0]
            df["stoch_d"] = st.iloc[:, 1]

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
                for idx, name in enumerate(
                    ["tenkan", "kijun", "senkou_a", "senkou_b", "chikou"]
                ):
                    if idx < len(ichi_df.columns):
                        df[f"ichi_{name}"] = ichi_df.iloc[:, idx]

        # ADX
        adx_data = ta.adx(h, lo, c, length=14)
        if adx_data is not None and len(adx_data.columns) >= 3:
            df["adx"] = adx_data.iloc[:, 0]
            df["di_plus"] = adx_data.iloc[:, 1]
            df["di_minus"] = adx_data.iloc[:, 2]

        # CCI
        df["cci"] = ta.cci(h, lo, c, length=20)

        # Williams %R
        df["willr"] = ta.willr(h, lo, c, length=14)

        # MFI
        df["mfi"] = ta.mfi(h, lo, c, v, length=14)

        # OBV
        df["obv"] = ta.obv(c, v)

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

        # VWAP
        tp = (h + lo + c) / 3
        df["vwap"] = (tp * v).cumsum() / v.cumsum().replace(0, np.nan)

        # Volume SMA
        df["vol_sma20"] = ta.sma(v, length=20)
        df["vol_sma50"] = ta.sma(v, length=50)
        if "vol_sma20" in df.columns:
            df["vol_ratio"] = v / df["vol_sma20"].replace(0, np.nan)

        # Pivots
        IndicatorEngine._add_pivots(df)

        # Fibonacci
        IndicatorEngine._add_fibonacci(df, 50)

        # Heikin Ashi
        IndicatorEngine._add_heikin_ashi(df)

        # AD Line
        df["ad_line"] = ta.ad(h, lo, c, v)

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

    @staticmethod
    def _add_pivots(df):
        h = df["high"].shift(1)
        l_ = df["low"].shift(1)
        c = df["close"].shift(1)
        pp = (h + l_ + c) / 3
        df["pivot"] = pp
        df["r1"] = 2 * pp - l_
        df["s1"] = 2 * pp - h
        df["r2"] = pp + (h - l_)
        df["s2"] = pp - (h - l_)
        df["r3"] = h + 2 * (pp - l_)
        df["s3"] = l_ - 2 * (h - pp)

    @staticmethod
    def _add_fibonacci(df, lookback=50):
        if len(df) < lookback:
            return
        w = df.tail(lookback)
        hi, lo = w["high"].max(), w["low"].min()
        diff = hi - lo
        for name, ratio in [
            (0, 0),
            (236, 0.236),
            (382, 0.382),
            (500, 0.5),
            (618, 0.618),
            (786, 0.786),
            (1000, 1.0),
        ]:
            df[f"fib_{name}"] = hi - diff * ratio

    @staticmethod
    def _add_heikin_ashi(df):
        ha_close = (df["open"] + df["high"] + df["low"] + df["close"]) / 4
        ha_open = pd.Series(index=df.index, dtype=float)
        ha_open.iloc[0] = (df["open"].iloc[0] + df["close"].iloc[0]) / 2
        for i in range(1, len(df)):
            ha_open.iloc[i] = (ha_open.iloc[i - 1] + ha_close.iloc[i - 1]) / 2
        df["ha_open"] = ha_open
        df["ha_close"] = ha_close
        df["ha_high"] = pd.concat([df["high"], ha_open, ha_close], axis=1).max(axis=1)
        df["ha_low"] = pd.concat([df["low"], ha_open, ha_close], axis=1).min(axis=1)

    @staticmethod
    def available() -> list[dict]:
        return [
            {"key": "ema_5", "name": "EMA 5", "category": "trend"},
            {"key": "ema_8", "name": "EMA 8", "category": "trend"},
            {"key": "ema_9", "name": "EMA 9", "category": "trend"},
            {"key": "ema_13", "name": "EMA 13", "category": "trend"},
            {"key": "ema_21", "name": "EMA 21", "category": "trend"},
            {"key": "ema_34", "name": "EMA 34", "category": "trend"},
            {"key": "ema_55", "name": "EMA 55", "category": "trend"},
            {"key": "ema_100", "name": "EMA 100", "category": "trend"},
            {"key": "ema_200", "name": "EMA 200", "category": "trend"},
            {"key": "sma_10", "name": "SMA 10", "category": "trend"},
            {"key": "sma_20", "name": "SMA 20", "category": "trend"},
            {"key": "sma_50", "name": "SMA 50", "category": "trend"},
            {"key": "sma_100", "name": "SMA 100", "category": "trend"},
            {"key": "sma_200", "name": "SMA 200", "category": "trend"},
            {"key": "ema_ribbon_avg", "name": "EMA Ribbon Avg", "category": "trend"},
            {
                "key": "ema_ribbon_spread",
                "name": "EMA Ribbon Spread",
                "category": "trend",
            },
            {"key": "psar", "name": "Parabolic SAR", "category": "trend"},
            {
                "key": "supertrend_10_3.0",
                "name": "SuperTrend (10,3)",
                "category": "trend",
            },
            {
                "key": "supertrend_7_2.0",
                "name": "SuperTrend (7,2)",
                "category": "trend",
            },
            {
                "key": "supertrend_dir_10_3.0",
                "name": "SuperTrend Dir (10,3)",
                "category": "trend",
            },
            {
                "key": "supertrend_dir_7_2.0",
                "name": "SuperTrend Dir (7,2)",
                "category": "trend",
            },
            {"key": "ichi_tenkan", "name": "Ichimoku Tenkan", "category": "trend"},
            {"key": "ichi_kijun", "name": "Ichimoku Kijun", "category": "trend"},
            {"key": "ichi_senkou_a", "name": "Ichimoku Senkou A", "category": "trend"},
            {"key": "ichi_senkou_b", "name": "Ichimoku Senkou B", "category": "trend"},
            {"key": "ichi_chikou", "name": "Ichimoku Chikou", "category": "trend"},
            {"key": "adx", "name": "ADX (14)", "category": "trend"},
            {"key": "di_plus", "name": "DI+ (14)", "category": "trend"},
            {"key": "di_minus", "name": "DI- (14)", "category": "trend"},
            {"key": "rsi", "name": "RSI (14)", "category": "momentum"},
            {"key": "rsi_7", "name": "RSI (7) Fast", "category": "momentum"},
            {"key": "macd", "name": "MACD Line", "category": "momentum"},
            {"key": "macd_signal", "name": "MACD Signal", "category": "momentum"},
            {"key": "macd_hist", "name": "MACD Histogram", "category": "momentum"},
            {"key": "stoch_k", "name": "Stochastic %K", "category": "momentum"},
            {"key": "stoch_d", "name": "Stochastic %D", "category": "momentum"},
            {"key": "cci", "name": "CCI (20)", "category": "momentum"},
            {"key": "willr", "name": "Williams %R", "category": "momentum"},
            {"key": "mfi", "name": "Money Flow Index", "category": "momentum"},
            {"key": "roc", "name": "Rate of Change", "category": "momentum"},
            {"key": "trix", "name": "TRIX", "category": "momentum"},
            {"key": "trix_signal", "name": "TRIX Signal", "category": "momentum"},
            {"key": "trix_hist", "name": "TRIX Histogram", "category": "momentum"},
            {"key": "uo", "name": "Ultimate Oscillator", "category": "momentum"},
            {"key": "bb_upper", "name": "BB Upper", "category": "volatility"},
            {"key": "bb_middle", "name": "BB Middle", "category": "volatility"},
            {"key": "bb_lower", "name": "BB Lower", "category": "volatility"},
            {"key": "bb_width", "name": "BB Width", "category": "volatility"},
            {"key": "bb_pctb", "name": "BB %B", "category": "volatility"},
            {"key": "atr", "name": "ATR (14)", "category": "volatility"},
            {"key": "dc_upper", "name": "Donchian Upper", "category": "volatility"},
            {"key": "dc_middle", "name": "Donchian Middle", "category": "volatility"},
            {"key": "dc_lower", "name": "Donchian Lower", "category": "volatility"},
            {"key": "kc_upper", "name": "Keltner Upper", "category": "volatility"},
            {"key": "kc_middle", "name": "Keltner Middle", "category": "volatility"},
            {"key": "kc_lower", "name": "Keltner Lower", "category": "volatility"},
            {"key": "vwap", "name": "VWAP", "category": "volume"},
            {"key": "obv", "name": "OBV", "category": "volume"},
            {"key": "vol_sma20", "name": "Volume SMA 20", "category": "volume"},
            {"key": "vol_sma50", "name": "Volume SMA 50", "category": "volume"},
            {"key": "vol_ratio", "name": "Volume Ratio", "category": "volume"},
            {"key": "ad_line", "name": "Accum/Dist Line", "category": "volume"},
            {"key": "pivot", "name": "Pivot Point", "category": "pivot"},
            {"key": "r1", "name": "Resistance 1", "category": "pivot"},
            {"key": "r2", "name": "Resistance 2", "category": "pivot"},
            {"key": "r3", "name": "Resistance 3", "category": "pivot"},
            {"key": "s1", "name": "Support 1", "category": "pivot"},
            {"key": "s2", "name": "Support 2", "category": "pivot"},
            {"key": "s3", "name": "Support 3", "category": "pivot"},
            {"key": "fib_0", "name": "Fib 0%", "category": "fibonacci"},
            {"key": "fib_236", "name": "Fib 23.6%", "category": "fibonacci"},
            {"key": "fib_382", "name": "Fib 38.2%", "category": "fibonacci"},
            {"key": "fib_500", "name": "Fib 50%", "category": "fibonacci"},
            {"key": "fib_618", "name": "Fib 61.8%", "category": "fibonacci"},
            {"key": "fib_786", "name": "Fib 78.6%", "category": "fibonacci"},
            {"key": "fib_1000", "name": "Fib 100%", "category": "fibonacci"},
            {"key": "ha_open", "name": "Heikin Ashi Open", "category": "heikin"},
            {"key": "ha_close", "name": "Heikin Ashi Close", "category": "heikin"},
            {"key": "ha_high", "name": "Heikin Ashi High", "category": "heikin"},
            {"key": "ha_low", "name": "Heikin Ashi Low", "category": "heikin"},
        ]
