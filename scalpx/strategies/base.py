"""Abstract base class for all trading strategies."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import pandas as pd

from scalpx.core.types import Direction, SignalResult

log = logging.getLogger("scalpx.strategies")


# ─── Helper Utilities ────────────────────────────────────────────────────────

def safe_val(series: pd.Series, offset: int = -1) -> float | None:
    """Safely get a value from a series, returning None if NaN or out of bounds."""
    try:
        v = series.iloc[offset]
        return None if pd.isna(v) else float(v)
    except (IndexError, KeyError):
        return None


def crossed_above(fast_now: float, fast_prev: float, slow_now: float, slow_prev: float) -> bool:
    """Detect fast line crossing above slow line."""
    return fast_now > slow_now and fast_prev <= slow_prev


def crossed_below(fast_now: float, fast_prev: float, slow_now: float, slow_prev: float) -> bool:
    """Detect fast line crossing below slow line."""
    return fast_now < slow_now and fast_prev >= slow_prev


def check_volume(df: pd.DataFrame, multiplier: float = 1.0) -> bool:
    """Check if current volume is above average."""
    if "volume" not in df.columns:
        return True
    vol_now = safe_val(df["volume"], -1)
    if vol_now is None:
        return True
    avg_vol = df["volume"].iloc[-20:].mean()
    if pd.isna(avg_vol) or avg_vol == 0:
        return True
    return vol_now >= avg_vol * multiplier


def check_higher_tf_trend(higher_tf_trend: str | None, direction: Direction) -> int:
    """Adjust confidence based on higher timeframe alignment. Returns modifier (-20 to +15)."""
    if higher_tf_trend is None:
        return 0
    if higher_tf_trend == direction.value:
        return 15
    if higher_tf_trend == "HOLD":
        return 0
    return -20


# ─── Cooldown Manager ─────────────────────────────────────────────────────

class SignalCooldown:
    """Prevents rapid alternating signals on the same strategy/pair."""

    def __init__(self, cooldown_candles: int = 3, min_hold_candles: int = 2):
        self.cooldown_candles = cooldown_candles
        self.min_hold_candles = min_hold_candles
        self._last_signal: Dict[str, Dict] = {}

    def _key(self, strategy_id: str, pair: str) -> str:
        return f"{strategy_id}:{pair}"

    def check(self, strategy_id: str, pair: str, direction: Direction, current_idx: int) -> bool:
        if direction == Direction.HOLD:
            return True
        key = self._key(strategy_id, pair)
        if key not in self._last_signal:
            return True
        last = self._last_signal[key]
        candles_since = current_idx - last["idx"]
        if last["direction"] == direction and candles_since < self.cooldown_candles:
            return False
        if last["direction"] != direction and candles_since < self.min_hold_candles:
            return False
        return True

    def record(self, strategy_id: str, pair: str, direction: Direction, current_idx: int) -> None:
        key = self._key(strategy_id, pair)
        self._last_signal[key] = {"direction": direction, "idx": current_idx}


# ─── Base Strategy ──────────────────────────────────────────────────────────

class StrategyBase(ABC):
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
        """Generate a signal with all filters applied."""
        if len(df) < 3:
            return SignalResult.hold(self.name, "Insufficient data")

        # Step 1: Generate raw signal
        raw = self._generate(df)
        if raw.direction == Direction.HOLD:
            log.debug("[%s] %s signal: HOLD - %s", pair, self.name, raw.reason)
            return raw

        # Step 2: Volume confirmation
        vol_mult = self.params.get("volume_multiplier", 1.0)
        if vol_mult > 0 and not check_volume(df, vol_mult):
            raw.confidence = max(0, raw.confidence - 25)
            raw.reason += " | Low volume warning"
            if raw.confidence < 30:
                log.debug("[%s] %s signal: BLOCKED (low volume) - %s", pair, self.name, raw.reason)
                return SignalResult.hold(self.name, f"Blocked: {raw.reason} (confidence too low)")

        # Step 3: Higher timeframe alignment
        tf_mod = check_higher_tf_trend(higher_tf_trend, raw.direction)
        raw.confidence = max(0, min(100, raw.confidence + tf_mod))
        if tf_mod < 0:
            raw.reason += f" | Against higher TF trend ({higher_tf_trend})"

        # Step 4: Cooldown check
        if cooldown and not cooldown.check(self.strategy_id, pair, raw.direction, candle_idx):
            log.debug("[%s] %s signal: BLOCKED (cooldown)", pair, self.name)
            return SignalResult.hold(self.name, "Blocked by cooldown")

        # Step 5: Minimum confidence threshold
        min_conf = self.params.get("min_confidence", 40)
        if raw.confidence < min_conf:
            log.debug("[%s] %s signal: BLOCKED (low confidence %d < %d)", pair, self.name, raw.confidence, min_conf)
            return SignalResult.hold(self.name, f"Confidence {raw.confidence} below {min_conf}")

        # Step 6: Record signal in cooldown
        if cooldown:
            cooldown.record(self.strategy_id, pair, raw.direction, candle_idx)

        log.info("[%s] %s signal: %s conf=%d reason=%s", pair, self.name, raw.direction.value, raw.confidence, raw.reason)
        return raw

    @abstractmethod
    def _generate(self, df: pd.DataFrame) -> SignalResult:
        """Override this in subclasses. Return a SignalResult."""
