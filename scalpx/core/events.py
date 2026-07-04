"""Event bus — publish/subscribe system for decoupled component communication."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Awaitable
from uuid import uuid4

log = logging.getLogger("scalpx.events")


class EventType(str, Enum):
    """All event types in the system."""
    # Market data
    MARKET_DATA = "market_data"
    TICKER = "ticker"
    ORDERBOOK = "orderbook"
    CANDLE = "candle"

    # Strategy
    SIGNAL = "signal"
    STRATEGY_ERROR = "strategy_error"

    # Orders
    ORDER_NEW = "order_new"
    ORDER_SUBMITTED = "order_submitted"
    ORDER_FILLED = "order_filled"
    ORDER_PARTIAL = "order_partial"
    ORDER_CANCELLED = "order_cancelled"
    ORDER_REJECTED = "order_rejected"
    ORDER_ERROR = "order_error"

    # Positions
    POSITION_OPENED = "position_opened"
    POSITION_UPDATED = "position_updated"
    POSITION_CLOSED = "position_closed"
    POSITION_SL_HIT = "position_sl_hit"
    POSITION_TP_HIT = "position_tp_hit"

    # Risk
    RISK_ALERT = "risk_alert"
    RISK_BREACH = "risk_breach"
    CIRCUIT_BREAKER = "circuit_breaker"
    KILL_SWITCH = "kill_switch"

    # System
    ENGINE_STARTED = "engine_started"
    ENGINE_STOPPED = "engine_stopped"
    ERROR = "error"
    HEARTBEAT = "heartbeat"

    # Notifications
    NOTIFY = "notify"


@dataclass
class Event:
    """Immutable event object."""
    type: EventType
    data: dict[str, Any] = field(default_factory=dict)
    source: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: str = field(default_factory=lambda: uuid4().hex)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "data": self.data,
            "source": self.source,
            "timestamp": self.timestamp.isoformat(),
        }


# Type alias for event handlers
EventHandler = Callable[[Event], Awaitable[None]]


class EventBus:
    """Async publish/subscribe event bus.

    Supports:
    - Subscribing to specific event types or all events
    - Async handlers with automatic error isolation
    - Event history for debugging (configurable max size)
    - Wildcard subscriptions
    """

    def __init__(self, max_history: int = 1000):
        self._handlers: dict[EventType, list[EventHandler]] = {}
        self._global_handlers: list[EventHandler] = []
        self._history: list[Event] = []
        self._max_history = max_history

    def subscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Subscribe a handler to a specific event type."""
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)
        log.debug("Subscribed %s to %s", handler.__name__, event_type.value)

    def subscribe_all(self, handler: EventHandler) -> None:
        """Subscribe a handler to all events."""
        self._global_handlers.append(handler)
        log.debug("Subscribed %s to all events", handler.__name__)

    def unsubscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Remove a handler from an event type."""
        if event_type in self._handlers:
            self._handlers[event_type] = [
                h for h in self._handlers[event_type] if h != handler
            ]

    async def publish(self, event: Event) -> None:
        """Publish an event to all subscribed handlers.

        Handlers are invoked concurrently. Errors are logged but don't
        propagate to the publisher.
        """
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

        handlers = list(self._handlers.get(event.type, []))
        handlers.extend(self._global_handlers)

        if not handlers:
            return

        tasks = []
        for handler in handlers:
            tasks.append(self._safe_invoke(handler, event))

        await asyncio.gather(*tasks, return_exceptions=True)

    async def _safe_invoke(self, handler: EventHandler, event: Event) -> None:
        """Invoke handler with error isolation."""
        try:
            await handler(event)
        except Exception as e:
            log.error(
                "Handler %s failed for event %s: %s",
                handler.__name__,
                event.type.value,
                e,
            )

    def get_history(self, event_type: EventType | None = None, limit: int = 50) -> list[Event]:
        """Get recent events, optionally filtered by type."""
        events = self._history
        if event_type:
            events = [e for e in events if e.type == event_type]
        return events[-limit:]

    def clear_history(self) -> None:
        """Clear event history."""
        self._history.clear()
