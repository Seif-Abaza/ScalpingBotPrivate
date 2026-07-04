"""Order management with retry logic."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from scalpx.core.events import EventBus, Event, EventType, FillEvent, OrderEvent
from scalpx.core.types import Order, OrderRequest, OrderStatus

logger = logging.getLogger("scalpx.orders")


class OrderManager:
    """Manages order lifecycle with retry and recovery."""

    def __init__(
        self,
        config: dict[str, Any],
        exchange: Any,
        event_bus: EventBus,
        retry_config: dict[str, Any],
    ) -> None:
        self.config = config
        self.exchange = exchange
        self.event_bus = event_bus
        self.max_retries = retry_config.get("max_retries", 3)
        self.retry_delay = retry_config.get("retry_delay_seconds", 2)
        self.backoff_multiplier = retry_config.get("backoff_multiplier", 2.0)
        self._active_orders: dict[str, Order] = {}

    async def place_order(self, request: OrderRequest) -> Optional[Order]:
        """Place an order with automatic retry on failure."""
        last_error = None
        delay = self.retry_delay

        for attempt in range(1, self.max_retries + 1):
            try:
                order = await self.exchange.place_order(request)
                self._active_orders[order.client_order_id] = order

                await self.event_bus.publish(OrderEvent(
                    event_type=EventType.ORDER_NEW,
                    order=order,
                    order_request=request,
                    source="order_manager",
                ))

                logger.info(
                    "Order placed: %s %s %.4f @ %s [%s] (attempt %d)",
                    request.side.value, request.symbol, request.amount,
                    request.price or "market", order.id, attempt,
                )

                # If market order, check if filled immediately
                if order.status == OrderStatus.FILLED:
                    await self.event_bus.publish(FillEvent(
                        order=order,
                        fill_price=order.average_price or order.price or 0,
                        fill_amount=order.filled,
                        fee=order.fee,
                        source="order_manager",
                    ))

                return order

            except Exception as e:
                last_error = e
                logger.warning(
                    "Order attempt %d/%d failed for %s: %s",
                    attempt, self.max_retries, request.symbol, e,
                )
                if attempt < self.max_retries:
                    await asyncio.sleep(delay)
                    delay *= self.backoff_multiplier

        logger.error(
            "Order failed after %d attempts for %s: %s",
            self.max_retries, request.symbol, last_error,
        )
        await self.event_bus.publish(Event(
            event_type=EventType.ERROR,
            data={"error": str(last_error), "order_request": str(request)},
            source="order_manager",
        ))
        return None

    async def cancel_order(self, symbol: str, order_id: str) -> bool:
        """Cancel an order."""
        try:
            result = await self.exchange.cancel_order(symbol, order_id)
            if result:
                self._active_orders.pop(order_id, None)
                await self.event_bus.publish(OrderEvent(
                    event_type=EventType.ORDER_CANCEL,
                    order=Order(
                        id=order_id, client_order_id=order_id,
                        symbol=symbol, side=None, order_type=None,
                        status=OrderStatus.CANCELLED, amount=0,
                    ),
                    source="order_manager",
                ))
                logger.info("Order cancelled: %s %s", symbol, order_id)
            return result
        except Exception as e:
            logger.error("Cancel order failed: %s", e)
            return False

    async def cancel_all(self, symbol: str) -> bool:
        """Cancel all orders for a symbol."""
        result = await self.exchange.cancel_all_orders(symbol)
        if result:
            self._active_orders = {
                k: v for k, v in self._active_orders.items()
                if v.symbol != symbol
            }
        return result

    async def get_open_orders(self, symbol: Optional[str] = None) -> list[Order]:
        return await self.exchange.get_open_orders(symbol)