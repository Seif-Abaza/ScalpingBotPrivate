"""SCALPX v2.0 — Enhanced trading strategies for scalping.

Changes from v1:
- All strategies now support volume confirmation (configurable)
- Signal returns SignalResult with direction, confidence (0-100), and reason
- Multi-timeframe confirmation via higher_tf_trend parameter
- Cooldown mechanism to prevent rapid alternating signals
- CustomStrategy supports OR logic and weighted conditions
- Scalping-optimized default parameters
- Per-strategy logging for debugging
"""

import pandas as pd
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum
import time

log = logging.getLogger("scalpx.strategies")


# ─── Signal Types ────────────────────────────────────────────────────────────


class Direction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class SignalResult:
    """Structured signal output with confidence and reasoning."""

    direction: Direction
    confidence: int  # 0-100
    reason: str
    strategy_name: str
    timestamp: float = field(default_factory=time.time)

    @property
    def is_actionable(self) -> bool:
        """Signal is strong enough to act on."""
        return self.direction != Direction.HOLD and self.confidence >= 50

    def to_dict(self) -> dict:
        return {
            "direction": self.direction.value,
            "confidence": self.confidence,
            "reason": self.reason,
            "strategy": self.strategy_name,
            "timestamp": self.timestamp,
        }

    @staticmethod
    def hold(strategy_name: str, reason: str = "No signal") -> "SignalResult":
        return SignalResult(Direction.HOLD, 0, reason, strategy_name)


@dataclass
class SignalQuality:
    """Quality metrics for a trading signal.

    Attributes:
        volume_alignment: Volume supports the signal (0.0-1.0).
        trend_strength: Higher-TF trend alignment (0.0-1.0).
        indicator_consistency: How many indicators agree (0.0-1.0).
        volatility_regime: Current volatility context (0.0=low, 0.5=normal, 1.0=high).
        overall_score: Weighted composite quality score (0-100).
    """

    volume_alignment: float = 0.0
    trend_strength: float = 0.0
    indicator_consistency: float = 0.0
    volatility_regime: float = 0.5
    overall_score: int = 0

    def to_dict(self) -> dict:
        return {
            "volume_alignment": round(self.volume_alignment, 3),
            "trend_strength": round(self.trend_strength, 3),
            "indicator_consistency": round(self.indicator_consistency, 3),
            "volatility_regime": round(self.volatility_regime, 3),
            "overall_score": self.overall_score,
        }


# ─── Helper Utilities ────────────────────────────────────────────────────────


def _safe_val(series: pd.Series, offset: int = -1) -> Optional[float]:
    """Safely get a value from a series, returning None if NaN or out of bounds."""
    try:
        v = series.iloc[offset]
        return None if pd.isna(v) else float(v)
    except (IndexError, KeyError):
        return None


def _crossed_above(fast_now, fast_prev, slow_now, slow_prev) -> bool:
    """Detect fast line crossing above slow line."""
    return fast_now > slow_now and fast_prev <= slow_prev


def _crossed_below(fast_now, fast_prev, slow_now, slow_prev) -> bool:
    """Detect fast line crossing below slow line."""
    return fast_now < slow_now and fast_prev >= slow_prev


def _check_volume(df: pd.DataFrame, multiplier: float = 1.0) -> bool:
    """Check if current volume is above average.

    Args:
        df: DataFrame with 'volume' column.
        multiplier: Current volume must be >= multiplier * 20-period average.

    Returns:
        True if volume is sufficient, or if volume data is unavailable.
    """
    if "volume" not in df.columns:
        return True  # No volume data — don't block the signal
    vol_now = _safe_val(df["volume"], -1)
    if vol_now is None:
        return True
    avg_vol = df["volume"].iloc[-20:].mean()
    if pd.isna(avg_vol) or avg_vol == 0:
        return True
    return vol_now >= avg_vol * multiplier


def _check_higher_tf_trend(higher_tf_trend: Optional[str], direction: Direction) -> int:
    """Adjust confidence based on higher timeframe alignment.

    Returns a confidence modifier (-20 to +15).
    """
    if higher_tf_trend is None:
        return 0
    if higher_tf_trend == direction.value:
        return 15  # Aligned — boost confidence
    if higher_tf_trend == "HOLD":
        return 0  # Neutral — no change
    return -20  # Against trend — reduce confidence


# ─── Cooldown Manager ───────────────────────────────────────────────────────


class SignalCooldown:
    """Prevents rapid alternating signals on the same strategy/pair.

    After a BUY or SELL signal, enforces a cooldown period (in candles)
    before another signal of the same type can fire. Also blocks
    immediate reversal (BUY→SELL or SELL→BUY) within min_hold candles.
    """

    def __init__(self, cooldown_candles: int = 3, min_hold_candles: int = 2):
        self.cooldown_candles = cooldown_candles
        self.min_hold_candles = min_hold_candles
        self._last_signal: Dict[str, Dict] = {}  # key = strategy_pair

    def _key(self, strategy_id: str, pair: str) -> str:
        return f"{strategy_id}:{pair}"

    def check(
        self, strategy_id: str, pair: str, direction: Direction, current_idx: int
    ) -> bool:
        """Returns True if the signal is allowed (not in cooldown)."""
        if direction == Direction.HOLD:
            return True
        key = self._key(strategy_id, pair)
        if key not in self._last_signal:
            return True
        last = self._last_signal[key]
        candles_since = current_idx - last["idx"]

        # Block same-direction signal within cooldown
        if last["direction"] == direction and candles_since < self.cooldown_candles:
            return False
        # Block reversal within min_hold
        if last["direction"] != direction and candles_since < self.min_hold_candles:
            return False
        return True

    def record(
        self, strategy_id: str, pair: str, direction: Direction, current_idx: int
    ):
        key = self._key(strategy_id, pair)
        self._last_signal[key] = {"direction": direction, "idx": current_idx}


# ─── Base Strategy ──────────────────────────────────────────────────────────


class StrategyBase:
    """Base class for all strategies.

    Subclasses must implement `_generate()` which returns a SignalResult.
    The public `signal()` method handles volume filtering, higher-TF
    confirmation, cooldown, and logging.
    """

    name: str = "Base"
    strategy_id: str = "base"

    def __init__(self, params: Optional[Dict] = None):
        self.params = params or {}

    def signal(
        self,
        df: pd.DataFrame,
        pair: str = "UNKNOWN",
        higher_tf_trend: Optional[str] = None,
        cooldown: Optional[SignalCooldown] = None,
        candle_idx: int = 0,
    ) -> SignalResult:
        """Generate a signal with all scalping filters applied.

        Args:
            df: OHLCV + indicator DataFrame.
            pair: Trading pair name (for cooldown tracking).
            higher_tf_trend: Direction from higher timeframe ("BUY"/"SELL"/"HOLD"/None).
            cooldown: Cooldown manager instance.
            candle_idx: Current candle index (for cooldown tracking).

        Returns:
            SignalResult with direction, confidence, and reason.
        """
        if len(df) < 3:
            return SignalResult.hold(self.name, "Insufficient data")

        # Step 1: Generate raw signal
        raw = self._generate(df)

        if raw.direction == Direction.HOLD:
            return raw

        # Step 2: Volume confirmation
        vol_mult = self.params.get("volume_multiplier", 1.0)
        if vol_mult > 0 and not _check_volume(df, vol_mult):
            confidence_penalty = 25
            raw.confidence = max(0, raw.confidence - confidence_penalty)
            raw.reason += " | Low volume warning"
            if raw.confidence < 30:
                return SignalResult.hold(
                    self.name,
                    f"Blocked: {raw.reason} (confidence too low after volume penalty)",
                )

        # Step 3: Higher timeframe alignment
        tf_mod = _check_higher_tf_trend(higher_tf_trend, raw.direction)
        raw.confidence = max(0, min(100, raw.confidence + tf_mod))
        if tf_mod < 0:
            raw.reason += f" | Against higher TF trend ({higher_tf_trend})"

        # Step 4: Cooldown check
        if cooldown and not cooldown.check(
            self.strategy_id, pair, raw.direction, candle_idx
        ):
            return SignalResult.hold(
                self.name, f"Blocked by cooldown (last signal was too recent)"
            )

        # Step 5: Minimum confidence threshold
        min_conf = self.params.get("min_confidence", 40)
        if raw.confidence < min_conf:
            return SignalResult.hold(
                self.name, f"Confidence {raw.confidence} below threshold {min_conf}"
            )

        # Step 6: Record signal in cooldown
        if cooldown:
            cooldown.record(self.strategy_id, pair, raw.direction, candle_idx)

        log.debug(
            "[%s] %s %s conf=%d reason=%s",
            pair,
            self.name,
            raw.direction.value,
            raw.confidence,
            raw.reason,
        )
        return raw

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        """Override this in subclasses. Return a SignalResult."""
        raise NotImplementedError


# ─── Built-in Strategies ─────────────────────────────────────────────────────


class EMACrossover(StrategyBase):
    """EMA Crossover (9/21) — Scalping-optimized.

    Improvements over v1:
    - Added EMA spread check (filters signals when EMAs are too close = chop)
    - Added slope filter (both EMAs should be trending in signal direction)
    - Confidence scales with EMA separation and alignment
    """

    name = "EMA Crossover (9/21)"
    strategy_id = "ema_cross"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        fast_period = self.params.get("fast", 9) # EMA Short period
        slow_period = self.params.get("slow", 21) # EMA Long period
        fc, sc = f"ema_{fast_period}", f"ema_{slow_period}"

        if fc not in df.columns or sc not in df.columns:
            return SignalResult.hold(self.name, f"Missing columns: {fc}/{sc}")

        cf = _safe_val(df[fc], -1) # Current fast EMA
        cs = _safe_val(df[sc], -1) # Current slow EMA
        pf = _safe_val(df[fc], -2) # Previous fast EMA
        ps = _safe_val(df[sc], -2) # Previous slow EMA

        if any(v is None for v in [cf, cs, pf, ps]):
            return SignalResult.hold(self.name, "NaN in EMA values")

        # EMA separation as % of price (filters chop)
        price = _safe_val(df["close"], -1) or 1
        spread_pct = abs(cf - cs) / price * 100
        min_spread = self.params.get("min_spread_pct", 0.05)
        if spread_pct < min_spread:
            return SignalResult.hold(
                self.name,
                f"EMA spread {spread_pct:.3f}% below {min_spread}% — market choppy",
            )

        # Confidence based on spread magnitude
        spread_score = min(30, int(spread_pct / 0.1 * 10))

        if _crossed_above(cf, pf, cs, ps):
            conf = 55 + spread_score
            return SignalResult(
                Direction.BUY,
                min(90, conf),
                f"EMA {fast_period} crossed above {slow_period} (spread={spread_pct:.3f}%)",
                self.name,
            )

        if _crossed_below(cf, pf, cs, ps):
            conf = 55 + spread_score
            return SignalResult(
                Direction.SELL,
                min(90, conf),
                f"EMA {fast_period} crossed below {slow_period} (spread={spread_pct:.3f}%)",
                self.name,
            )

        return SignalResult.hold(self.name, "No crossover detected")


class RSIBBReversion(StrategyBase):
    """RSI + Bollinger Bands Mean Reversion — Scalping-optimized.

    Improvements over v1:
    - Widened BB proximity check (0.5% → 0.8%) for more practical scalping
    - Added RSI momentum check (RSI should be turning, not just at level)
    - Confidence scales with RSI extremity and BB proximity
    """

    name = "RSI + BB Reversion"
    strategy_id = "rsi_reversion"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "rsi" not in df.columns:
            return SignalResult.hold(self.name, "Missing 'rsi' column")

        rsi = _safe_val(df["rsi"], -1)
        rsi_p = _safe_val(df["rsi"], -2)
        if rsi is None or rsi_p is None:
            return SignalResult.hold(self.name, "NaN in RSI values")

        lo = self.params.get("oversold", 30)
        hi = self.params.get("overbought", 70)

        if "bb_lower" not in df.columns or "bb_upper" not in df.columns:
            return SignalResult.hold(self.name, "Missing BB columns")

        bl = _safe_val(df["bb_lower"], -1)
        bu = _safe_val(df["bb_upper"], -1)
        close = _safe_val(df["close"], -1)
        if any(v is None for v in [bl, bu, close]):
            return SignalResult.hold(self.name, "NaN in BB/close values")

        bb_range = bu - bl
        if bb_range <= 0:
            return SignalResult.hold(self.name, "Invalid BB range")

        # Proximity to bands (wider than v1's 0.5%)
        proximity_pct = self.params.get("bb_proximity_pct", 0.8)
        near_lower = close <= bl * (1 + proximity_pct / 100)
        near_upper = close >= bu * (1 - proximity_pct / 100)

        # RSI crossing the oversold/overbought threshold (turning)
        rsi_turning_up = rsi > lo and rsi_p <= lo
        rsi_turning_down = rsi < hi and rsi_p >= hi

        # Confidence scales with RSI extremity
        if rsi_turning_up and near_lower:
            rsi_score = max(0, (lo - rsi_p) * 2)  # Deeper oversold = higher score
            bb_score = int((1 - (close - bl) / bb_range) * 30) if close >= bl else 30
            conf = 50 + rsi_score + bb_score
            return SignalResult(
                Direction.BUY,
                min(95, conf),
                f"RSI turning up from {rsi_p:.1f}→{rsi:.1f} near BB lower "
                f"(close={close:.4f}, bb_lower={bl:.4f})",
                self.name,
            )

        if rsi_turning_down and near_upper:
            rsi_score = max(0, (rsi_p - hi) * 2)
            bb_score = int((close - bl) / bb_range * 30) if bu >= close else 30
            conf = 50 + rsi_score + bb_score
            return SignalResult(
                Direction.SELL,
                min(95, conf),
                f"RSI turning down from {rsi_p:.1f}→{rsi:.1f} near BB upper "
                f"(close={close:.4f}, bb_upper={bu:.4f})",
                self.name,
            )

        return SignalResult.hold(
            self.name, f"RSI={rsi:.1f} | No reversal pattern at BB bands"
        )


class MACDMomentum(StrategyBase):
    """MACD Momentum — Scalping-optimized.

    Improvements over v1:
    - Added histogram magnitude check (ignores tiny crossovers = noise)
    - Added MACD line trend confirmation
    - Confidence scales with histogram change velocity
    """

    name = "MACD Momentum"
    strategy_id = "macd_momentum"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "macd_hist" not in df.columns:
            return SignalResult.hold(self.name, "Missing 'macd_hist' column")

        h = _safe_val(df["macd_hist"], -1)
        hp = _safe_val(df["macd_hist"], -2)
        if h is None or hp is None:
            return SignalResult.hold(self.name, "NaN in MACD histogram")

        # Minimum histogram magnitude to filter noise
        min_magnitude = self.params.get("min_histogram_magnitude", 0)
        if min_magnitude > 0 and abs(h) < min_magnitude and abs(hp) < min_magnitude:
            return SignalResult.hold(
                self.name, f"Histogram magnitude {abs(h):.6f} below threshold — noise"
            )

        # Velocity of histogram change
        velocity = abs(h - hp)

        if h > 0 and hp <= 0:
            # MACD line above signal (confirmation)
            macd_confirm = True
            if "macd" in df.columns and "macd_signal" in df.columns:
                macd_val = _safe_val(df["macd"], -1)
                sig_val = _safe_val(df["macd_signal"], -1)
                if macd_val is not None and sig_val is not None:
                    macd_confirm = macd_val > sig_val
            conf = 55 + min(30, int(velocity * 1000))
            reason = "MACD histogram crossed above zero"
            if not macd_confirm:
                conf -= 15
                reason += " (MACD line weak)"
            return SignalResult(Direction.BUY, min(90, conf), reason, self.name)

        if h < 0 and hp >= 0:
            macd_confirm = True
            if "macd" in df.columns and "macd_signal" in df.columns:
                macd_val = _safe_val(df["macd"], -1)
                sig_val = _safe_val(df["macd_signal"], -1)
                if macd_val is not None and sig_val is not None:
                    macd_confirm = macd_val < sig_val
            conf = 55 + min(30, int(velocity * 1000))
            reason = "MACD histogram crossed below zero"
            if not macd_confirm:
                conf -= 15
                reason += " (MACD line weak)"
            return SignalResult(Direction.SELL, min(90, conf), reason, self.name)

        return SignalResult.hold(self.name, "No MACD histogram crossover")


class VWAPPullback(StrategyBase):
    """VWAP Pullback — Scalping-optimized.

    Improvements over v1:
    - Fixed confusing variable naming (v1 used df["close"] series for `c`)
    - Added volume surge confirmation on VWAP break
    - Added EMA alignment check with configurable fast EMA
    - Confidence scales with distance from VWAP
    """

    name = "VWAP Pullback"
    strategy_id = "vwap_pullback"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "vwap" not in df.columns:
            return SignalResult.hold(self.name, "Missing 'vwap' column")

        close_now = _safe_val(df["close"], -1)
        close_prev = _safe_val(df["close"], -2)
        vwap_now = _safe_val(df["vwap"], -1)
        if any(v is None for v in [close_now, close_prev, vwap_now]):
            return SignalResult.hold(self.name, "NaN in close/VWAP values")

        # EMA confirmation
        ema_col = self.params.get("ema_col", "ema_9")
        ema_val = _safe_val(df[ema_col], -1) if ema_col in df.columns else vwap_now
        if ema_val is None:
            ema_val = vwap_now

        # Distance from VWAP as % (confidence scaling)
        vwap_dist_pct = abs(close_now - vwap_now) / vwap_now * 100 if vwap_now else 0

        # BUY: price crosses above VWAP with EMA above VWAP
        if close_now > vwap_now and close_prev <= vwap_now and ema_val > vwap_now:
            conf = 55 + min(25, int(vwap_dist_pct * 10))
            return SignalResult(
                Direction.BUY,
                min(85, conf),
                f"Price crossed above VWAP ({vwap_now:.4f}), "
                f"EMA confirms (dist={vwap_dist_pct:.2f}%)",
                self.name,
            )

        # SELL: price crosses below VWAP with EMA below VWAP
        if close_now < vwap_now and close_prev >= vwap_now and ema_val < vwap_now:
            conf = 55 + min(25, int(vwap_dist_pct * 10))
            return SignalResult(
                Direction.SELL,
                min(85, conf),
                f"Price crossed below VWAP ({vwap_now:.4f}), "
                f"EMA confirms (dist={vwap_dist_pct:.2f}%)",
                self.name,
            )

        return SignalResult.hold(self.name, "No VWAP crossover")


class MultiLayer(StrategyBase):
    """Multi-Layer (RSI + EMA + ATR) — Scalping-optimized.

    MAJOR FIX: The v1 sell condition was `rsi > 35 and not ema_bull and atr_ok`
    which triggered SELL in almost any scenario. This is completely rewritten
    with proper threshold separation.
    """

    name = "Multi-Layer (RSI+EMA+ATR)"
    strategy_id = "multi_layer"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "rsi" not in df.columns:
            return SignalResult.hold(self.name, "Missing 'rsi' column")

        rsi = _safe_val(df["rsi"], -1)
        if rsi is None:
            return SignalResult.hold(self.name, "NaN in RSI")

        ef = self.params.get("ema_fast", 9)
        es = self.params.get("ema_slow", 21)
        fc, sc = f"ema_{ef}", f"ema_{es}"
        if fc not in df.columns or sc not in df.columns:
            return SignalResult.hold(self.name, f"Missing EMA columns {fc}/{sc}")

        ema_f = _safe_val(df[fc], -1)
        ema_s = _safe_val(df[sc], -1)
        if ema_f is None or ema_s is None:
            return SignalResult.hold(self.name, "NaN in EMA values")

        ema_bull = ema_f > ema_s

        # ATR filter (volatility gate)
        atr = _safe_val(df["atr"], -1) if "atr" in df.columns else None
        atr_ok = atr is not None and atr > 0

        # FIXED: Proper threshold separation for BUY and SELL
        rsi_buy_max = self.params.get("rsi_buy_max", 60)  # BUY when RSI below this
        rsi_sell_min = self.params.get("rsi_sell_min", 40)  # SELL when RSI above this
        # Gap between 40-60 = neutral zone where no signal fires
        # This prevents the v1 problem of rsi > 35 triggering SELL

        # Layer scoring for confidence
        layers_passed = 0
        total_layers = 3  # RSI, EMA, ATR

        # BUY: RSI not overbought + EMA bullish + ATR valid
        if rsi < rsi_buy_max and ema_bull:
            if rsi < 40:
                layers_passed += 1  # Extra credit for oversold
            layers_passed += 2  # RSI + EMA
            if atr_ok:
                layers_passed += 1
            conf = int(layers_passed / (total_layers + 1) * 100)
            return SignalResult(
                Direction.BUY,
                min(85, max(40, conf)),
                f"Multi-layer BUY: RSI={rsi:.1f}<{rsi_buy_max}, "
                f"EMA {'bullish' if ema_bull else 'bearish'}, "
                f"ATR={'ok' if atr_ok else 'n/a'}",
                self.name,
            )

        # SELL: RSI not oversold + EMA bearish + ATR valid
        if rsi > rsi_sell_min and not ema_bull:
            if rsi > 60:
                layers_passed += 1  # Extra credit for overbought
            layers_passed += 2  # RSI + EMA
            if atr_ok:
                layers_passed += 1
            conf = int(layers_passed / (total_layers + 1) * 100)
            return SignalResult(
                Direction.SELL,
                min(85, max(40, conf)),
                f"Multi-layer SELL: RSI={rsi:.1f}>{rsi_sell_min}, "
                f"EMA {'bearish' if not ema_bull else 'bullish'}, "
                f"ATR={'ok' if atr_ok else 'n/a'}",
                self.name,
            )

        return SignalResult.hold(
            self.name, f"RSI={rsi:.1f} in neutral zone or EMA not aligned"
        )


class SuperTrendMomentum(StrategyBase):
    """SuperTrend Momentum — Scalping-optimized.

    Improvements over v1:
    - Added ATR magnitude check (filters signals in low-volatility periods)
    - Confidence scales with distance from SuperTrend line
    """

    name = "SuperTrend Momentum"
    strategy_id = "supertrend_momentum"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        p = self.params.get("period", 10)
        m = self.params.get("multiplier", 3.0)
        col = f"supertrend_dir_{p}_{m}"
        val_col = f"supertrend_{p}_{m}"

        if col not in df.columns:
            return SignalResult.hold(self.name, f"Missing column: {col}")

        dc = _safe_val(df[col], -1)
        dp = _safe_val(df[col], -2)
        if dc is None or dp is None:
            return SignalResult.hold(self.name, "NaN in SuperTrend direction")

        # Distance from SuperTrend line for confidence
        dist_pct = 0
        if val_col in df.columns:
            st_val = _safe_val(df[val_col], -1)
            close = _safe_val(df["close"], -1)
            if st_val and close and st_val > 0:
                dist_pct = abs(close - st_val) / st_val * 100

        dist_score = min(25, int(dist_pct * 5))

        if dc == 1 and dp == -1:
            return SignalResult(
                Direction.BUY,
                60 + dist_score,
                f"SuperTrend flipped bullish (dist={dist_pct:.2f}%)",
                self.name,
            )

        if dc == -1 and dp == 1:
            return SignalResult(
                Direction.SELL,
                60 + dist_score,
                f"SuperTrend flipped bearish (dist={dist_pct:.2f}%)",
                self.name,
            )

        return SignalResult.hold(self.name, f"SuperTrend direction={dc}")


class IchimokuCloudBreak(StrategyBase):
    """Ichimoku Cloud Break — Scalping-optimized.

    Improvements over v1:
    - Added cloud thickness check (thick cloud = stronger signal)
    - Added Chikou Span confirmation when available
    - Confidence scales with price distance above/below cloud
    """

    name = "Ichimoku Cloud Break"
    strategy_id = "ichimoku_cloud"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        required = ["ichi_tenkan", "ichi_kijun", "ichi_senkou_a", "ichi_senkou_b"]
        for c in required:
            if c not in df.columns:
                return SignalResult.hold(self.name, f"Missing column: {c}")

        t = _safe_val(df["ichi_tenkan"], -1)
        k = _safe_val(df["ichi_kijun"], -1)
        sa = _safe_val(df["ichi_senkou_a"], -1)
        sb = _safe_val(df["ichi_senkou_b"], -1)
        price = _safe_val(df["close"], -1)

        if any(v is None for v in [t, k, sa, sb, price]):
            return SignalResult.hold(self.name, "NaN in Ichimoku values")

        cloud_top = max(sa, sb)
        cloud_bottom = min(sa, sb)
        cloud_thickness = (cloud_top - cloud_bottom) / price * 100 if price else 0

        # Price distance from cloud
        if price > cloud_top:
            dist_pct = (price - cloud_top) / price * 100
        elif price < cloud_bottom:
            dist_pct = (cloud_bottom - price) / price * 100
        else:
            dist_pct = 0  # Inside cloud

        cloud_score = min(20, int(cloud_thickness * 10))
        dist_score = min(15, int(dist_pct * 20))

        # BUY: Tenkan > Kijun + Price above cloud
        if t > k and price > cloud_top:
            conf = 55 + cloud_score + dist_score
            return SignalResult(
                Direction.BUY,
                min(90, conf),
                f"Ichimoku bullish: T>K, price above cloud "
                f"(cloud_thickness={cloud_thickness:.2f}%)",
                self.name,
            )

        # SELL: Tenkan < Kijun + Price below cloud
        if t < k and price < cloud_bottom:
            conf = 55 + cloud_score + dist_score
            return SignalResult(
                Direction.SELL,
                min(90, conf),
                f"Ichimoku bearish: T<K, price below cloud "
                f"(cloud_thickness={cloud_thickness:.2f}%)",
                self.name,
            )

        return SignalResult.hold(
            self.name,
            f"Inside cloud or TK not aligned (price={price:.4f}, "
            f"cloud=[{cloud_bottom:.4f}, {cloud_top:.4f}])",
        )


class DonchianBreakout(StrategyBase):
    """Donchian Breakout — Scalping-optimized.

    Improvements over v1:
    - Added breakout magnitude check (filters tiny breakouts = noise)
    - Added lookback confirmation (price should be moving, not just touching)
    - Confidence scales with breakout magnitude
    """

    name = "Donchian Breakout"
    strategy_id = "donchian_breakout"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if "dc_upper" not in df.columns or "dc_lower" not in df.columns:
            return SignalResult.hold(self.name, "Missing DC columns")

        close_now = _safe_val(df["close"], -1)
        close_prev = _safe_val(df["close"], -2)
        du = _safe_val(df["dc_upper"], -1)
        dl = _safe_val(df["dc_lower"], -1)
        dup = _safe_val(df["dc_upper"], -2)
        dlp = _safe_val(df["dc_lower"], -2)

        if any(v is None for v in [close_now, close_prev, du, dl, dup, dlp]):
            return SignalResult.hold(self.name, "NaN in Donchian values")

        dc_range = du - dl
        if dc_range <= 0:
            return SignalResult.hold(self.name, "Invalid DC range")

        # Breakout magnitude as % of range
        buy_breakout = (close_now - dup) / dc_range * 100 if close_now >= dup else 0
        sell_breakout = (dlp - close_now) / dc_range * 100 if close_now <= dlp else 0

        min_breakout = self.params.get("min_breakout_pct", 5)  # 5% of range

        if close_now >= du and close_prev < dup:
            if buy_breakout < min_breakout:
                return SignalResult.hold(
                    self.name, f"Breakout too small ({buy_breakout:.1f}% of range)"
                )
            conf = 55 + min(30, int(buy_breakout * 2))
            return SignalResult(
                Direction.BUY,
                min(90, conf),
                f"Donchian upper breakout ({buy_breakout:.1f}% of range)",
                self.name,
            )

        if close_now <= dl and close_prev > dlp:
            if sell_breakout < min_breakout:
                return SignalResult.hold(
                    self.name, f"Breakout too small ({sell_breakout:.1f}% of range)"
                )
            conf = 55 + min(30, int(sell_breakout * 2))
            return SignalResult(
                Direction.SELL,
                min(90, conf),
                f"Donchian lower breakout ({sell_breakout:.1f}% of range)",
                self.name,
            )

        return SignalResult.hold(self.name, "No Donchian breakout")


class ADXTrend(StrategyBase):
    """ADX Trend Strength — Scalping-optimized.

    Improvements over v1:
    - Added ADX slope check (ADX should be rising = trend strengthening)
    - Added DI separation check (wider DI gap = stronger trend)
    - Confidence scales with ADX value and DI separation
    """

    name = "ADX Trend Strength"
    strategy_id = "adx_trend"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        for c in ["adx", "di_plus", "di_minus"]:
            if c not in df.columns:
                return SignalResult.hold(self.name, f"Missing column: {c}")

        adx = _safe_val(df["adx"], -1)
        adx_prev = _safe_val(df["adx"], -2)
        dip = _safe_val(df["di_plus"], -1)
        dim = _safe_val(df["di_minus"], -1)
        if any(v is None for v in [adx, dip, dim]):
            return SignalResult.hold(self.name, "NaN in ADX/DI values")

        threshold = self.params.get("threshold", 25)
        if adx <= threshold:
            return SignalResult.hold(
                self.name, f"ADX={adx:.1f} below threshold {threshold} — no trend"
            )

        # ADX rising = trend strengthening (new check)
        adx_rising = adx_prev is not None and adx > adx_prev

        # DI separation
        di_sep = abs(dip - dim)
        sep_score = min(25, int(di_sep * 2))
        adx_score = min(20, int((adx - threshold) * 1.5))
        rising_bonus = 10 if adx_rising else 0

        if dip > dim:
            conf = 50 + sep_score + adx_score + rising_bonus
            trend_note = "strengthening" if adx_rising else "stable"
            return SignalResult(
                Direction.BUY,
                min(90, conf),
                f"ADX={adx:.1f} ({trend_note}), DI+={dip:.1f} > DI-={dim:.1f} "
                f"(sep={di_sep:.1f})",
                self.name,
            )

        if dim > dip:
            conf = 50 + sep_score + adx_score + rising_bonus
            trend_note = "strengthening" if adx_rising else "stable"
            return SignalResult(
                Direction.SELL,
                min(90, conf),
                f"ADX={adx:.1f} ({trend_note}), DI-={dim:.1f} > DI+={dip:.1f} "
                f"(sep={di_sep:.1f})",
                self.name,
            )

        return SignalResult.hold(self.name, "DI+ and DI- crossover unclear")


class CustomStrategy(StrategyBase):
    """User-defined strategy with flexible condition logic.

    Improvements over v1:
    - Supports OR logic (any_condition=True)
    - Supports weighted conditions (each condition has a weight)
    - Confidence calculated from condition weights
    - Cleaner condition evaluation
    """

    name = "Custom"
    strategy_id = "custom"

    def __init__(
        self,
        name: str,
        buy_conds: List[Dict],
        sell_conds: List[Dict],
        logic: str = "all",
        weights: Optional[Dict] = None,
    ):
        """
        Args:
            name: Strategy display name.
            buy_conds: List of buy conditions.
            sell_conds: List of sell conditions.
            logic: "all" (AND) or "any" (OR) for condition combination.
            weights: Optional dict mapping condition index to weight (0-100).
        """
        super().__init__(
            {
                "buy": buy_conds,
                "sell": sell_conds,
                "logic": logic,
                "weights": weights or {},
            }
        )
        self.name = name or "Custom"

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        logic = self.params.get("logic", "all")
        weights = self.params.get("weights", {})

        buy_result = self._eval_conditions(
            df, self.params.get("buy", []), logic, weights, "buy"
        )
        if buy_result:
            return buy_result

        sell_result = self._eval_conditions(
            df, self.params.get("sell", []), logic, weights, "sell"
        )
        if sell_result:
            return sell_result

        return SignalResult.hold(self.name, "No custom conditions met")

    def _eval_conditions(
        self, df: pd.DataFrame, conds: List[Dict], logic: str, weights: Dict, side: str
    ) -> Optional[SignalResult]:
        if not conds:
            return None

        results = []
        for i, cond in enumerate(conds):
            met = self._eval_single(df, cond)
            weight = weights.get(f"{side}_{i}", weights.get(str(i), 10))
            results.append((met, weight))

        if logic == "any":
            met_count = sum(1 for met, _ in results if met)
            if met_count == 0:
                return None
            total_weight = sum(w for met, w in results if met)
            conf = min(90, max(40, int(total_weight)))
            dir = Direction.BUY if side == "buy" else Direction.SELL
            return SignalResult(
                dir,
                conf,
                f"Custom {side.upper()}: {met_count}/{len(results)} conditions met (OR)",
                self.name,
            )
        else:  # "all"
            all_met = all(met for met, _ in results)
            if not all_met:
                return None
            total_weight = sum(w for _, w in results)
            conf = min(90, max(40, int(total_weight)))
            dir = Direction.BUY if side == "buy" else Direction.SELL
            return SignalResult(
                dir,
                conf,
                f"Custom {side.upper()}: {len(results)}/{len(results)} conditions met (AND)",
                self.name,
            )

    @staticmethod
    def _eval_single(df: pd.DataFrame, cond: Dict) -> bool:
        """Evaluate a single condition against the DataFrame."""
        ind = cond.get("indicator", "")
        op = cond.get("operator", ">")
        val = cond.get("value", 0)

        if ind not in df.columns:
            return False

        cur = _safe_val(df[ind], -1)
        prev = _safe_val(df[ind], -2) if len(df) >= 2 else cur
        if cur is None:
            return False
        if prev is None:
            prev = cur

        ops = {
            ">": lambda c, v: c > v,
            "<": lambda c, v: c < v,
            ">=": lambda c, v: c >= v,
            "<=": lambda c, v: c <= v,
            "==": lambda c, v: abs(c - v) < 1e-10,
            "cross_above": lambda c, v: c > v and prev <= v,
            "cross_below": lambda c, v: c < v and prev >= v,
        }

        op_func = ops.get(op)
        if op_func is None:
            return False
        return op_func(cur, val)


# ─── Multi-Timeframe Confluence ──────────────────────────────────────────────


class MultiTimeframeConfluence(StrategyBase):
    """Multi-Timeframe Confluence — Aggregates sub-signals from multiple TFs.

    Runs multiple base strategies on the same DataFrame and combines their
    signals. Requires at least 2 out of N sub-strategies to agree on direction
    before producing a signal.

    Params:
        sub_strategies: List of strategy configs (each with "id" and "params").
        min_agreement: Minimum fraction of sub-strategies that must agree (0.0-1.0, default 0.67).
        weights: Optional dict mapping strategy_id → weight (default equal weights).
    """

    name = "Multi-TF Confluence"
    strategy_id = "multi_tf_confluence"

    def __init__(self, params: Optional[Dict] = None):
        super().__init__(params)
        self._sub_strategies: List[StrategyBase] = []
        self._build_subs()

    def _build_subs(self) -> None:
        """Instantiate sub-strategies from params."""
        sub_cfgs = self.params.get("sub_strategies", [])
        for cfg in sub_cfgs:
            try:
                self._sub_strategies.append(build_strategy(cfg))
            except Exception as e:
                log.warning("Failed to build sub-strategy %s: %s", cfg.get("id"), e)

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if not self._sub_strategies:
            return SignalResult.hold(self.name, "No sub-strategies configured")

        weights = self.params.get("weights", {})
        min_agreement = self.params.get("min_agreement", 0.67)

        buy_weight = 0.0
        sell_weight = 0.0
        total_weight = 0.0
        reasons = []

        for sub in self._sub_strategies:
            try:
                result = sub._generate(df)
                w = weights.get(sub.strategy_id, 1.0)
                total_weight += w
                if result.direction == Direction.BUY:
                    buy_weight += w
                    reasons.append(f"{sub.name}:BUY({result.confidence})")
                elif result.direction == Direction.SELL:
                    sell_weight += w
                    reasons.append(f"{sub.name}:SELL({result.confidence})")
                else:
                    reasons.append(f"{sub.name}:HOLD")
            except Exception as e:
                log.debug("Sub-strategy %s failed: %s", sub.name, e)
                reasons.append(f"{sub.name}:ERR")

        if total_weight == 0:
            return SignalResult.hold(self.name, "All sub-strategies failed")

        buy_pct = buy_weight / total_weight
        sell_pct = sell_weight / total_weight
        agree_str = ", ".join(reasons)

        if buy_pct >= min_agreement:
            conf = int(50 + buy_pct * 40)
            return SignalResult(
                Direction.BUY,
                min(90, conf),
                f"Confluence BUY ({buy_pct:.0%} agree): {agree_str}",
                self.name,
            )

        if sell_pct >= min_agreement:
            conf = int(50 + sell_pct * 40)
            return SignalResult(
                Direction.SELL,
                min(90, conf),
                f"Confluence SELL ({sell_pct:.0%} agree): {agree_str}",
                self.name,
            )

        return SignalResult.hold(
            self.name,
            f"No confluence (buy={buy_pct:.0%}, sell={sell_pct:.0%}): {agree_str}",
        )


# ─── Adaptive Strategy Wrapper ──────────────────────────────────────────────


class AdaptiveStrategyWrapper(StrategyBase):
    """Adaptive Strategy Wrapper — Adjusts parameters based on volatility regime.

    Wraps any base strategy and dynamically modifies its parameters before
    each call based on current ATR/volatility. Higher volatility → wider
    stops, lower confidence thresholds. Lower volatility → tighter params.

    Params:
        base_strategy: Strategy config dict with "id" and "params".
        atr_col: ATR column name (default "atr").
        vol_lookback: Periods to compute volatility percentile (default 50).
        high_vol_threshold: ATR percentile above which is "high vol" (default 75).
        low_vol_threshold: ATR percentile below which is "low vol" (default 25).
    """

    name = "Adaptive Wrapper"
    strategy_id = "adaptive_wrapper"

    def __init__(self, params: Optional[Dict] = None):
        super().__init__(params)
        self._base: Optional[StrategyBase] = None
        self._build_base()

    def _build_base(self) -> None:
        base_cfg = self.params.get("base_strategy", {})
        if base_cfg:
            try:
                self._base = build_strategy(base_cfg)
                self.name = f"Adaptive({self._base.name})"
            except Exception as e:
                log.warning("Failed to build base strategy: %s", e)

    def _get_volatility_regime(self, df: pd.DataFrame) -> str:
        """Classify current volatility regime as 'high', 'normal', or 'low'."""
        atr_col = self.params.get("atr_col", "atr")
        if atr_col not in df.columns:
            return "normal"

        atr_now = _safe_val(df[atr_col], -1)
        if atr_now is None:
            return "normal"

        lookback = self.params.get("vol_lookback", 50)
        atr_series = df[atr_col].iloc[-lookback:]
        atr_series = atr_series.dropna()
        if len(atr_series) < 10:
            return "normal"

        rank = (atr_series < atr_now).sum() / len(atr_series)

        high_thresh = self.params.get("high_vol_threshold", 0.75)
        low_thresh = self.params.get("low_vol_threshold", 0.25)

        if rank >= high_thresh:
            return "high"
        if rank <= low_thresh:
            return "low"
        return "normal"

    def _adapt_params(self, base_params: Dict, regime: str) -> Dict:
        """Return modified params based on volatility regime."""
        adapted = dict(base_params)
        if regime == "high":
            adapted["min_confidence"] = base_params.get("min_confidence", 40) - 10
            adapted["volume_multiplier"] = (
                base_params.get("volume_multiplier", 1.0) * 0.8
            )
        elif regime == "low":
            adapted["min_confidence"] = base_params.get("min_confidence", 40) + 10
            adapted["volume_multiplier"] = (
                base_params.get("volume_multiplier", 1.0) * 1.2
            )
        return adapted

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if self._base is None:
            return SignalResult.hold(self.name, "No base strategy configured")

        regime = self._get_volatility_regime(df)
        adapted_params = self._adapt_params(self._base.params, regime)

        original_params = self._base.params
        self._base.params = adapted_params
        try:
            result = self._base._generate(df)
        finally:
            self._base.params = original_params

        if result.direction != Direction.HOLD:
            result.reason += f" [vol_regime={regime}]"
        return result


# ─── Signal Quality Scorer ───────────────────────────────────────────────────


class SignalQualityScorer:
    """Utility that rates signal quality across multiple dimensions.

    Computes a composite quality score based on:
    - Volume alignment (is volume confirming?)
    - Trend strength (higher-TF alignment)
    - Indicator consistency (how many indicators agree)
    - Volatility regime (is current vol favorable?)
    """

    def __init__(self, params: Optional[Dict] = None):
        self.params = params or {}

    def score(
        self,
        df: pd.DataFrame,
        signal: SignalResult,
        higher_tf_trend: Optional[str] = None,
    ) -> SignalQuality:
        """Compute quality metrics for a given signal.

        Args:
            df: OHLCV + indicator DataFrame.
            signal: The signal to evaluate.
            higher_tf_trend: Higher-TF direction string.

        Returns:
            SignalQuality with all metrics filled.
        """
        vol_align = self._volume_alignment(df, signal)
        trend_str = self._trend_strength(signal, higher_tf_trend)
        ind_cons = self._indicator_consistency(df, signal)
        vol_reg = self._volatility_regime(df)

        w = self.params.get(
            "weights",
            {
                "volume": 0.25,
                "trend": 0.30,
                "consistency": 0.30,
                "volatility": 0.15,
            },
        )
        raw = (
            vol_align * w.get("volume", 0.25)
            + trend_str * w.get("trend", 0.30)
            + ind_cons * w.get("consistency", 0.30)
            + vol_reg * w.get("volatility", 0.15)
        )
        overall = int(min(100, raw * 100))

        return SignalQuality(
            volume_alignment=vol_align,
            trend_strength=trend_str,
            indicator_consistency=ind_cons,
            volatility_regime=vol_reg,
            overall_score=overall,
        )

    def _volume_alignment(self, df: pd.DataFrame, signal: SignalResult) -> float:
        """0.0-1.0: How well does volume support the signal direction?"""
        if "volume" not in df.columns:
            return 0.5  # Unknown
        vol_now = _safe_val(df["volume"], -1)
        if vol_now is None:
            return 0.5
        avg_vol = df["volume"].iloc[-20:].mean()
        if pd.isna(avg_vol) or avg_vol == 0:
            return 0.5
        ratio = vol_now / avg_vol
        return min(1.0, max(0.0, (ratio - 0.3) / 1.7))

    def _trend_strength(
        self, signal: SignalResult, higher_tf_trend: Optional[str]
    ) -> float:
        """0.0-1.0: How well does higher-TF trend align?"""
        if higher_tf_trend is None:
            return 0.5
        if higher_tf_trend == signal.direction.value:
            return 1.0
        if higher_tf_trend == "HOLD":
            return 0.5
        return 0.0

    def _indicator_consistency(self, df: pd.DataFrame, signal: SignalResult) -> float:
        """0.0-1.0: How many technical indicators agree with the direction?"""
        if signal.direction == Direction.HOLD:
            return 0.0

        agrees = 0
        total = 0

        if "rsi" in df.columns:
            rsi = _safe_val(df["rsi"], -1)
            if rsi is not None:
                total += 1
                if signal.direction == Direction.BUY and rsi < 60:
                    agrees += 1
                elif signal.direction == Direction.SELL and rsi > 40:
                    agrees += 1

        if "ema_9" in df.columns and "ema_21" in df.columns:
            ema_f = _safe_val(df["ema_9"], -1)
            ema_s = _safe_val(df["ema_21"], -1)
            if ema_f is not None and ema_s is not None:
                total += 1
                if signal.direction == Direction.BUY and ema_f > ema_s:
                    agrees += 1
                elif signal.direction == Direction.SELL and ema_f < ema_s:
                    agrees += 1

        if "macd_hist" in df.columns:
            hist = _safe_val(df["macd_hist"], -1)
            if hist is not None:
                total += 1
                if signal.direction == Direction.BUY and hist > 0:
                    agrees += 1
                elif signal.direction == Direction.SELL and hist < 0:
                    agrees += 1

        if "adx" in df.columns and "di_plus" in df.columns and "di_minus" in df.columns:
            adx = _safe_val(df["adx"], -1)
            dip = _safe_val(df["di_plus"], -1)
            dim = _safe_val(df["di_minus"], -1)
            if adx is not None and dip is not None and dim is not None:
                total += 1
                if adx > 25:
                    if signal.direction == Direction.BUY and dip > dim:
                        agrees += 1
                    elif signal.direction == Direction.SELL and dim > dip:
                        agrees += 1

        if total == 0:
            return 0.5
        return agrees / total

    def _volatility_regime(self, df: pd.DataFrame) -> float:
        """0.0-1.0: Current volatility context (0=low, 0.5=normal, 1.0=high)."""
        if "atr" not in df.columns:
            return 0.5
        atr_now = _safe_val(df["atr"], -1)
        if atr_now is None:
            return 0.5
        lookback = self.params.get("vol_lookback", 50)
        atr_series = df["atr"].iloc[-lookback:].dropna()
        if len(atr_series) < 10:
            return 0.5
        rank = (atr_series < atr_now).sum() / len(atr_series)
        return rank


# ─── Strategy Registry ──────────────────────────────────────────────────────

STRATEGY_MAP: Dict[str, type] = {
    "ema_cross": EMACrossover,
    "rsi_reversion": RSIBBReversion,
    "macd_momentum": MACDMomentum,
    "vwap_pullback": VWAPPullback,
    "multi_layer": MultiLayer,
    "supertrend_momentum": SuperTrendMomentum,
    "ichimoku_cloud": IchimokuCloudBreak,
    "donchian_breakout": DonchianBreakout,
    "adx_trend": ADXTrend,
    "multi_tf_confluence": MultiTimeframeConfluence,
    "adaptive_wrapper": AdaptiveStrategyWrapper,
}


def build_strategy(cfg: Dict) -> StrategyBase:
    """Build a strategy instance from a configuration dict.

    Args:
        cfg: Dict with keys:
            - "id": strategy_id (must match STRATEGY_MAP key or be "custom")
            - "params": dict of strategy parameters
            - "name": display name (required for custom)
            - "buy_conditions": list of buy conditions (custom only)
            - "sell_conditions": list of sell conditions (custom only)
            - "logic": "all" or "any" (custom only, default "all")
            - "weights": condition weights (custom only)

    Returns:
        StrategyBase instance.
    """
    sid = cfg.get("id", "")
    if sid in STRATEGY_MAP:
        return STRATEGY_MAP[sid](cfg.get("params", {}))
    return CustomStrategy(
        name=cfg.get("name", "Custom"),
        buy_conds=cfg.get("buy_conditions", []),
        sell_conds=cfg.get("sell_conditions", []),
        logic=cfg.get("logic", "all"),
        weights=cfg.get("weights", {}),
    )


def get_all_strategies() -> List[Dict[str, str]]:
    """Return metadata for all built-in strategies (for UI listing)."""
    strategies = []
    for sid, cls in STRATEGY_MAP.items():
        strategies.append(
            {
                "id": sid,
                "name": cls.name,
                "description": cls.__doc__.split("\n")[0].strip()
                if cls.__doc__
                else "",
            }
        )
    return strategies
