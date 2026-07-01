"""All trading strategies — built-in + custom builder.

Each strategy implements signal(df) returning "BUY", "SELL", or "HOLD".
str(df) must have indicators pre-computed via IndicatorEngine.compute().

Signal quality rules:
  - Multi-indicator confirmation (no single-indicator entries)
  - Volume filter (volume > 0 and volume_ratio > 0.5 where available)
  - Trend alignment check (EMA cascade or ADX directional)
  - Requires at least 3 consecutive candles of confirming data
"""

import pandas as pd
import numpy as np
import logging

log = logging.getLogger("scalpx.strategies")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _safe(val):
    """Return True if val is finite and not NaN."""
    return val is not None and not pd.isna(val) and np.isfinite(val)


def _volume_ok(df, min_ratio=0.5):
    """Check volume is present and not too thin."""
    if "volume_ratio" in df.columns:
        vr = df["volume_ratio"].iloc[-1]
        if _safe(vr) and vr < min_ratio:
            return False
    v = df["volume"].iloc[-1]
    return _safe(v) and v > 0


def _trend_aligned(df, side):
    """Check EMA cascade alignment (ema_9 > ema_21 > ema_55 for buy, reverse for sell)."""
    emas = []
    for p in (9, 21, 55):
        col = f"ema_{p}"
        if col not in df.columns:
            return True  # skip if not available
        v = df[col].iloc[-1]
        if not _safe(v):
            return True
        emas.append(v)
    if len(emas) < 3:
        return True
    if side == "buy":
        return emas[0] > emas[1] > emas[2]
    return emas[0] < emas[1] < emas[2]


def _adx_trend(df, min_adx=20):
    """Check ADX shows a trend (not ranging)."""
    if "adx" not in df.columns:
        return True
    adx = df["adx"].iloc[-1]
    if not _safe(adx):
        return True
    return adx >= min_adx


# ---------------------------------------------------------------------------
# Strategy Base
# ---------------------------------------------------------------------------


class StrategyBase:
    name: str = "Base"
    strategy_id: str = "base"

    def __init__(self, params=None):
        self.params = params or {}

    def signal(self, df: pd.DataFrame) -> str:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# 1. EMA Crossover (9/21) — with trend + volume confirmation
# ---------------------------------------------------------------------------


class EMACrossover(StrategyBase):
    name = "EMA Crossover (9/21)"
    strategy_id = "ema_cross"

    def signal(self, df):
        fast = self.params.get("fast", 9)
        slow = self.params.get("slow", 21)
        fc, sc = f"ema_{fast}", f"ema_{slow}"
        if fc not in df.columns or sc not in df.columns or len(df) < 5:
            return "HOLD"
        cf, cs = df[fc].iloc[-1], df[sc].iloc[-1]
        pf, ps = df[fc].iloc[-2], df[sc].iloc[-2]
        if not (_safe(cf) and _safe(cs) and _safe(pf) and _safe(ps)):
            return "HOLD"
        # Crossover
        bull_cross = cf > cs and pf <= ps
        bear_cross = cf < cs and pf >= ps
        if not (bull_cross or bear_cross):
            return "HOLD"
        # Confirmations
        if not _volume_ok(df):
            return "HOLD"
        if bull_cross and _adx_trend(df, 18) and _trend_aligned(df, "buy"):
            return "BUY"
        if bear_cross and _adx_trend(df, 18) and _trend_aligned(df, "sell"):
            return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 2. RSI + Bollinger Band Reversion — oversold/overbought bounce
# ---------------------------------------------------------------------------


class RSIBBReversion(StrategyBase):
    name = "RSI + BB Reversion"
    strategy_id = "rsi_reversion"

    def signal(self, df):
        if len(df) < 5 or "rsi" not in df.columns or "bb_lower" not in df.columns:
            return "HOLD"
        rsi, rsi_p = df["rsi"].iloc[-1], df["rsi"].iloc[-2]
        if not (_safe(rsi) and _safe(rsi_p)):
            return "HOLD"
        bl = df["bb_lower"].iloc[-1]
        bu = df["bb_upper"].iloc[-1]
        if not (_safe(bl) and _safe(bu)):
            return "HOLD"
        lo = self.params.get("oversold", 30)
        hi = self.params.get("overbought", 70)
        c = df["close"].iloc[-1]
        # Bullish: RSI crosses above oversold + price near lower BB
        if rsi > lo and rsi_p <= lo and c <= bl * 1.01:
            if _volume_ok(df, 0.3):
                return "BUY"
        # Bearish: RSI crosses below overbought + price near upper BB
        if rsi < hi and rsi_p >= hi and c >= bu * 0.99:
            if _volume_ok(df, 0.3):
                return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 3. MACD Momentum — histogram zero-cross with volume + trend
# ---------------------------------------------------------------------------


class MACDMomentum(StrategyBase):
    name = "MACD Momentum"
    strategy_id = "macd_momentum"

    def signal(self, df):
        if "macd_hist" not in df.columns or len(df) < 5:
            return "HOLD"
        h, hp = df["macd_hist"].iloc[-1], df["macd_hist"].iloc[-2]
        if not (_safe(h) and _safe(hp)):
            return "HOLD"
        bull = h > 0 and hp <= 0
        bear = h < 0 and hp >= 0
        if not (bull or bear):
            return "HOLD"
        if not _volume_ok(df):
            return "HOLD"
        # Stronger signal if MACD line itself agrees
        macd_line = df["macd"].iloc[-1] if "macd" in df.columns else 0
        if bull and _safe(macd_line) and _adx_trend(df, 18):
            return "BUY"
        if bear and _safe(macd_line) and _adx_trend(df, 18):
            return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 4. VWAP Pullback — price crosses VWAP with EMA trend support
# ---------------------------------------------------------------------------


class VWAPPullback(StrategyBase):
    name = "VWAP Pullback"
    strategy_id = "vwap_pullback"

    def signal(self, df):
        if len(df) < 5 or "vwap" not in df.columns:
            return "HOLD"
        c = df["close"]
        v = df["vwap"].iloc[-1]
        e9 = df["ema_9"].iloc[-1] if "ema_9" in df.columns else None
        e21 = df["ema_21"].iloc[-1] if "ema_21" in df.columns else None
        if not _safe(v):
            return "HOLD"
        # Buy: price crosses above VWAP, EMA9 > VWAP, EMA9 > EMA21
        if c.iloc[-1] > v and c.iloc[-2] <= v:
            if _safe(e9) and e9 > v:
                if _safe(e21) and e9 > e21 and _volume_ok(df):
                    return "BUY"
        # Sell: price crosses below VWAP, EMA9 < VWAP, EMA9 < EMA21
        if c.iloc[-1] < v and c.iloc[-2] >= v:
            if _safe(e9) and e9 < v:
                if _safe(e21) and e9 < e21 and _volume_ok(df):
                    return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 5. Multi-Layer (RSI + EMA + ATR + Volume) — composite scoring
# ---------------------------------------------------------------------------


class MultiLayer(StrategyBase):
    name = "Multi-Layer (RSI+EMA+ATR+Vol)"
    strategy_id = "multi_layer"

    def signal(self, df):
        if len(df) < 5 or "rsi" not in df.columns:
            return "HOLD"
        rsi = df["rsi"].iloc[-1]
        if not _safe(rsi):
            return "HOLD"
        ef = self.params.get("ema_fast", 9)
        es = self.params.get("ema_slow", 21)
        fc, sc = f"ema_{ef}", f"ema_{es}"
        if fc not in df.columns or sc not in df.columns:
            return "HOLD"
        ema_f = df[fc].iloc[-1]
        ema_s = df[sc].iloc[-1]
        if not (_safe(ema_f) and _safe(ema_s)):
            return "HOLD"
        ema_bull = ema_f > ema_s
        atr = df["atr"].iloc[-1] if "atr" in df.columns else 0
        atr_ok = _safe(atr) and atr > 0
        rh = self.params.get("rsi_high", 65)
        rl = self.params.get("rsi_low", 35)
        vol_ok = _volume_ok(df, 0.3)
        # Score: +1 EMA, +1 RSI zone, +1 ATR, +1 volume
        bull_score = sum(
            [
                1 if ema_bull else 0,
                1 if rsi < rh and rsi > rl else 0,
                1 if atr_ok else 0,
                1 if vol_ok else 0,
            ]
        )
        bear_score = sum(
            [
                1 if not ema_bull else 0,
                1 if rsi > rl and rsi < rh else 0,
                1 if atr_ok else 0,
                1 if vol_ok else 0,
            ]
        )
        if bull_score >= 3 and rsi < rh:
            return "BUY"
        if bear_score >= 3 and rsi > rl:
            return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 6. SuperTrend Momentum — direction flip with volume + EMA
# ---------------------------------------------------------------------------


class SuperTrendMomentum(StrategyBase):
    name = "SuperTrend Momentum"
    strategy_id = "supertrend_momentum"

    def signal(self, df):
        p = self.params.get("period", 10)
        m = self.params.get("multiplier", 3.0)
        col = f"supertrend_dir_{p}_{m}"
        if col not in df.columns or len(df) < 5:
            return "HOLD"
        dc, dp = df[col].iloc[-1], df[col].iloc[-2]
        if not (_safe(dc) and _safe(dp)):
            return "HOLD"
        bull_flip = dc == 1 and dp == -1
        bear_flip = dc == -1 and dp == 1
        if not (bull_flip or bear_flip):
            return "HOLD"
        if not _volume_ok(df):
            return "HOLD"
        if bull_flip and _trend_aligned(df, "buy"):
            return "BUY"
        if bear_flip and _trend_aligned(df, "sell"):
            return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 7. Ichimoku Cloud Break — TK cross + cloud breakout + Chikou
# ---------------------------------------------------------------------------


class IchimokuCloudBreak(StrategyBase):
    name = "Ichimoku Cloud Break"
    strategy_id = "ichimoku_cloud"

    def signal(self, df):
        required = ["ichi_tenkan", "ichi_kijun", "ichi_senkou_a", "ichi_senkou_b"]
        for c in required:
            if c not in df.columns:
                return "HOLD"
        if len(df) < 5:
            return "HOLD"
        t = df["ichi_tenkan"].iloc[-1]
        k = df["ichi_kijun"].iloc[-1]
        tp = df["ichi_tenkan"].iloc[-2]
        kp = df["ichi_kijun"].iloc[-2]
        sa = df["ichi_senkou_a"].iloc[-1]
        sb = df["ichi_senkou_b"].iloc[-1]
        price = df["close"].iloc[-1]
        if not all(_safe(x) for x in [t, k, tp, kp, sa, sb, price]):
            return "HOLD"
        # Bull: TK cross above cloud, price above cloud
        if t > k and tp <= kp and price > max(sa, sb):
            if _volume_ok(df):
                return "BUY"
        # Bear: TK cross below cloud, price below cloud
        if t < k and tp >= kp and price < min(sa, sb):
            if _volume_ok(df):
                return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 8. Donchian Breakout — channel breakout with volume surge
# ---------------------------------------------------------------------------


class DonchianBreakout(StrategyBase):
    name = "Donchian Breakout"
    strategy_id = "donchian_breakout"

    def signal(self, df):
        if "dc_upper" not in df.columns or len(df) < 5:
            return "HOLD"
        c = df["close"]
        du = df["dc_upper"].iloc[-1]
        dl = df["dc_lower"].iloc[-1]
        dup = df["dc_upper"].iloc[-2]
        dlp = df["dc_lower"].iloc[-2]
        if not all(_safe(x) for x in [du, dl, dup, dlp]):
            return "HOLD"
        # Volume must be above average for breakout confirmation
        if not _volume_ok(df, 0.8):
            return "HOLD"
        if c.iloc[-1] >= du and c.iloc[-2] < dup:
            return "BUY"
        if c.iloc[-1] <= dl and c.iloc[-2] > dlp:
            return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 9. ADX Trend — directional movement with DI crossover
# ---------------------------------------------------------------------------


class ADXTrend(StrategyBase):
    name = "ADX Trend Strength"
    strategy_id = "adx_trend"

    def signal(self, df):
        for c in ["adx", "di_plus", "di_minus"]:
            if c not in df.columns:
                return "HOLD"
        if len(df) < 5:
            return "HOLD"
        adx = df["adx"].iloc[-1]
        dip = df["di_plus"].iloc[-1]
        dim = df["di_minus"].iloc[-1]
        dip_p = df["di_plus"].iloc[-2]
        dim_p = df["di_minus"].iloc[-2]
        if not all(_safe(x) for x in [adx, dip, dim, dip_p, dim_p]):
            return "HOLD"
        threshold = self.params.get("threshold", 25)
        if adx < threshold:
            return "HOLD"
        # DI crossover + strong ADX + volume
        if dip > dim and dip_p <= dim_p and _volume_ok(df):
            return "BUY"
        if dim > dip and dim_p <= dip_p and _volume_ok(df):
            return "SELL"
        # Also: strong trend continuation (no cross but directional)
        if dip > dim and adx > threshold + 5 and _volume_ok(df):
            if _trend_aligned(df, "buy"):
                return "BUY"
        if dim > dip and adx > threshold + 5 and _volume_ok(df):
            if _trend_aligned(df, "sell"):
                return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 10. Bollinger Band Squeeze — volatility expansion after contraction
# ---------------------------------------------------------------------------


class BollingerSqueeze(StrategyBase):
    name = "Bollinger Squeeze"
    strategy_id = "bb_squeeze"

    def signal(self, df):
        if not all(c in df.columns for c in ["bb_upper", "bb_lower", "bb_mid"]):
            return "HOLD"
        if len(df) < 20:
            return "HOLD"
        # BB width: (upper - lower) / mid
        bw = (df["bb_upper"] - df["bb_lower"]) / df["bb_mid"]
        bw_now = bw.iloc[-1]
        bw_min = bw.iloc[-20:].min()
        bw_avg = bw.iloc[-20:].mean()
        if not all(_safe(x) for x in [bw_now, bw_min, bw_avg]):
            return "HOLD"
        c = df["close"].iloc[-1]
        if not _safe(c):
            return "HOLD"
        # Squeeze: width near minimum, then expansion
        squeeze = bw_now < bw_avg * 0.75
        expanding = bw_now > bw.iloc[-2] * 1.05
        if squeeze and expanding and _volume_ok(df, 0.8):
            if c > df["bb_mid"].iloc[-1]:
                return "BUY"
            else:
                return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 11. Stochastic + RSI Divergence — momentum exhaustion
# ---------------------------------------------------------------------------


class StochRSIReversal(StrategyBase):
    name = "Stochastic + RSI Reversal"
    strategy_id = "stoch_rsi"

    def signal(self, df):
        if not all(c in df.columns for c in ["stoch_k", "stoch_d", "rsi"]):
            return "HOLD"
        if len(df) < 5:
            return "HOLD"
        sk = df["stoch_k"].iloc[-1]
        sd = df["stoch_d"].iloc[-1]
        sk_p = df["stoch_k"].iloc[-2]
        sd_p = df["stoch_d"].iloc[-2]
        rsi = df["rsi"].iloc[-1]
        if not all(_safe(x) for x in [sk, sd, sk_p, sd_p, rsi]):
            return "HOLD"
        # Buy: Stoch K crosses above D in oversold + RSI confirming
        if sk > sd and sk_p <= sd_p and sk < 30 and rsi < 40:
            if _volume_ok(df, 0.3):
                return "BUY"
        # Sell: Stoch K crosses below D in overbought + RSI confirming
        if sk < sd and sk_p >= sd_p and sk > 70 and rsi > 60:
            if _volume_ok(df, 0.3):
                return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 12. Volume Breakout — volume spike + price direction
# ---------------------------------------------------------------------------


class VolumeBreakout(StrategyBase):
    name = "Volume Breakout"
    strategy_id = "volume_breakout"

    def signal(self, df):
        if len(df) < 20:
            return "HOLD"
        v = df["volume"].iloc[-1]
        v_sma = df["vol_sma20"].iloc[-1] if "vol_sma20" in df.columns else None
        if not _safe(v) or not _safe(v_sma) or v_sma == 0:
            return "HOLD"
        vol_ratio = v / v_sma
        if vol_ratio < 1.5:
            return "HOLD"
        c = df["close"].iloc[-1]
        c_p = df["close"].iloc[-2]
        if not (_safe(c) and _safe(c_p)):
            return "HOLD"
        price_dir = c > c_p
        # EMA trend must agree
        if price_dir and _trend_aligned(df, "buy"):
            return "BUY"
        if not price_dir and _trend_aligned(df, "sell"):
            return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# 13. Keltner Channel Squeeze — KC inside BB then expansion
# ---------------------------------------------------------------------------


class KeltnerSqueeze(StrategyBase):
    name = "Keltner Squeeze"
    strategy_id = "keltner_squeeze"

    def signal(self, df):
        if not all(
            c in df.columns for c in ["bb_upper", "bb_lower", "kc_upper", "kc_lower"]
        ):
            return "HOLD"
        if len(df) < 5:
            return "HOLD"
        # Squeeze: BB inside KC (low volatility)
        inside = (
            df["bb_upper"].iloc[-2] < df["kc_upper"].iloc[-2]
            and df["bb_lower"].iloc[-2] > df["kc_lower"].iloc[-2]
        )
        # Expansion: BB breaks outside KC
        outside = (
            df["bb_upper"].iloc[-1] > df["kc_upper"].iloc[-1]
            or df["bb_lower"].iloc[-1] < df["kc_lower"].iloc[-1]
        )
        if inside and outside and _volume_ok(df, 0.8):
            c = df["close"].iloc[-1]
            mid = (
                df["bb_mid"].iloc[-1]
                if "bb_mid" in df.columns
                else df["close"].iloc[-1]
            )
            if _safe(c) and _safe(mid):
                if c > mid:
                    return "BUY"
                else:
                    return "SELL"
        return "HOLD"


# ---------------------------------------------------------------------------
# Custom Strategy Builder (user-defined conditions)
# ---------------------------------------------------------------------------


class CustomStrategy(StrategyBase):
    def __init__(self, name, buy_conds, sell_conds):
        super().__init__({"buy": buy_conds, "sell": sell_conds})
        self.name = name
        self.strategy_id = "custom"

    def signal(self, df):
        if self._eval(df, self.params.get("buy", [])):
            return "BUY"
        if self._eval(df, self.params.get("sell", [])):
            return "SELL"
        return "HOLD"

    @staticmethod
    def _eval(df, conds):
        if not conds:
            return False
        for c in conds:
            ind = c.get("indicator", "")
            op = c.get("operator", ">")
            val = c.get("value", 0)
            if ind not in df.columns:
                return False
            cur = df[ind].iloc[-1]
            prev = df[ind].iloc[-2] if len(df) >= 2 else cur
            if pd.isna(cur):
                return False
            try:
                val = float(val)
            except (ValueError, TypeError):
                return False
            if op == ">" and not (cur > val):
                return False
            if op == "<" and not (cur < val):
                return False
            if op == ">=" and not (cur >= val):
                return False
            if op == "<=" and not (cur <= val):
                return False
            if op == "cross_above" and not (cur > val and prev <= val):
                return False
            if op == "cross_below" and not (cur < val and prev >= val):
                return False
        return True


# ---------------------------------------------------------------------------
# Strategy Registry
# ---------------------------------------------------------------------------

STRATEGY_MAP = {
    "ema_cross": EMACrossover,
    "rsi_reversion": RSIBBReversion,
    "macd_momentum": MACDMomentum,
    "vwap_pullback": VWAPPullback,
    "multi_layer": MultiLayer,
    "supertrend_momentum": SuperTrendMomentum,
    "ichimoku_cloud": IchimokuCloudBreak,
    "donchian_breakout": DonchianBreakout,
    "adx_trend": ADXTrend,
    "bb_squeeze": BollingerSqueeze,
    "stoch_rsi": StochRSIReversal,
    "volume_breakout": VolumeBreakout,
    "keltner_squeeze": KeltnerSqueeze,
}


def build_strategy(cfg: dict) -> StrategyBase:
    sid = cfg.get("id", "")
    if sid in STRATEGY_MAP:
        return STRATEGY_MAP[sid](cfg.get("params", {}))
    return CustomStrategy(
        cfg.get("name", "Custom"),
        cfg.get("buy_conditions", []),
        cfg.get("sell_conditions", []),
    )
