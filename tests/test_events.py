"""Tests for the event bus."""

import asyncio
import pytest
from scalpx.core.events import EventBus, Event, EventType


@pytest.fixture
def bus():
    return EventBus()


@pytest.mark.asyncio
async def test_subscribe_and_publish(bus):
    received = []

    async def handler(event: Event):
        received.append(event)

    bus.subscribe(EventType.TICKER, handler)
    await bus.publish(Event(event_type=EventType.TICKER, data="test"))

    assert len(received) == 1
    assert received[0].data == "test"


@pytest.mark.asyncio
async def test_multiple_handlers(bus):
    count = {"a": 0, "b": 0}

    async def handler_a(event):
        count["a"] += 1

    async def handler_b(event):
        count["b"] += 1

    bus.subscribe(EventType.SIGNAL, handler_a)
    bus.subscribe(EventType.SIGNAL, handler_b)
    await bus.publish(Event(event_type=EventType.SIGNAL))

    assert count["a"] == 1
    assert count["b"] == 1


@pytest.mark.asyncio
async def test_global_handler(bus):
    received = []

    async def global_handler(event):
        received.append(event.event_type)

    bus.subscribe_all(global_handler)
    await bus.publish(Event(event_type=EventType.TICKER))
    await bus.publish(Event(event_type=EventType.SIGNAL))

    assert EventType.TICKER in received
    assert EventType.SIGNAL in received


@pytest.mark.asyncio
async def test_unsubscribe(bus):
    count = {"a": 0}

    async def handler(event):
        count["a"] += 1

    bus.subscribe(EventType.ERROR, handler)
    await bus.publish(Event(event_type=EventType.ERROR))
    assert count["a"] == 1

    bus.unsubscribe(EventType.ERROR, handler)
    await bus.publish(Event(event_type=EventType.ERROR))
    assert count["a"] == 1  # Not called again


@pytest.mark.asyncio
async def test_history(bus):
    for i in range(5):
        await bus.publish(Event(event_type=EventType.TICKER, data=i))

    history = bus.get_history(EventType.TICKER, limit=3)
    assert len(history) == 3
    assert history[-1].data == 4


@pytest.mark.asyncio
async def test_pause_resume(bus):
    received = []

    async def handler(event):
        received.append(1)

    bus.subscribe(EventType.TICKER, handler)
    bus.pause()
    await bus.publish(Event(event_type=EventType.TICKER))
    assert len(received) == 0

    bus.resume()
    await bus.publish(Event(event_type=EventType.TICKER))
    assert len(received) == 1