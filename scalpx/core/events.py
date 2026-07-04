"""Event-driven architecture with internal event bus."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Callable, Coroutine, Optional, Union

from scalpx.core.types import (
    Order, OrderRequest, Position, Signal, Ticker, OHLCV, Trade, Balance,
)

logger = logging.getLogger("scalpx.events")


class EventType(str, Enum):
    # Market data
    TICKER = "ticker"
    OHLCV = "ohlcv"
    ORDERBOOK = "orderbook"
    TRADE = "trade"

    # Trading
    SIGNAL = "signal"
    ORDER_NEW = "order_new"
    ORDER_UPDATE = "order_update"
    ORDER_CANCEL = "order_cancel"
    FILL = "fill"

    # Position
    POSITION_UPDATE = "position_update"
    POSITION_CLOSE = "position_close"

    # Risk
    RISK_ALERT = "risk_alert"
    RISK_KILL_SWITCH = "risk_kill_switch"
    CIRCUIT_BREAKER = "circuit_breaker"

    # System
    ENGINE_START = "engine_start"
    ENGINE_STOP = "engine_stop"
    ERROR = "error"
    HEARTBEAT = "heartbeat"
    STRATEGY_ACTION = "strategy_action"
    NOTIFICATION = "notification"
    LOG = "log"

    # Backtest
    BACKTEST_START = "backtest_start"
    BACKTEST_END = "backtest_end"


@dataclass
class Event:
    event_type: EventType
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    data: Any = None
    source: str = ""


@dataclass
class MarketEvent(Event):
    event_type: EventType = EventType.TICKER
    ticker: Optional[Ticker] = None
    ohlcv: Optional[OHLCV] = None
    trades: list[Trade] = field(default_factory=list)
    symbol: str = ""
    timeframe: str = ""


@dataclass
class SignalEvent(Event):
    event_type: EventType = EventType.SIGNAL
    signal: Optional[Signal] = None


@dataclass
class OrderEvent(Event):
    event_type: EventType = EventType.ORDER_NEW
    order_request: Optional[OrderRequest] = None
    order: Optional[Order] = None


@dataclass
class FillEvent(Event):
    event_type: EventType = EventType.FILL
    order: Optional[Order] = None
    fill_price: float = 0.0
    fill_amount: float = 0.0
    fee: float = 0.0


@dataclass
class PositionEvent(Event):
    event_type: EventType = EventType.POSITION_UPDATE
    position: Optional[Position] = None


@dataclass
class RiskEvent(Event):
    event_type: EventType = EventType.RISK_ALERT
    message: str = ""
    level: str = "warning"
    reason_code: str = ""


# Type alias for handlers
Handler = Union[
    Callable[[Event], None],
    Callable[[Event], Coroutine[Any, Any, None]],
]


class EventBus:
    """Async event bus for decoupled component communication."""

    def __init__(self) -> None:
        self._handlers: dict[EventType, list[Handler]] = defaultdict(list)
        self._global_handlers: list[Handler] = []
        self._history: list[Event] = []
        self._max_history: int = 10000
        self._paused: bool = False

    def subscribe(self, event_type: EventType, handler: Handler) -> None:
        self._handlers[event_type].append(handler)
        logger.debug("Subscribed %s to %s", handler.__name__, event_type.value)

    def subscribe_all(self, handler: Handler) -> None:
        self._global_handlers.append(handler)

    def unsubscribe(self, event_type: EventType, handler: Handler) -> None:
        if handler in self._handlers[event_type]:
            self._handlers[event_type].remove(handler)

    async def publish(self, event: Event) -> None:
        if self._paused:
            return

        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

        handlers = list(self._handlers.get(event.event_type, []))
        handlers += self._global_handlers

        for handler in handlers:
            try:
                result = handler(event)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as e:
                logger.error(
                    "Handler %s failed for %s: %s",
                    handler.__name__,
                    event.event_type.value,
                    e,
                    exc_info=True,
                )

    def publish_sync(self, event: Event) -> None:
        """Publish synchronously — for non-async contexts."""
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

        handlers = list(self._handlers.get(event.event_type, []))
        handlers += self._global_handlers

        for handler in handlers:
            try:
                handler(event)
            except Exception as e:
                logger.error(
                    "Sync handler %s failed for %s: %s",
                    handler.__name__,
                    event.event_type.value,
                    e,
                    exc_info=True,
                )

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def get_history(
        self,
        event_type: Optional[EventType] = None,
        limit: int = 100,
    ) -> list[Event]:
        events = self._history
        if event_type:
            events = [e for e in events if e.event_type == event_type]
        return events[-limit:]

    def clear_history(self) -> None:
        self._history.clear()