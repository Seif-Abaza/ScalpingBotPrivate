"""Risk management module."""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Optional, Tuple

from scalpx.core.events import EventBus, Event, EventType, RiskEvent
from scalpx.core.types import OrderRequest, Position

logger = logging.getLogger("scalpx.risk")


class RiskManager:
    """Centralized risk management with multiple safety mechanisms."""

    def __init__(self, config: dict[str, Any], event_bus: EventBus) -> None:
        self.config = config
        self.event_bus = event_bus
        self._kill_switch_active = False

        # Config values
        self.max_daily_loss_pct = config.get("max_daily_loss_percent", 5.0)
        self.max_position_size = config.get("max_position_size_usdt", 1000.0)
        self.max_leverage = config.get("max_leverage", 10)
        self.max_open_positions = config.get("max_open_positions", 5)
        self.daily_profit_target = config.get("daily_profit_target_percent", 10.0)
        self.position_timeout = config.get("position_timeout_minutes", 120)
        self.cooldown_seconds = config.get("cooldown_seconds", 30)
        self.slippage_tolerance = config.get("slippage_tolerance_percent", 0.5)
        self.max_spread = config.get("max_spread_percent", 0.3)
        self.volatility_filter = config.get("volatility_filter_enabled", True)
        self.max_atr_pct = config.get("volatility_max_atr_percent", 5.0)

        # Circuit breaker config
        cb_config = config.get("circuit_breaker", {})
        self.cb_enabled = cb_config.get("enabled", True)
        self.cb_max_consecutive_losses = cb_config.get("max_consecutive_losses", 5)
        self.cb_cooldown_minutes = cb_config.get("cooldown_minutes", 60)
        self.cb_max_loss_per_hour = cb_config.get("max_loss_per_hour_percent", 3.0)

        # Tracking
        self._daily_pnl: float = 0.0
        self._consecutive_losses: int = 0
        self._last_loss_time: Optional[datetime] = None
        self._hourly_losses: list[Tuple[datetime, float]] = []
        self._last_order_time: dict[str, datetime] = {}
        self._daily_reset_date: Optional[datetime] = None

    async def can_trade(self, symbol: str) -> Tuple[bool, str]:
        """Check if trading is allowed for the given symbol."""
        if self._kill_switch_active:
            return False, "Kill switch is active"

        self._reset_daily_if_needed()

        # Daily loss limit
        if abs(self._daily_pnl) > 0 and self._daily_pnl < 0:
            daily_loss_pct = abs(self._daily_pnl) / 10000 * 100  # TODO: use actual capital
            if daily_loss_pct >= self.max_daily_loss_pct:
                return False, f"Daily loss limit reached ({daily_loss_pct:.2f}%)"

        # Circuit breaker
        if self.cb_enabled and self._consecutive_losses >= self.cb_max_consecutive_losses:
            if self._last_loss_time:
                cooldown_until = self._last_loss_time + timedelta(minutes=self.cb_cooldown_minutes)
                if datetime.now(timezone.utc) < cooldown_until:
                    return False, f"Circuit breaker active ({self._consecutive_losses} consecutive losses)"

        # Cooldown
        if symbol in self._last_order_time:
            elapsed = (datetime.now(timezone.utc) - self._last_order_time[symbol]).total_seconds()
            if elapsed < self.cooldown_seconds:
                return False, f"Cooldown active ({self.cooldown_seconds - elapsed:.0f}s remaining)"

        return True, "OK"

    async def check_order(self, request: OrderRequest) -> Tuple[bool, str]:
        """Validate an order against risk parameters."""
        can, reason = await self.can_trade(request.symbol)
        if not can:
            return False, reason

        # Leverage check
        if request.leverage and request.leverage > self.max_leverage:
            return False, f"Leverage {request.leverage}x exceeds max {self.max_leverage}x"

        # Position size check
        if request.amount and request.price:
            notional = request.amount * request.price
            if notional > self.max_position_size:
                return False, f"Position size {notional:.2f} exceeds max {self.max_position_size}"

        self._last_order_time[request.symbol] = datetime.now(timezone.utc)
        return True, "OK"

    async def check_position_timeout(self, position: Position, timeout_minutes: int) -> None:
        """Check if a position has exceeded its timeout."""
        age = (datetime.now(timezone.utc) - position.created_at).total_seconds() / 60
        if age > timeout_minutes:
            logger.warning(
                "Position %s exceeded timeout (%.0f min > %d min)",
                position.symbol, age, timeout_minutes,
            )
            await self.event_bus.publish(RiskEvent(
                message=f"Position timeout: {position.symbol} ({age:.0f}min)",
                level="warning",
                reason_code="POSITION_TIMEOUT",
                source="risk",
            ))

    def record_trade_result(self, pnl: float) -> None:
        """Record the result of a closed trade."""
        self._daily_pnl += pnl
        now = datetime.now(timezone.utc)

        if pnl < 0:
            self._consecutive_losses += 1
            self._last_loss_time = now
            self._hourly_losses.append((now, pnl))

            # Clean old hourly losses
            cutoff = now - timedelta(hours=1)
            self._hourly_losses = [(t, p) for t, p in self._hourly_losses if t > cutoff]

            # Check hourly loss limit
            total_hourly_loss = sum(abs(p) for _, p in self._hourly_losses)
            if total_hourly_loss > self.cb_max_loss_per_hour * 100:  # TODO: use actual capital
                logger.critical("Hourly loss limit exceeded: %.2f", total_hourly_loss)
        else:
            self._consecutive_losses = 0

    async def activate_kill_switch(self) -> None:
        """Activate the kill switch — stops all trading."""
        self._kill_switch_active = True
        logger.critical("KILL SWITCH ACTIVATED")
        await self.event_bus.publish(RiskEvent(
            message="Kill switch activated — all trading halted",
            level="critical",
            reason_code="KILL_SWITCH",
            source="risk",
        ))

    def deactivate_kill_switch(self) -> None:
        """Deactivate the kill switch."""
        self._kill_switch_active = False
        logger.info("Kill switch deactivated")

    def _reset_daily_if_needed(self) -> None:
        """Reset daily counters at midnight UTC."""
        now = datetime.now(timezone.utc)
        if self._daily_reset_date is None or now.date() > self._daily_reset_date.date():
            self._daily_pnl = 0.0
            self._consecutive_losses = 0
            self._hourly_losses.clear()
            self._daily_reset_date = now
            logger.info("Daily risk counters reset")

    def get_status(self) -> dict[str, Any]:
        return {
            "kill_switch": self._kill_switch_active,
            "daily_pnl": self._daily_pnl,
            "consecutive_losses": self._consecutive_losses,
            "hourly_loss_total": sum(abs(p) for _, p in self._hourly_losses),
        }