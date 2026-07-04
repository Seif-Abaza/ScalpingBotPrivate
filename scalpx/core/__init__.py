"""Core module — Event bus, engine, types, registry."""

from scalpx.core.events import EventBus, Event, EventType
from scalpx.core.types import Direction, SignalResult, OrderSide, OrderType, PositionSide
from scalpx.core.registry import PluginRegistry
from scalpx.core.engine import TradingEngine

__all__ = [
    "EventBus", "Event", "EventType",
    "Direction", "SignalResult", "OrderSide", "OrderType", "PositionSide",
    "PluginRegistry",
    "TradingEngine",
]
