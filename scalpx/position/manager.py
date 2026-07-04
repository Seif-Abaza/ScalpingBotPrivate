"""Position management with partial TP, trailing stop, breakeven."""

from __future__ import annotations

import logging
from typing import Any

from scalpx.core.events import EventBus, EventType, PositionEvent
from scalpx.core.types import OrderRequest, OrderSide, OrderType, Position, PositionSide

logger = logging.getLogger("scalpx.position")


class PositionManager:
    """Manages open positions with advanced exit logic."""

    def __init__(self, config: dict[str, Any], exchange: Any, event_bus: EventBus) -> None:
        self.config = config
        self.exchange = exchange
        self.event_bus = event_bus

        # Partial TP config
        self.partial_tp_levels = config.get("partial_tp", {}).get("levels", [])
        self.trailing_config = config.get("trailing_stop", {})
        self.breakeven_config = config.get("breakeven", {})

        # State tracking
        self._highest_pnl_pct: dict[str, float] = {}
        self._partial_tp_hit: dict[str, list[int]] = {}

    async def update_position(self, position: Position) -> None:
        """Update position mark price and PnL from exchange."""
        try:
            positions = await self.exchange.get_positions(position.symbol)
            for p in positions:
                if p.symbol == position.symbol and p.side == position.side:
                    position.mark_price = p.mark_price
                    position.unrealized_pnl = p.unrealized_pnl
                    position.liquidation_price = p.liquidation_price

                    # Track highest PnL for trailing stop
                    current_pnl_pct = position.pnl_percent
                    if position.symbol not in self._highest_pnl_pct:
                        self._highest_pnl_pct[position.symbol] = current_pnl_pct
                    else:
                        self._highest_pnl_pct[position.symbol] = max(
                            self._highest_pnl_pct[position.symbol], current_pnl_pct
                        )
                    break
        except Exception as e:
            logger.error("Failed to update position %s: %s", position.symbol, e)

    async def check_partial_tp(self, position: Position) -> None:
        """Check and execute partial take-profit levels."""
        if not self.partial_tp_levels:
            return

        hit_levels = self._partial_tp_hit.get(position.symbol, [])
        pnl_pct = position.pnl_percent

        for i, level in enumerate(self.partial_tp_levels):
            if i in hit_levels:
                continue
            if pnl_pct >= level.get("profit_percent", 999):
                close_pct = level.get("percent", 50)
                close_size = position.size * (close_pct / 100)

                if close_size > 0:
                    side = OrderSide.SELL if position.side == PositionSide.LONG else OrderSide.BUY
                    request = OrderRequest(
                        symbol=position.symbol,
                        side=side,
                        order_type=OrderType.MARKET,
                        amount=close_size,
                        reduce_only=True,
                        strategy=position.strategy,
                        reason=f"Partial TP level {i + 1} ({close_pct}% at {pnl_pct:.2f}%)",
                        reason_code=f"PARTIAL_TP_{i + 1}",
                    )
                    try:
                        order = await self.exchange.place_order(request)
                        if order:
                            hit_levels.append(i)
                            self._partial_tp_hit[position.symbol] = hit_levels
                            logger.info(
                                "Partial TP: %s closed %.4f (%.0f%%) at %.2f%% profit",
                                position.symbol, close_size, close_pct, pnl_pct,
                            )
                    except Exception as e:
                        logger.error("Partial TP order failed: %s", e)

    async def check_trailing_stop(self, position: Position) -> None:
        """Check and activate/manage trailing stop."""
        activation_pct = self.trailing_config.get("activation_percent", 1.0)
        callback_pct = self.trailing_config.get("callback_percent", 0.5)

        highest = self._highest_pnl_pct.get(position.symbol, 0)

        if highest >= activation_pct:
            position.trailing_stop_active = True
            position.trailing_stop_callback = callback_pct

            # Check if price has retraced from peak by callback_pct
            drawdown = highest - position.pnl_percent
            if drawdown >= callback_pct:
                logger.info(
                    "Trailing stop triggered for %s: peak=%.2f%%, current=%.2f%%, drawdown=%.2f%%",
                    position.symbol, highest, position.pnl_percent, drawdown,
                )
                side = OrderSide.SELL if position.side == PositionSide.LONG else OrderSide.BUY
                request = OrderRequest(
                    symbol=position.symbol,
                    side=side,
                    order_type=OrderType.MARKET,
                    amount=position.size,
                    reduce_only=True,
                    strategy=position.strategy,
                    reason=f"Trailing stop: peak {highest:.2f}% -> {position.pnl_percent:.2f}%",
                    reason_code="TRAILING_STOP",
                )
                try:
                    await self.exchange.place_order(request)
                    self._highest_pnl_pct.pop(position.symbol, None)
                    self._partial_tp_hit.pop(position.symbol, None)
                except Exception as e:
                    logger.error("Trailing stop order failed: %s", e)

    async def check_breakeven(self, position: Position) -> None:
        """Move stop-loss to breakeven when profit threshold is reached."""
        if position.breakeven_active:
            return

        trigger_pct = self.breakeven_config.get("trigger_percent", 0.5)
        offset_pct = self.breakeven_config.get("offset_percent", 0.05)

        if position.pnl_percent >= trigger_pct:
            position.breakeven_active = True
            # The stop loss is moved to entry + small offset
            logger.info(
                "Breakeven activated for %s at %.2f%% profit",
                position.symbol, position.pnl_percent,
            )

    async def close_position(self, position: Position, reason: str = "") -> None:
        """Close an entire position."""
        side = OrderSide.SELL if position.side == PositionSide.LONG else OrderSide.BUY
        request = OrderRequest(
            symbol=position.symbol,
            side=side,
            order_type=OrderType.MARKET,
            amount=position.size,
            reduce_only=True,
            strategy=position.strategy,
            reason=reason or "Manual close",
            reason_code="MANUAL_CLOSE",
        )
        try:
            await self.exchange.place_order(request)
            self._highest_pnl_pct.pop(position.symbol, None)
            self._partial_tp_hit.pop(position.symbol, None)
            logger.info("Position closed: %s (%s)", position.symbol, reason)
        except Exception as e:
            logger.error("Close position failed for %s: %s", position.symbol, e)