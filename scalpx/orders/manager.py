"""Order Manager — submission, cancellation, modification with retry logic and state tracking."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable, Awaitable

from scalpx.core.events import Event, EventBus, EventType
from scalpx.orders.types import OrderRequest, OrderResult, OrderStatus

log = logging.getLogger("scalpx.orders.manager")


class OrderManager:
    """Manages order lifecycle with retry logic, state tracking, and event publishing.

    Wraps an exchange adapter to provide:
    - Automatic retry with exponential backoff
    - Order state tracking (in-memory)
    - Event publishing for all order state transitions
    - Slippage checking
    """

    def __init__(
        self,
        exchange: Any,
        event_bus: EventBus,
        max_retry_attempts: int = 3,
        backoff_base: float = 1.0,
        backoff_multiplier: float = 2.0,
        max_slippage_pct: float = 0.5,
    ):
        self._exchange = exchange
        self._event_bus = event_bus
        self._max_retries = max_retry_attempts
        self._backoff_base = backoff_base
        self._backoff_multiplier = backoff_multiplier
        self._max_slippage_pct = max_slippage_pct

        # Order state tracking: order_id -> OrderResult
        self._active_orders: dict[str, OrderResult] = {}
        self._order_history: list[OrderResult] = []
        self._pending_count = 0

    @property
    def active_orders(self) -> dict[str, OrderResult]:
        return dict(self._active_orders)

    @property
    def pending_count(self) -> int:
        return self._pending_count

    # ─── Order Submission ─────────────────────────────────────────────────

    async def submit(self, request: OrderRequest) -> OrderResult | None:
        """Submit an order with retry logic.

        Returns OrderResult on success, None if all retries exhausted.
        """
        self._pending_count += 1
        log.info("Submitting order: %s %s %.6f", request.side.value, request.symbol, request.size)
        try:
            result = await self._submit_with_retry(request)
            if result:
                self._active_orders[result.order_id] = result
                self._order_history.append(result)

                # Publish event based on status
                if result.status == OrderStatus.FILLED:
                    log.info("STATE: Order FILLED — id=%s symbol=%s", result.order_id, result.symbol)
                    await self._publish_event(EventType.ORDER_FILLED, result, request)
                elif result.status == OrderStatus.OPEN:
                    log.info("STATE: Order OPEN — id=%s symbol=%s", result.order_id, result.symbol)
                    await self._publish_event(EventType.ORDER_SUBMITTED, result, request)
                elif result.status == OrderStatus.REJECTED:
                    log.warning("STATE: Order REJECTED — id=%s symbol=%s raw=%s", result.order_id, result.symbol, result.raw)
                    await self._publish_event(EventType.ORDER_REJECTED, result, request)
                else:
                    log.info("STATE: Order SUBMITTED — id=%s symbol=%s status=%s", result.order_id, result.symbol, result.status)
                    await self._publish_event(EventType.ORDER_SUBMITTED, result, request)

            return result
        finally:
            self._pending_count -= 1

    async def _submit_with_retry(self, request: OrderRequest) -> OrderResult | None:
        """Submit with exponential backoff retry."""
        last_error: Exception | None = None

        for attempt in range(self._max_retries):
            try:
                await self._publish_event(EventType.ORDER_NEW, None, request)

                result = await self._exchange.create_order(request)

                # Slippage check for market orders
                if request.price and result.average_price > 0:
                    if not self._check_slippage(request.price, result.average_price):
                        log.warning(
                            "Slippage exceeded: expected=%.4f actual=%.4f",
                            request.price, result.average_price,
                        )

                return result

            except Exception as e:
                last_error = e
                if attempt < self._max_retries - 1:
                    delay = self._backoff_base * (self._backoff_multiplier ** attempt)
                    log.warning(
                        "Order submit failed (attempt %d/%d): %s — retrying in %.1fs",
                        attempt + 1, self._max_retries, e, delay,
                    )
                    await asyncio.sleep(delay)
                else:
                    log.error(
                        "Order submit failed after %d attempts: %s",
                        self._max_retries, e,
                    )

        # All retries exhausted
        await self._publish_event(EventType.ORDER_ERROR, None, request, error=str(last_error))
        return None

    # ─── Order Cancellation ───────────────────────────────────────────────

    async def cancel(self, order_id: str, symbol: str) -> OrderResult | None:
        """Cancel an open order."""
        try:
            result = await self._exchange.cancel_order(order_id, symbol)

            if result:
                self._update_order_state(order_id, result)
                await self._publish_event(EventType.ORDER_CANCELLED, result)

            return result
        except Exception as e:
            log.error("Cancel order %s failed: %s", order_id, e)
            return None

    async def cancel_all(self, symbol: str | None = None) -> int:
        """Cancel all open orders, optionally for a specific symbol.

        Returns number of cancelled orders.
        """
        cancelled = 0
        orders = list(self._active_orders.values())

        for order in orders:
            if symbol and order.symbol != symbol:
                continue
            if order.status in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED):
                result = await self.cancel(order.order_id, order.symbol)
                if result:
                    cancelled += 1

        return cancelled

    # ─── Order Modification ───────────────────────────────────────────────

    async def modify(
        self,
        order_id: str,
        symbol: str,
        price: float | None = None,
        size: float | None = None,
        stop_price: float | None = None,
    ) -> OrderResult | None:
        """Modify an existing order."""
        try:
            result = await self._exchange.modify_order(
                order_id, symbol, price=price, amount=size, stop_price=stop_price,
            )
            if result:
                self._update_order_state(order_id, result)
            return result
        except Exception as e:
            log.error("Modify order %s failed: %s", order_id, e)
            return None

    # ─── Order Queries ────────────────────────────────────────────────────

    async def fetch_order(self, order_id: str, symbol: str) -> OrderResult | None:
        """Fetch current state of an order from the exchange."""
        try:
            result = await self._exchange.fetch_order(order_id, symbol)
            if result:
                self._update_order_state(order_id, result)
            return result
        except Exception as e:
            log.error("Fetch order %s failed: %s", order_id, e)
            return None

    async def fetch_open_orders(self, symbol: str | None = None) -> list[OrderResult]:
        """Fetch all open orders from the exchange."""
        try:
            results = await self._exchange.fetch_open_orders(symbol)
            for r in results:
                self._active_orders[r.order_id] = r
            return results
        except Exception as e:
            log.error("Fetch open orders failed: %s", e)
            return []

    async def sync_orders(self, symbol: str | None = None) -> None:
        """Sync local order state with exchange."""
        exchange_orders = await self.fetch_open_orders(symbol)
        exchange_ids = {o.order_id for o in exchange_orders}

        # Mark orders no longer on exchange as completed
        for oid, order in list(self._active_orders.items()):
            if oid not in exchange_ids and not order.is_complete:
                # Order may have been filled or cancelled
                fetched = await self.fetch_order(oid, order.symbol)
                if fetched and fetched.is_complete:
                    self._update_order_state(oid, fetched)

    # ─── State Management ─────────────────────────────────────────────────

    def _update_order_state(self, order_id: str, result: OrderResult) -> None:
        """Update tracked order state."""
        self._active_orders[order_id] = result
        if result.is_complete and order_id in self._active_orders:
            # Move to history
            del self._active_orders[order_id]

    def _check_slippage(self, expected: float, actual: float) -> bool:
        """Check if slippage is within acceptable limits."""
        if expected <= 0:
            return True
        slippage = abs(actual - expected) / expected * 100
        return slippage <= self._max_slippage_pct

    def get_history(self, symbol: str | None = None, limit: int = 100) -> list[OrderResult]:
        """Get order history, optionally filtered by symbol."""
        history = self._order_history
        if symbol:
            history = [o for o in history if o.symbol == symbol]
        return history[-limit:]

    def get_stats(self) -> dict[str, Any]:
        """Get order manager statistics."""
        total = len(self._order_history)
        filled = sum(1 for o in self._order_history if o.is_filled)
        cancelled = sum(1 for o in self._order_history if o.status == OrderStatus.CANCELLED)
        rejected = sum(1 for o in self._order_history if o.status == OrderStatus.REJECTED)

        return {
            "total_orders": total,
            "filled": filled,
            "cancelled": cancelled,
            "rejected": rejected,
            "active": len(self._active_orders),
            "pending": self._pending_count,
            "fill_rate": filled / total if total > 0 else 0.0,
        }

    # ─── Event Publishing ─────────────────────────────────────────────────

    async def _publish_event(
        self,
        event_type: EventType,
        result: OrderResult | None,
        request: OrderRequest | None = None,
        error: str | None = None,
    ) -> None:
        """Publish an order event."""
        data: dict[str, Any] = {}
        if result:
            data.update(result.to_dict())
        if request:
            data["symbol"] = request.symbol
            data["side"] = request.side.value if hasattr(request.side, "value") else str(request.side)
            data["order_type"] = request.order_type.value if hasattr(request.order_type, "value") else str(request.order_type)
            data["size"] = request.size
            if request.metadata:
                data["metadata"] = request.metadata
        if error:
            data["error"] = error

        await self._event_bus.publish(Event(
            type=event_type,
            data=data,
            source="order_manager",
        ))
