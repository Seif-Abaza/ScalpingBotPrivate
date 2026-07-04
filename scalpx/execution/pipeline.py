"""Execution pipeline — Signal → Risk Check → Order Creation → Fill Tracking → Position Update.

Uses EventBus to decouple all components. Each stage is an async handler
that publishes events for the next stage to consume.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from scalpx.core.events import Event, EventBus, EventType
from scalpx.core.types import Direction, OrderSide, OrderRequest, OrderType, SignalResult

log = logging.getLogger("scalpx.execution.pipeline")


class ExecutionPipeline:
    """Full execution pipeline wired via EventBus.

    Signal → Risk Check → Order Creation → Fill Tracking → Position Update

    Each stage can be independently replaced or extended.
    """

    def __init__(
        self,
        event_bus: EventBus,
        risk_manager: Any = None,
        order_manager: Any = None,
        position_manager: Any = None,
        exchange: Any = None,
    ):
        self._event_bus = event_bus
        self._risk_manager = risk_manager
        self._order_manager = order_manager
        self._position_manager = position_manager
        self._exchange = exchange

        # Execution state
        self._pending_signals: dict[str, SignalResult] = {}
        self._executed_count = 0
        self._blocked_count = 0

    def wire(self) -> None:
        """Wire up all event handlers to form the pipeline."""
        self._event_bus.subscribe(EventType.SIGNAL, self._on_signal)
        self._event_bus.subscribe(EventType.ORDER_FILLED, self._on_order_filled)
        self._event_bus.subscribe(EventType.ORDER_REJECTED, self._on_order_rejected)
        self._event_bus.subscribe(EventType.ORDER_CANCELLED, self._on_order_cancelled)
        self._event_bus.subscribe(EventType.POSITION_SL_HIT, self._on_position_closed)
        self._event_bus.subscribe(EventType.POSITION_TP_HIT, self._on_position_closed)

    # ─── Stage 1: Signal Reception ────────────────────────────────────────

    async def _on_signal(self, event: Event) -> None:
        """Receive signal → risk check → create order."""
        data = event.data
        symbol = data.get("symbol", "")
        signal_data = data.get("signal", {})
        source = event.source

        # Reconstruct SignalResult
        signal = SignalResult(
            direction=Direction(signal_data.get("direction", "HOLD")),
            confidence=signal_data.get("confidence", 0),
            reason=signal_data.get("reason", ""),
            strategy_name=signal_data.get("strategy", source),
            metadata=signal_data.get("metadata", {}),
        )

        if not signal.is_actionable:
            return

        log.info(
            "Pipeline: signal %s %s conf=%d from %s",
            symbol, signal.direction.value, signal.confidence, signal.strategy_name,
        )

        # Risk check
        if self._risk_manager:
            # Get balance for risk check
            balance = await self._get_balance()
            if not balance:
                log.warning("Pipeline: cannot get balance for risk check")
                return

            risk_ok, risk_reason = self._risk_manager.check_signal(
                symbol, signal, balance, None
            )
            if not risk_ok:
                self._blocked_count += 1
                log.info("Pipeline: signal blocked by risk — %s: %s", symbol, risk_reason)
                return

        # Create order
        await self._create_order(symbol, signal)

    # ─── Stage 2: Order Creation ──────────────────────────────────────────

    async def _create_order(self, symbol: str, signal: SignalResult) -> None:
        """Create and submit an order based on the signal."""
        if not self._order_manager:
            log.warning("Pipeline: no order manager configured")
            return

        side = OrderSide.BUY if signal.direction == Direction.BUY else OrderSide.SELL

        # Get current price for sizing
        price = await self._get_price(symbol)
        if price <= 0:
            log.warning("Pipeline: cannot get price for %s", symbol)
            return

        # Calculate SL/TP
        atr = await self._get_atr(symbol)
        sl, tp, size = self._calc_risk_params(price, atr, side.value)

        if size <= 0:
            log.warning("Pipeline: calculated size is 0 for %s", symbol)
            return

        request = OrderRequest(
            symbol=symbol,
            side=side,
            order_type=OrderType.MARKET,
            amount=size,
            stop_loss=sl,
            take_profit=tp,
            metadata={
                "strategy": signal.strategy_name,
                "signal_confidence": signal.confidence,
                "signal_reason": signal.reason,
            },
        )

        result = await self._order_manager.submit(request)
        if result:
            self._executed_count += 1
            log.info(
                "Pipeline: order submitted %s %s size=%.6f sl=%.4f tp=%.4f",
                side.value, symbol, size, sl, tp,
            )

    # ─── Stage 3: Fill Tracking ───────────────────────────────────────────

    async def _on_order_filled(self, event: Event) -> None:
        """Handle order fill → open/update position."""
        data = event.data
        symbol = data.get("symbol", "")
        side = data.get("side", "")
        filled = data.get("filled_size", data.get("filled", 0))
        avg_price = data.get("average_price", data.get("average", data.get("price", 0)))
        metadata = data.get("metadata", {})

        if not self._position_manager:
            return

        # Check if this is adding to an existing position
        existing = self._position_manager.get_by_symbol(symbol)
        if existing:
            # Scale into existing position
            pos = existing[0]
            await self._position_manager.scale_in(pos.id, filled, avg_price)
            log.info("Pipeline: scaled into %s %s @ %.4f", side, symbol, avg_price)
        else:
            # Open new position
            sl = data.get("stop_loss", 0)
            tp = data.get("take_profit", 0)
            strategy = metadata.get("strategy", "unknown")

            await self._position_manager.open(
                symbol=symbol,
                side="long" if side == "buy" else "short",
                entry_price=avg_price,
                size=filled,
                stop_loss=sl,
                take_profit=tp,
                strategy=strategy,
            )
            log.info("Pipeline: opened %s %s @ %.4f size=%.6f", side, symbol, avg_price, filled)

    async def _on_order_rejected(self, event: Event) -> None:
        """Handle order rejection."""
        data = event.data
        log.warning("Pipeline: order rejected — %s: %s", data.get("symbol"), data.get("error", data.get("raw")))

    async def _on_order_cancelled(self, event: Event) -> None:
        """Handle order cancellation."""
        data = event.data
        log.info("Pipeline: order cancelled — %s %s", data.get("order_id"), data.get("symbol"))

    # ─── Stage 4: Position Close Handling ─────────────────────────────────

    async def _on_position_closed(self, event: Event) -> None:
        """Handle position close (SL/TP hit)."""
        data = event.data
        reason = data.get("close_reason", event.type.value)
        log.info(
            "Pipeline: position closed %s %s PnL=%.2f reason=%s",
            data.get("side"), data.get("symbol"), data.get("unrealized_pnl", 0), reason,
        )

        # Update risk manager
        if self._risk_manager:
            self._risk_manager.on_trade_closed(data.get("realized_pnl", data.get("unrealized_pnl", 0)))

    # ─── Helpers ──────────────────────────────────────────────────────────

    async def _get_balance(self) -> Any:
        """Get current balance from exchange."""
        if self._exchange:
            try:
                return await self._exchange.fetch_balance()
            except Exception as e:
                log.error("Pipeline: fetch balance failed: %s", e)
        return None

    async def _get_price(self, symbol: str) -> float:
        """Get current price from exchange."""
        if self._exchange:
            try:
                ticker = await self._exchange.fetch_ticker(symbol)
                return ticker.last if hasattr(ticker, "last") else ticker.get("last", 0)
            except Exception as e:
                log.error("Pipeline: fetch price failed for %s: %s", symbol, e)
        return 0.0

    async def _get_atr(self, symbol: str) -> float:
        """Get current ATR (from last computed data)."""
        # This would typically come from the indicator engine
        # For now, use a simple estimate
        price = await self._get_price(symbol)
        return price * 0.003 if price > 0 else 0.0

    def _calc_risk_params(self, price: float, atr: float, side: str) -> tuple[float, float, float]:
        """Calculate SL, TP, and position size."""
        if not self._risk_manager:
            return 0.0, 0.0, 0.0

        sl = self._risk_manager.calc_stop_loss(price, atr, side)
        tp = self._risk_manager.calc_take_profit(price, sl, side)

        balance = self._risk_manager.investment_amount
        size = self._risk_manager.position_size(balance, price, sl)

        return sl, tp, size

    # ─── Stats ────────────────────────────────────────────────────────────

    def get_stats(self) -> dict[str, Any]:
        return {
            "executed": self._executed_count,
            "blocked": self._blocked_count,
            "pending_signals": len(self._pending_signals),
        }
