"""Position Manager — full lifecycle management with partial TP, trailing stops, scaling, breakeven, and timeouts."""

from __future__ import annotations

import logging
import time
from typing import Any

from scalpx.core.events import Event, EventBus, EventType
from scalpx.position.models import Position, PositionStatus, TakeProfitLevel

log = logging.getLogger("scalpx.position")


class PositionManager:
    """Manages all open positions with advanced features.

    Features:
    - Partial take-profit (multiple TP levels)
    - Dynamic stop-loss (ATR-based)
    - Trailing stop-loss (with activation threshold)
    - Breakeven stop (move SL to entry after X% profit)
    - Scaling in/out
    - Pyramiding (adding to winning positions)
    - Position timeout
    """

    def __init__(self, event_bus: EventBus, cfg: dict | None = None):
        self._event_bus = event_bus
        self._positions: dict[str, Position] = {}  # id -> Position
        self._cfg = cfg or {}

        # Partial TP config
        tp_cfg = self._cfg.get("partial_tp", {})
        self._partial_tp_enabled = tp_cfg.get("enabled", True)
        self._tp_levels_config: list[dict] = tp_cfg.get("levels", [
            {"pct": 25, "target_atr": 1.0},
            {"pct": 25, "target_atr": 2.0},
            {"pct": 50, "target_atr": 3.0},
        ])

        # Dynamic SL config
        dsl_cfg = self._cfg.get("dynamic_sl", {})
        self._dynamic_sl_enabled = dsl_cfg.get("enabled", True)

        # Breakeven config
        be_cfg = self._cfg.get("breakeven", {})
        self._breakeven_enabled = be_cfg.get("enabled", True)
        self._breakeven_activation_pct = be_cfg.get("activation_pct", 0.3)

        # Trailing stop config
        ts_cfg = self._cfg.get("trailing_stop", {})
        self._trailing_enabled = ts_cfg.get("enabled", True)
        self._trailing_pct = ts_cfg.get("pct", 0.3)
        self._trailing_activation_pct = ts_cfg.get("activation_pct", 0.5)

        # Scaling config
        sc_cfg = self._cfg.get("scaling", {})
        self._scaling_enabled = sc_cfg.get("enabled", False)
        self._max_scale_ins = sc_cfg.get("max_scale_ins", 2)
        self._scale_in_pct = sc_cfg.get("scale_in_pct", 50)

        # Timeout config
        self._timeout_hours = self._cfg.get("max_position_timeout_hours", 24)

    @property
    def positions(self) -> dict[str, Position]:
        return dict(self._positions)

    @property
    def open_positions(self) -> list[Position]:
        return [p for p in self._positions.values() if p.is_open]

    @property
    def count(self) -> int:
        return len(self.open_positions)

    # ─── Position Lifecycle ───────────────────────────────────────────────

    async def open(
        self,
        symbol: str,
        side: str,
        entry_price: float,
        size: float,
        stop_loss: float,
        take_profit: float,
        strategy: str = "",
        leverage: int = 1,
        atr: float = 0.0,
        trailing_stop: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Position:
        """Open a new position and set up TP levels."""
        pos = Position(
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            current_price=entry_price,
            size=size,
            remaining_size=size,
            stop_loss=stop_loss,
            take_profit=take_profit,
            trailing_stop=trailing_stop,
            strategy=strategy,
            leverage=leverage,
            highest_price=entry_price,
            lowest_price=entry_price,
            max_scale_ins=self._max_scale_ins if self._scaling_enabled else 0,
            metadata=metadata or {},
        )

        # Set up partial TP levels
        if self._partial_tp_enabled and atr > 0:
            self._setup_tp_levels(pos, atr)

        self._positions[pos.id] = pos

        await self._event_bus.publish(Event(
            type=EventType.POSITION_OPENED,
            data=pos.to_dict(),
            source="position_manager",
        ))

        log.info(
            "Opened %s %s @ %.4f size=%.6f SL=%.4f TP=%.4f",
            side, symbol, entry_price, size, stop_loss, take_profit,
        )

        return pos

    async def close(self, position_id: str, reason: str = "manual") -> Position | None:
        """Close a position fully."""
        pos = self._positions.get(position_id)
        if not pos:
            return None

        pos.status = PositionStatus.CLOSED
        pos.closed_at = time.time()

        event_type = EventType.POSITION_CLOSED
        if reason == "stop_loss":
            event_type = EventType.POSITION_SL_HIT
        elif reason == "take_profit":
            event_type = EventType.POSITION_TP_HIT

        await self._event_bus.publish(Event(
            type=event_type,
            data={**pos.to_dict(), "close_reason": reason},
            source="position_manager",
        ))

        log.info(
            "Closed %s %s @ %.4f PnL=%.2f reason=%s",
            pos.side, pos.symbol, pos.current_price, pos.unrealized_pnl, reason,
        )

        return pos

    async def close_partial(self, position_id: str, size: float, reason: str = "") -> float:
        """Partially close a position. Returns actual closed size."""
        pos = self._positions.get(position_id)
        if not pos or not pos.is_open:
            return 0.0

        actual_size = min(size, pos.remaining_size)
        if actual_size <= 0:
            return 0.0

        # Calculate realized PnL for this portion
        if pos.is_long:
            pnl = (pos.current_price - pos.entry_price) * actual_size
        else:
            pnl = (pos.entry_price - pos.current_price) * actual_size

        pos.realized_pnl += pnl
        pos.remaining_size -= actual_size

        if pos.remaining_size <= 1e-10:
            pos.status = PositionStatus.CLOSED
            pos.closed_at = time.time()
        else:
            pos.status = PositionStatus.PARTIALLY_CLOSED

        await self._event_bus.publish(Event(
            type=EventType.POSITION_UPDATED,
            data={**pos.to_dict(), "closed_size": actual_size, "reason": reason},
            source="position_manager",
        ))

        log.info(
            "Partial close %s %s: %.6f @ %.4f PnL=%.2f remaining=%.6f",
            pos.side, pos.symbol, actual_size, pos.current_price, pnl, pos.remaining_size,
        )

        return actual_size

    # ─── Position Updates (called on each tick) ───────────────────────────

    async def update(self, position_id: str, current_price: float) -> list[str]:
        """Update position with new price and check all conditions.

        Returns list of actions taken: ["tp_hit", "sl_hit", "trailing_updated", "breakeven", "timeout"]
        """
        pos = self._positions.get(position_id)
        if not pos or not pos.is_open:
            return []

        pos.update_price(current_price)
        log.debug("STATE: Position update - %s %s price=%.4f sl=%.4f tp=%.4f pnl=%.2f", pos.symbol, pos.side, current_price, pos.stop_loss, pos.take_profit, pos.unrealized_pnl)
        actions: list[str] = []

        # 1. Check stop loss
        if self._check_stop_loss(pos):
            log.info("ACTION: Stop loss HIT for %s %s", pos.symbol, pos.side)
            await self.close(pos.id, reason="stop_loss")
            actions.append("sl_hit")
            return actions

        # 2. Check partial take-profit levels
        if self._partial_tp_enabled:
            tp_action = await self._check_partial_tp(pos)
            if tp_action:
                actions.append(tp_action)

        # 3. Check full TP
        if self._check_full_tp(pos):
            log.info("ACTION: Take profit HIT for %s %s", pos.symbol, pos.side)
            await self.close(pos.id, reason="take_profit")
            actions.append("tp_hit")
            return actions

        # 4. Check breakeven
        if self._breakeven_enabled and not pos.breakeven_activated:
            if self._check_breakeven(pos):
                pos.breakeven_activated = True
                pos.stop_loss = pos.entry_price
                actions.append("breakeven")
                log.info("STATE: Breakeven activated for %s %s", pos.side, pos.symbol)

        # 5. Update trailing stop
        if self._trailing_enabled:
            old_trailing = pos.trailing_stop
            self._update_trailing_stop(pos)
            if pos.trailing_stop != old_trailing:
                actions.append("trailing_updated")
                log.debug("STATE: Trailing stop updated for %s %s to %.4f", pos.symbol, pos.side, pos.trailing_stop)

        # 6. Check timeout
        if self._timeout_hours > 0 and self._check_timeout(pos):
            log.info("ACTION: Position timeout for %s %s", pos.symbol, pos.side)
            await self.close(pos.id, reason="timeout")
            actions.append("timeout")
            return actions

        # Publish update event
        await self._event_bus.publish(Event(
            type=EventType.POSITION_UPDATED,
            data=pos.to_dict(),
            source="position_manager",
        ))

        return actions

    async def update_all(self, prices: dict[str, float]) -> dict[str, list[str]]:
        """Update all open positions with current prices."""
        results: dict[str, list[str]] = {}
        for pos in self.open_positions:
            price = prices.get(pos.symbol)
            if price is not None:
                actions = await self.update(pos.id, price)
                if actions:
                    results[pos.id] = actions
        return results

    # ─── Scaling ──────────────────────────────────────────────────────────

    async def scale_in(
        self,
        position_id: str,
        size: float,
        price: float,
        new_stop_loss: float | None = None,
    ) -> bool:
        """Scale into an existing position (pyramiding)."""
        pos = self._positions.get(position_id)
        if not pos or not pos.is_open:
            return False

        if len(pos.scale_entries) >= pos.max_scale_ins:
            log.warning("Max scale-ins reached for position %s", position_id)
            return False

        # Update average entry price
        total_cost = pos.entry_price * pos.remaining_size + price * size
        pos.remaining_size += size
        pos.entry_price = total_cost / pos.remaining_size

        pos.scale_entries.append({
            "price": price,
            "size": size,
            "timestamp": time.time(),
        })

        if new_stop_loss:
            pos.stop_loss = new_stop_loss

        await self._event_bus.publish(Event(
            type=EventType.POSITION_UPDATED,
            data={**pos.to_dict(), "action": "scale_in", "scale_price": price, "scale_size": size},
            source="position_manager",
        ))

        log.info(
            "Scaled into %s %s: +%.6f @ %.4f, new avg=%.4f",
            pos.side, pos.symbol, size, price, pos.entry_price,
        )

        return True

    async def scale_out(
        self,
        position_id: str,
        size: float,
        reason: str = "scale_out",
    ) -> float:
        """Scale out of an existing position."""
        return await self.close_partial(position_id, size, reason=reason)

    # ─── Stop Loss Checks ────────────────────────────────────────────────

    def _check_stop_loss(self, pos: Position) -> bool:
        """Check if stop loss is hit."""
        if pos.stop_loss <= 0:
            return False

        # Use trailing stop if activated and tighter
        effective_sl = pos.stop_loss
        if pos.trailing_stop is not None and pos.trailing_stop_activated:
            if pos.is_long:
                effective_sl = max(pos.stop_loss, pos.trailing_stop)
            else:
                effective_sl = min(pos.stop_loss, pos.trailing_stop)

        if pos.is_long:
            return pos.current_price <= effective_sl
        return pos.current_price >= effective_sl

    def _check_full_tp(self, pos: Position) -> bool:
        """Check if full take-profit is hit (for remaining position after partial TPs)."""
        if pos.take_profit <= 0:
            return False
        # Only check if no partial TP levels remain
        remaining_levels = [l for l in pos.tp_levels if not l.filled]
        if remaining_levels:
            return False
        if pos.is_long:
            return pos.current_price >= pos.take_profit
        return pos.current_price <= pos.take_profit

    # ─── Partial Take-Profit ──────────────────────────────────────────────

    def _setup_tp_levels(self, pos: Position, atr: float) -> None:
        """Set up partial TP levels based on ATR."""
        pos.tp_levels = []
        for level_cfg in self._tp_levels_config:
            target_atr = level_cfg.get("target_atr", 1.0)
            pct = level_cfg.get("pct", 33)

            if pos.is_long:
                price = pos.entry_price + atr * target_atr
            else:
                price = pos.entry_price - atr * target_atr

            pos.tp_levels.append(TakeProfitLevel(
                pct=pct,
                target_atr=target_atr,
                price=price,
            ))

    async def _check_partial_tp(self, pos: Position) -> str | None:
        """Check and execute partial take-profit levels."""
        for level in pos.tp_levels:
            if level.filled:
                continue

            hit = False
            if pos.is_long:
                hit = pos.current_price >= level.price
            else:
                hit = pos.current_price <= level.price

            if hit:
                close_size = pos.size * (level.pct / 100)
                actual = await self.close_partial(pos.id, close_size, reason=f"tp_level_{level.target_atr}x_atr")
                if actual > 0:
                    level.filled = True
                    level.filled_at = time.time()
                    level.filled_price = pos.current_price
                    level.filled_size = actual
                    return f"partial_tp_{level.target_atr}x"

        return None

    # ─── Breakeven ────────────────────────────────────────────────────────

    def _check_breakeven(self, pos: Position) -> bool:
        """Check if breakeven should be activated."""
        if pos.entry_price <= 0:
            return False
        profit_pct = pos.pnl_pct / 100
        return profit_pct >= self._breakeven_activation_pct

    # ─── Trailing Stop ────────────────────────────────────────────────────

    def _update_trailing_stop(self, pos: Position) -> None:
        """Update trailing stop price."""
        if pos.entry_price <= 0:
            return

        profit_pct = pos.pnl_pct / 100

        # Check activation threshold
        if not pos.trailing_stop_activated:
            if profit_pct >= self._trailing_activation_pct:
                pos.trailing_stop_activated = True
            else:
                return

        if pos.is_long:
            new_trailing = pos.current_price * (1 - self._trailing_pct / 100)
            if pos.trailing_stop is None or new_trailing > pos.trailing_stop:
                pos.trailing_stop = new_trailing
        else:
            new_trailing = pos.current_price * (1 + self._trailing_pct / 100)
            if pos.trailing_stop is None or new_trailing < pos.trailing_stop:
                pos.trailing_stop = new_trailing

    # ─── Timeout ──────────────────────────────────────────────────────────

    def _check_timeout(self, pos: Position) -> bool:
        """Check if position has exceeded timeout."""
        if self._timeout_hours <= 0:
            return False
        return (time.time() - pos.opened_at) > self._timeout_hours * 3600

    # ─── Queries ──────────────────────────────────────────────────────────

    def get(self, position_id: str) -> Position | None:
        return self._positions.get(position_id)

    def get_by_symbol(self, symbol: str) -> list[Position]:
        return [p for p in self._positions.values() if p.symbol == symbol and p.is_open]

    def get_total_exposure(self) -> float:
        """Total notional exposure across all open positions."""
        return sum(p.notional_value for p in self.open_positions)

    def get_total_pnl(self) -> float:
        """Total unrealized PnL across all open positions."""
        return sum(p.unrealized_pnl for p in self.open_positions)

    def get_stats(self) -> dict[str, Any]:
        """Get position manager statistics."""
        open_pos = self.open_positions
        closed_pos = [p for p in self._positions.values() if not p.is_open]

        wins = [p for p in closed_pos if p.realized_pnl > 0]
        losses = [p for p in closed_pos if p.realized_pnl <= 0]

        return {
            "open_count": len(open_pos),
            "closed_count": len(closed_pos),
            "total_exposure": self.get_total_exposure(),
            "unrealized_pnl": self.get_total_pnl(),
            "realized_pnl": sum(p.realized_pnl for p in closed_pos),
            "win_count": len(wins),
            "loss_count": len(losses),
            "win_rate": len(wins) / len(closed_pos) if closed_pos else 0.0,
            "avg_win": sum(p.realized_pnl for p in wins) / len(wins) if wins else 0.0,
            "avg_loss": sum(p.realized_pnl for p in losses) / len(losses) if losses else 0.0,
        }

    def cleanup_closed(self, max_age_hours: float = 48.0) -> int:
        """Remove old closed positions from memory."""
        cutoff = time.time() - max_age_hours * 3600
        to_remove = [
            pid for pid, pos in self._positions.items()
            if not pos.is_open and pos.closed_at < cutoff
        ]
        for pid in to_remove:
            del self._positions[pid]
        return len(to_remove)
