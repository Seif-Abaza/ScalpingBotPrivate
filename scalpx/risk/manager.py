"""Risk Manager — position sizing, SL/TP, drawdown limits, circuit breaker, kill switch."""

from __future__ import annotations

import logging
import time
from typing import Any

from scalpx.core.types import Direction, OrderSide, SignalResult

log = logging.getLogger("scalpx.risk")


class RiskManager:
    """Comprehensive risk management with all controls.

    Features:
    - Max daily loss / drawdown
    - Max position size / leverage
    - Max open positions
    - Daily profit target
    - Kill switch (emergency stop)
    - Circuit breaker (pause after consecutive losses)
    - Position timeout
    - Cooldown after loss
    - Slippage protection
    - Spread filter
    - Volatility filter
    - ATR-based risk sizing
    """

    def __init__(self, cfg: dict):
        self.investment_amount = cfg.get("investment_amount", 100.0)
        self.risk_per_trade_pct = cfg.get("max_risk_per_trade_pct", 1.0) / 100
        self.daily_loss_limit_pct = cfg.get("daily_loss_limit_pct", 3.0) / 100
        self.max_drawdown_pct = cfg.get("max_drawdown_pct", 10.0) / 100
        self.max_open = cfg.get("max_open_positions", 5)
        self.max_leverage = cfg.get("max_leverage", 10)
        self.daily_profit_target_pct = cfg.get("daily_profit_target_pct", 2.0) / 100
        self.rr_ratio = cfg.get("risk_reward_ratio", 2.0)
        self.sl_atr_mult = cfg.get("sl_atr_multiplier", 1.5)
        self.trailing = cfg.get("use_trailing_stop", True)
        self.trailing_pct = cfg.get("trailing_stop_pct", 0.3) / 100
        self.trailing_activation_pct = cfg.get("trailing_stop_activation_pct", 0.5) / 100
        self.breakeven_activation_pct = cfg.get("breakeven_activation_pct", 0.3) / 100
        self.max_position_timeout_hours = cfg.get("max_position_timeout_hours", 24)
        self.cooldown_after_loss_seconds = cfg.get("cooldown_after_loss_seconds", 300)
        self.max_slippage_pct = cfg.get("max_slippage_pct", 0.5) / 100
        self.max_spread_pct = cfg.get("max_spread_pct", 0.3) / 100

        # Circuit breaker
        cb_cfg = cfg.get("circuit_breaker", {})
        self.cb_enabled = cb_cfg.get("enabled", True)
        self.cb_consecutive_losses = cb_cfg.get("consecutive_losses", 5)
        self.cb_pause_minutes = cb_cfg.get("pause_minutes", 30)

        # Kill switch
        ks_cfg = cfg.get("kill_switch", {})
        self.kill_switch_enabled = ks_cfg.get("enabled", False)
        self.kill_switch_loss_pct = ks_cfg.get("daily_loss_pct", 5.0) / 100

        # Volatility filter
        vf_cfg = cfg.get("volatility_filter", {})
        self.vol_filter_enabled = vf_cfg.get("enabled", False)
        self.vol_min_atr_pct = vf_cfg.get("min_atr_pct", 0.1) / 100
        self.vol_max_atr_pct = vf_cfg.get("max_atr_pct", 5.0) / 100

        # State
        self._consecutive_losses = 0
        self._last_loss_time = 0.0
        self._circuit_breaker_until = 0.0
        self._daily_pnl = 0.0
        self._peak_balance = 0.0
        self._kill_switch_triggered = False

    def check_signal(
        self, symbol: str, signal: SignalResult, balance: Any, df: Any
    ) -> tuple[bool, str]:
        """Full risk check before opening a position.

        Returns (allowed, reason).
        """
        free_balance = balance.free if hasattr(balance, "free") else float(balance)

        log.debug("Risk check for %s: balance=%.2f, signal=%s, daily_pnl=%.2f", symbol, free_balance, signal.direction.value, self._daily_pnl)

        # Kill switch
        if self._kill_switch_triggered:
            log.warning("STATE: Kill switch ACTIVE for %s", symbol)
            return False, "Kill switch activated"

        # Circuit breaker
        if self._circuit_breaker_until > 0 and time.time() < self._circuit_breaker_until:
            remaining = self._circuit_breaker_until - time.time()
            log.warning("STATE: Circuit breaker active for %s (%ds remaining)", symbol, int(remaining))
            return False, f"Circuit breaker active ({remaining:.0f}s remaining)"

        # Balance check
        if free_balance <= 0:
            log.warning("STATE: No free balance for %s", symbol)
            return False, "No free balance"

        # Daily loss limit
        if self._daily_pnl < -(free_balance * self.daily_loss_limit_pct):
            log.warning("STATE: Daily loss limit reached for %s (pnl=%.2f)", symbol, self._daily_pnl)
            return False, f"Daily loss limit reached (pnl={self._daily_pnl:.2f})"

        # Kill switch daily loss
        if self.kill_switch_enabled and self._daily_pnl < -(free_balance * self.kill_switch_loss_pct):
            self._kill_switch_triggered = True
            log.error("STATE: Kill switch TRIGGERED for %s — daily loss exceeded", symbol)
            return False, "Kill switch triggered — daily loss exceeded"

        # Daily profit target
        if self._daily_pnl >= free_balance * self.daily_profit_target_pct:
            log.info("STATE: Daily profit target reached for %s", symbol)
            return False, "Daily profit target reached"

        # Drawdown
        if self._peak_balance > 0:
            dd = (self._peak_balance - free_balance) / self._peak_balance
            if dd >= self.max_drawdown_pct:
                log.warning("STATE: Max drawdown reached for %s (%.2f%%)", symbol, dd * 100)
                return False, f"Max drawdown reached ({dd:.2%})"

        # Cooldown after loss
        if self._last_loss_time > 0:
            elapsed = time.time() - self._last_loss_time
            if elapsed < self.cooldown_after_loss_seconds:
                log.debug("STATE: Cooldown active for %s (%.0fs remaining)", symbol, self.cooldown_after_loss_seconds - elapsed)
                return False, f"Cooldown active ({self.cooldown_after_loss_seconds - elapsed:.0f}s)"

        # Spread filter
        if hasattr(df, "columns") and "close" in df.columns:
            close = float(df["close"].iloc[-1])
            # Simple spread approximation from high-low
            if "high" in df.columns and "low" in df.columns:
                high = float(df["high"].iloc[-1])
                low = float(df["low"].iloc[-1])
                spread_pct = (high - low) / close if close > 0 else 0
                if spread_pct > self.max_spread_pct:
                    log.debug("STATE: Spread too wide for %s (%.2f%%)", symbol, spread_pct * 100)
                    return False, f"Spread too wide ({spread_pct:.4%})"

        # Volatility filter
        if self.vol_filter_enabled and hasattr(df, "columns") and "atr" in df.columns:
            import pandas as pd
            atr = float(df["atr"].iloc[-1]) if not pd.isna(df["atr"].iloc[-1]) else 0
            close = float(df["close"].iloc[-1]) if "close" in df.columns else 0
            if close > 0:
                atr_pct = atr / close
                if atr_pct < self.vol_min_atr_pct:
                    log.debug("STATE: ATR too low for %s (%.2f%%)", symbol, atr_pct * 100)
                    return False, f"ATR too low ({atr_pct:.4%} < {self.vol_min_atr_pct:.4%})"
                if atr_pct > self.vol_max_atr_pct:
                    log.debug("STATE: ATR too high for %s (%.2f%%)", symbol, atr_pct * 100)
                    return False, f"ATR too high ({atr_pct:.4%} > {self.vol_max_atr_pct:.4%})"

        log.info("STATE: Risk check PASSED for %s", symbol)
        return True, "OK"

    def can_open(self, state: dict) -> bool:
        """Legacy compatibility — check if a new position can be opened."""
        bal = state.get("balance", 0)
        if bal <= 0 or self.investment_amount <= 0:
            return False
        if state.get("daily_pnl", 0) < -(bal * self.daily_loss_limit_pct):
            return False
        peak = state.get("peak_balance", bal)
        if peak > 0 and (peak - bal) / peak >= self.max_drawdown_pct:
            return False
        if len(state.get("open_positions", [])) >= self.max_open:
            return False
        return True

    def position_size(self, balance: float, entry: float, stop_loss: float) -> float:
        """Calculate position size based on risk per trade."""
        if entry <= 0 or stop_loss <= 0:
            log.warning("Invalid entry/SL for position sizing: entry=%.4f SL=%.4f", entry, stop_loss)
            return 0
        dist = abs(entry - stop_loss)
        if dist <= 0:
            log.warning("Zero distance for position sizing: entry=%.4f SL=%.4f", entry, stop_loss)
            return 0
        size = (self.investment_amount * self.risk_per_trade_pct) / dist
        log.debug("Position size: balance=%.2f risk_pct=%.2f dist=%.4f → size=%.6f", balance, self.risk_per_trade_pct * 100, dist, size)
        return size

    def calc_stop_loss(self, price: float, atr: float, side: str) -> float:
        """Calculate stop loss price using ATR."""
        d = atr * self.sl_atr_mult
        sl = price - d if side == "buy" else price + d
        log.debug("Calculated SL: price=%.4f atr=%.4f mult=%.2f side=%s → SL=%.4f", price, atr, self.sl_atr_mult, side, sl)
        return sl

    def calc_take_profit(self, entry: float, stop_loss: float, side: str) -> float:
        """Calculate take profit price using risk/reward ratio."""
        d = abs(entry - stop_loss) * self.rr_ratio
        tp = entry + d if side == "buy" else entry - d
        log.debug("Calculated TP: entry=%.4f SL=%.4f RR=%.2f → TP=%.4f", entry, stop_loss, self.rr_ratio, tp)
        return tp

    def update_trailing_stop(self, position: dict, current_price: float) -> float:
        """Update trailing stop for a position."""
        if not self.trailing:
            return position["stop_loss"]
        old = position["stop_loss"]
        entry = position["entry_price"]

        # Check if trailing should activate
        if position["side"] == "buy":
            profit_pct = (current_price - entry) / entry if entry > 0 else 0
            if profit_pct < self.trailing_activation_pct:
                # Check breakeven
                if profit_pct >= self.breakeven_activation_pct:
                    return max(entry, old)
                return old
            return max(current_price * (1 - self.trailing_pct), old)
        else:
            profit_pct = (entry - current_price) / entry if entry > 0 else 0
            if profit_pct < self.trailing_activation_pct:
                if profit_pct >= self.breakeven_activation_pct:
                    return min(entry, old)
                return old
            return min(current_price * (1 + self.trailing_pct), old)

    def on_trade_closed(self, pnl: float) -> None:
        """Update risk state after a trade closes."""
        self._daily_pnl += pnl
        if pnl < 0:
            self._consecutive_losses += 1
            self._last_loss_time = time.time()
            # Circuit breaker
            if self.cb_enabled and self._consecutive_losses >= self.cb_consecutive_losses:
                self._circuit_breaker_until = time.time() + self.cb_pause_minutes * 60
                log.warning(
                    "Circuit breaker triggered: %d consecutive losses, pausing %d minutes",
                    self._consecutive_losses, self.cb_pause_minutes,
                )
        else:
            self._consecutive_losses = 0

    def update_balance(self, balance: float) -> None:
        """Update peak balance tracking."""
        self._peak_balance = max(self._peak_balance, balance)

    def reset_daily(self) -> None:
        """Reset daily counters (call at start of each day)."""
        self._daily_pnl = 0.0
        self._consecutive_losses = 0
        self._kill_switch_triggered = False
        self._circuit_breaker_until = 0.0

    def check_position_timeout(self, opened_at: float) -> bool:
        """Check if position has exceeded timeout."""
        if self.max_position_timeout_hours <= 0:
            return False
        return (time.time() - opened_at) > self.max_position_timeout_hours * 3600

    def check_slippage(self, expected_price: float, actual_price: float) -> bool:
        """Check if slippage is within acceptable limits."""
        if expected_price <= 0:
            return True
        slippage = abs(actual_price - expected_price) / expected_price
        return slippage <= self.max_slippage_pct
