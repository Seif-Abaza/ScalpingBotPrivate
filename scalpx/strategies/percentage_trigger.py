"""Percentage Trigger Strategy — HIGHEST PRIORITY.

Trades when price moves a configurable percentage from a reference price.
Supports ping-pong mode (reverse after fill), cooldown, and multiple modes
(long, short, hedge).

Must work with ByBit Testnet.
"""

from __future__ import annotations

import time
from typing import Optional

import pandas as pd

from scalpx.strategies.base import StrategyBase, safe_val
from scalpx.core.types import Direction, SignalResult


class PercentageTriggerStrategy(StrategyBase):
    """Percentage-based trigger strategy with ping-pong mode.

    Configuration:
        reference_price: "last_trade" | "mid_price"
        buy_drop_pct: Percentage drop from reference to trigger buy
        sell_rise_pct: Percentage rise from reference to trigger sell
        reverse_after_fill: If True, switch direction after each fill (ping-pong)
        cooldown_seconds: Minimum seconds between signals
        mode: "long" | "short" | "hedge"
    """

    name = "Percentage Trigger"
    strategy_id = "percentage_trigger"

    def __init__(self, params=None):
        super().__init__(params)
        self._reference_price: float | None = None
        self._last_signal_time: float = 0.0
        self._last_direction: Direction | None = None
        self._initialized: bool = False

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        close = safe_val(df["close"], -1)
        if close is None:
            return SignalResult.hold(self.name, "No close price")

        # Parameters
        ref_type = self.params.get("reference_price", "last_trade")
        buy_drop_pct = self.params.get("buy_drop_pct", 1.0)
        sell_rise_pct = self.params.get("sell_rise_pct", 1.0)
        reverse_after_fill = self.params.get("reverse_after_fill", True)
        cooldown_seconds = self.params.get("cooldown_seconds", 60)
        mode = self.params.get("mode", "long")  # long | short | hedge

        # Initialize reference price
        if not self._initialized:
            self._update_reference(close, ref_type, df)
            self._initialized = True

        if self._reference_price is None or self._reference_price <= 0:
            return SignalResult.hold(self.name, "No valid reference price")

        # Cooldown check
        now = time.time()
        if now - self._last_signal_time < cooldown_seconds:
            remaining = cooldown_seconds - (now - self._last_signal_time)
            return SignalResult.hold(self.name, f"Cooldown: {remaining:.0f}s remaining")

        # Calculate percentage change from reference
        pct_change = (close - self._reference_price) / self._reference_price * 100

        # Ping-pong logic: if reverse_after_fill, alternate direction
        if reverse_after_fill and self._last_direction == Direction.BUY:
            # Last was buy, now looking for sell
            if pct_change >= sell_rise_pct:
                return self._emit_signal(Direction.SELL, close, pct_change,
                    f"Rise {pct_change:.2f}% >= {sell_rise_pct}% from ref {self._reference_price:.4f}",
                    ref_type, df)
        elif reverse_after_fill and self._last_direction == Direction.SELL:
            # Last was sell, now looking for buy
            if pct_change <= -buy_drop_pct:
                return self._emit_signal(Direction.BUY, close, pct_change,
                    f"Drop {abs(pct_change):.2f}% >= {buy_drop_pct}% from ref {self._reference_price:.4f}",
                    ref_type, df)
        else:
            # No previous signal or no ping-pong: check both directions
            if mode in ("long", "hedge") and pct_change <= -buy_drop_pct:
                return self._emit_signal(Direction.BUY, close, pct_change,
                    f"Drop {abs(pct_change):.2f}% >= {buy_drop_pct}% from ref {self._reference_price:.4f}",
                    ref_type, df)

            if mode in ("short", "hedge") and pct_change >= sell_rise_pct:
                return self._emit_signal(Direction.SELL, close, pct_change,
                    f"Rise {pct_change:.2f}% >= {sell_rise_pct}% from ref {self._reference_price:.4f}",
                    ref_type, df)

        return SignalResult.hold(self.name,
            f"No trigger: change={pct_change:.2f}% (buy@-{buy_drop_pct}%/sell@+{sell_rise_pct}%), ref={self._reference_price:.4f}")

    def _emit_signal(
        self, direction: Direction, price: float, pct_change: float,
        reason: str, ref_type: str, df: pd.DataFrame,
    ) -> SignalResult:
        """Emit signal and update state."""
        # Calculate confidence based on how far past threshold
        buy_drop = self.params.get("buy_drop_pct", 1.0)
        sell_rise = self.params.get("sell_rise_pct", 1.0)
        threshold = buy_drop if direction == Direction.BUY else sell_rise
        overshoot = abs(abs(pct_change) - threshold) / threshold
        conf = 60 + min(25, int(overshoot * 30))

        self._last_signal_time = time.time()
        self._last_direction = direction

        # Update reference price for next signal
        ref_type = self.params.get("reference_price", "last_trade")
        self._update_reference(price, ref_type, df)

        return SignalResult(direction, min(90, conf), reason, self.name,
                           metadata={"reference_price": self._reference_price, "pct_change": pct_change})

    def _update_reference(self, price: float, ref_type: str, df: pd.DataFrame) -> None:
        """Update the reference price."""
        if ref_type == "last_trade":
            self._reference_price = price
        elif ref_type == "mid_price":
            if "bb_middle" in df.columns:
                mid = safe_val(df["bb_middle"], -1)
                self._reference_price = mid if mid else price
            else:
                self._reference_price = price
        else:
            self._reference_price = price

    def update_reference_price(self, price: float) -> None:
        """Manually update reference price (e.g., from order fill)."""
        self._reference_price = price

    def get_state(self) -> dict:
        """Get current strategy state for persistence."""
        return {
            "reference_price": self._reference_price,
            "last_signal_time": self._last_signal_time,
            "last_direction": self._last_direction.value if self._last_direction else None,
        }

    def restore_state(self, state: dict) -> None:
        """Restore strategy state from persistence."""
        self._reference_price = state.get("reference_price")
        self._last_signal_time = state.get("last_signal_time", 0.0)
        dir_str = state.get("last_direction")
        self._last_direction = Direction(dir_str) if dir_str else None
        self._initialized = self._reference_price is not None
