"""Tests for the EventBus."""

from __future__ import annotations

import pytest
from scalpx.core.events import EventBus, EventType, Event


@pytest.mark.asyncio
async def test_event_bus_subscribe_and_publish(event_bus):
    """Test basic subscribe/publish flow."""
    received = []

    async def handler(event):
        received.append(event)

    event_bus.subscribe(EventType.SIGNAL, handler)
    await event_bus.publish(
        Event(
            type=EventType.SIGNAL,
            data={"symbol": "BTC/USDT", "direction": "BUY"},
        )
    )

    assert len(received) == 1
    assert received[0].data["symbol"] == "BTC/USDT"


@pytest.mark.asyncio
async def test_event_bus_multiple_handlers(event_bus):
    """Test multiple handlers for same event type."""
    count = {"a": 0, "b": 0}

    async def h_a(e):
        count["a"] += 1

    async def h_b(e):
        count["b"] += 1

    event_bus.subscribe(EventType.MARKET_DATA, h_a)
    event_bus.subscribe(EventType.MARKET_DATA, h_b)

    await event_bus.publish(Event(type=EventType.MARKET_DATA, data={}))

    assert count["a"] == 1
    assert count["b"] == 1


@pytest.mark.asyncio
async def test_event_bus_no_cross_subscription(event_bus):
    """Test that handlers only receive subscribed event types."""
    received = []

    async def handler(e):
        received.append(e)

    event_bus.subscribe(EventType.SIGNAL, handler)
    await event_bus.publish(Event(type=EventType.MARKET_DATA, data={}))

    assert len(received) == 0


@pytest.mark.asyncio
async def test_event_bus_handler_error_doesnt_break(event_bus):
    """Test that handler errors don't prevent other handlers from running."""
    results = []

    async def bad_handler(event):
        raise ValueError("boom")

    async def good_handler(event):
        results.append("ok")

    event_bus.subscribe(EventType.ORDER_FILLED, bad_handler)
    event_bus.subscribe(EventType.ORDER_FILLED, good_handler)

    await event_bus.publish(Event(type=EventType.ORDER_FILLED, data={}))

    assert results == ["ok"]


@pytest.mark.asyncio
async def test_event_fields():
    """Test Event dataclass fields."""
    event = Event(
        type=EventType.SIGNAL,
        data={"extra": 1},
        source="test_strategy",
    )

    assert event.type == EventType.SIGNAL
    assert event.data["extra"] == 1
    assert event.source == "test_strategy"
    assert event.id is not None
    assert event.timestamp is not None


@pytest.mark.asyncio
async def test_event_to_dict():
    """Test Event serialization."""
    event = Event(
        type=EventType.SIGNAL,
        data={"symbol": "ETH/USDT"},
        source="ema_cross",
    )
    d = event.to_dict()
    assert d["type"] == "signal"
    assert d["data"]["symbol"] == "ETH/USDT"
    assert d["source"] == "ema_cross"
    assert "id" in d
    assert "timestamp" in d
