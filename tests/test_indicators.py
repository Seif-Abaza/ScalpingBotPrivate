"""Tests for all 60+ indicators."""
import pytest
import pandas as pd
from scalpx.indicators import IndicatorEngine

class TestIndicators:
    def test_compute(self, sample_ohlcv):
        r = IndicatorEngine.compute(sample_ohlcv.copy())
        assert isinstance(r, pd.DataFrame) and len(r) == len(sample_ohlcv)
    def test_none(self): assert IndicatorEngine.compute(None) is None
    def test_short(self):
        df = pd.DataFrame({"open":[1,2],"high":[1.5,2.5],"low":[.5,1.5],"close":[1.2,2.2],"volume":[100,200]})
        assert len(IndicatorEngine.compute(df)) == 2
    def test_ema(self, computed_df):
        for p in (5,8,9,13,21,34,55,100,200): assert f"ema_{p}" in computed_df.columns
    def test_sma(self, computed_df):
        for p in (10,20,50,100,200): assert f"sma_{p}" in computed_df.columns
    def test_ribbon(self, computed_df):
        assert "ema_ribbon_avg" in computed_df.columns
        assert (computed_df["ema_ribbon_spread"].dropna() >= 0).all()
    def test_rsi(self, computed_df):
        rsi = computed_df["rsi"].dropna()
        assert (rsi >= 0).all() and (rsi <= 100).all()
    def test_rsi_fast(self, computed_df): assert "rsi_7" in computed_df.columns
    def test_macd(self, computed_df):
        for c in ("macd","macd_signal","macd_hist"): assert c in computed_df.columns
    def test_bb(self, computed_df):
        bb = computed_df.dropna(subset=["bb_upper","bb_lower"])
        assert (bb["bb_upper"] >= bb["bb_lower"]).all()
    def test_bb_width(self, computed_df): assert "bb_width" in computed_df.columns
    def test_atr(self, computed_df): assert (computed_df["atr"].dropna() >= 0).all()
    def test_stoch(self, computed_df):
        k = computed_df["stoch_k"].dropna()
        assert (k >= 0).all() and (k <= 100).all()
    def test_psar(self, computed_df): assert computed_df["psar"].notna().any()
    def test_supertrend(self, computed_df):
        assert "supertrend_10_3.0" in computed_df.columns
        dirs = computed_df["supertrend_dir_10_3.0"].dropna()
        assert set(dirs.unique()).issubset({-1, 1})
    def test_ichimoku(self, computed_df):
        for c in ["ichi_tenkan","ichi_kijun","ichi_senkou_a","ichi_senkou_b","ichi_chikou"]:
            assert c in computed_df.columns
    def test_adx(self, computed_df):
        assert "adx" in computed_df.columns
        adx = computed_df["adx"].dropna()
        assert (adx >= 0).all() and (adx <= 100).all()
    def test_cci(self, computed_df): assert "cci" in computed_df.columns
    def test_willr(self, computed_df):
        wr = computed_df["willr"].dropna()
        assert (wr >= -100).all() and (wr <= 0).all()
    def test_mfi(self, computed_df):
        mfi = computed_df["mfi"].dropna()
        assert (mfi >= 0).all() and (mfi <= 100).all()
    def test_obv(self, computed_df): assert computed_df["obv"].notna().any()
    def test_donchian(self, computed_df):
        dc = computed_df.dropna(subset=["dc_upper","dc_lower"])
        assert (dc["dc_upper"] >= dc["dc_lower"]).all()
    def test_keltner(self, computed_df):
        for c in ("kc_upper","kc_middle","kc_lower"): assert c in computed_df.columns
    def test_vwap(self, computed_df): assert computed_df["vwap"].notna().any()
    def test_vol_sma(self, computed_df):
        assert "vol_sma20" in computed_df.columns and "vol_sma50" in computed_df.columns
    def test_vol_ratio(self, computed_df): assert (computed_df["vol_ratio"].dropna() > 0).all()
    def test_ad_line(self, computed_df): assert "ad_line" in computed_df.columns
    def test_pivots(self, computed_df):
        for c in ["pivot","r1","r2","r3","s1","s2","s3"]: assert c in computed_df.columns
    def test_pivot_order(self, computed_df):
        row = computed_df.dropna(subset=["pivot","r1","r3","s3"]).iloc[-1]
        assert row["r3"] >= row["r1"] >= row["pivot"] >= row["s1"] >= row["s3"]
    def test_fibonacci(self, computed_df):
        for l in [0,236,382,500,618,786,1000]: assert f"fib_{l}" in computed_df.columns
    def test_fib_order(self, computed_df):
        row = computed_df.iloc[-1]
        vals = [row[f"fib_{l}"] for l in [0,236,382,500,618,786,1000]]
        for i in range(len(vals)-1): assert vals[i] >= vals[i+1]
    def test_heikin(self, computed_df):
        ha = computed_df.dropna(subset=["ha_high","ha_low"])
        assert (ha["ha_high"] >= ha["ha_low"]).all()
    def test_roc(self, computed_df): assert "roc" in computed_df.columns
    def test_trix(self, computed_df): assert "trix" in computed_df.columns
    def test_uo(self, computed_df): assert "uo" in computed_df.columns
    def test_available_count(self): assert len(IndicatorEngine.available()) >= 50
    def test_available_cats(self):
        cats = {i["category"] for i in IndicatorEngine.available()}
        assert {"trend","momentum","volatility","volume","pivot","fibonacci","heikin"}.issubset(cats)
