from __future__ import annotations

import asyncio
import pytest
from scalpx.core.events import Event, EventBus, EventType
from scalpx.core.registry import PluginRegistry
from scalpx.core.types import (
    Direction,
    SignalResult,
    OrderRequest,
    OrderResult,
    OrderSide,
    OrderType,
    OrderStatus,
    PositionSide,
    PositionInfo,
    BalanceInfo,
    TickerInfo,
    MarginMode,
)


class TestEventBus:
    @pytest.mark.asyncio
    async def test_subscribe_and_publish(self):
        bus = EventBus()
        received = []

        async def handler(event: Event):
            received.append(event)

        bus.subscribe(EventType.SIGNAL, handler)
        await bus.publish(Event(type=EventType.SIGNAL, data={"val": 42}))

        assert len(received) == 1
        assert received[0].data["val"] == 42

    @pytest.mark.asyncio
    async def test_multiple_handlers(self):
        bus = EventBus()
        results = []

        async def h1(event: Event):
            results.append("h1")

        async def h2(event: Event):
            results.append("h2")

        bus.subscribe(EventType.SIGNAL, h1)
        bus.subscribe(EventType.SIGNAL, h2)
        await bus.publish(Event(type=EventType.SIGNAL))

        assert set(results) == {"h1", "h2"}

    @pytest.mark.asyncio
    async def test_no_cross_subscription(self):
        bus = EventBus()
        received_a = []
        received_b = []

        async def handler_a(event: Event):
            received_a.append(event)

        async def handler_b(event: Event):
            received_b.append(event)

        bus.subscribe(EventType.SIGNAL, handler_a)
        bus.subscribe(EventType.ORDER_FILLED, handler_b)
        await bus.publish(Event(type=EventType.SIGNAL))

        assert len(received_a) == 1
        assert len(received_b) == 0

    @pytest.mark.asyncio
    async def test_handler_error_isolation(self):
        bus = EventBus()
        results = []

        async def bad_handler(event: Event):
            raise RuntimeError("oops")

        async def good_handler(event: Event):
            results.append("ok")

        bus.subscribe(EventType.SIGNAL, bad_handler)
        bus.subscribe(EventType.SIGNAL, good_handler)
        await bus.publish(Event(type=EventType.SIGNAL))

        assert results == ["ok"]

    @pytest.mark.asyncio
    async def test_publish_returns_none(self):
        bus = EventBus()

        async def handler(event: Event):
            pass

        bus.subscribe(EventType.SIGNAL, handler)
        result = await bus.publish(Event(type=EventType.SIGNAL))
        assert result is None

    @pytest.mark.asyncio
    async def test_unsubscribe(self):
        bus = EventBus()
        received = []

        async def handler(event: Event):
            received.append(event)

        bus.subscribe(EventType.SIGNAL, handler)
        bus.unsubscribe(EventType.SIGNAL, handler)
        await bus.publish(Event(type=EventType.SIGNAL))

        assert len(received) == 0

    @pytest.mark.asyncio
    async def test_subscribe_all(self):
        bus = EventBus()
        received = []

        async def handler(event: Event):
            received.append(event)

        bus.subscribe_all(handler)
        await bus.publish(Event(type=EventType.SIGNAL))
        await bus.publish(Event(type=EventType.CANDLE))

        assert len(received) == 2

    @pytest.mark.asyncio
    async def test_get_history(self):
        bus = EventBus()

        async def noop(event: Event):
            pass

        bus.subscribe(EventType.SIGNAL, noop)
        await bus.publish(Event(type=EventType.SIGNAL, data={"seq": 1}))
        await bus.publish(Event(type=EventType.SIGNAL, data={"seq": 2}))

        history = bus.get_history(EventType.SIGNAL)
        assert len(history) == 2
        assert history[0].data["seq"] == 1

    @pytest.mark.asyncio
    async def test_clear_history(self):
        bus = EventBus()

        async def noop(event: Event):
            pass

        bus.subscribe(EventType.SIGNAL, noop)
        await bus.publish(Event(type=EventType.SIGNAL))
        bus.clear_history()
        assert bus.get_history() == []

    @pytest.mark.asyncio
    async def test_event_to_dict(self):
        event = Event(type=EventType.SIGNAL, data={"k": "v"}, source="test")
        d = event.to_dict()
        assert d["type"] == "signal"
        assert d["data"] == {"k": "v"}
        assert d["source"] == "test"
        assert "id" in d
        assert "timestamp" in d


class TestPluginRegistry:
    def test_register_and_get(self):
        reg = PluginRegistry("test")
        reg.register("item", str)
        assert reg.get("item") is str

    def test_get_missing_returns_none(self):
        reg = PluginRegistry("test")
        assert reg.get("nope") is None

    def test_has(self):
        reg = PluginRegistry("test")
        reg.register("x", int)
        assert reg.has("x") is True
        assert reg.has("y") is False

    def test_keys(self):
        reg = PluginRegistry("test")
        reg.register("a", str)
        reg.register("b", int)
        assert set(reg.keys()) == {"a", "b"}

    def test_register_factory(self):
        reg = PluginRegistry("test")
        reg.register_factory("lazy", lambda: [1, 2, 3])
        assert reg.has("lazy")
        assert not callable(reg.get("lazy"))
        result = reg.create("lazy")
        assert result == [1, 2, 3]

    def test_list_plugins(self):
        reg = PluginRegistry("test")
        reg.register("foo", str)
        reg.register("bar", int)
        plugins = reg.list_plugins()
        keys = [p["key"] for p in plugins]
        assert "foo" in keys
        assert "bar" in keys

    def test_create(self):
        reg = PluginRegistry("test")
        reg.register("builder", dict)
        result = reg.create("builder", [("a", 1), ("b", 2)])
        assert result == {"a": 1, "b": 2}

    def test_create_missing_raises(self):
        reg = PluginRegistry("test")
        with pytest.raises(KeyError):
            reg.create("nonexistent")

    def test_create_factory(self):
        reg = PluginRegistry("test")
        reg.register_factory("adder", lambda x, y: x + y)
        result = reg.create("adder", 3, 4)
        assert result == 7


class TestDirection:
    def test_values(self):
        assert Direction.BUY.value == "BUY"
        assert Direction.SELL.value == "SELL"
        assert Direction.HOLD.value == "HOLD"

    def test_members(self):
        assert len(Direction) == 3


class TestSignalResult:
    def test_basic_fields(self):
        sig = SignalResult(
            direction=Direction.BUY,
            confidence=80,
            reason="test signal",
            strategy_name="test_strat",
        )
        assert sig.direction == Direction.BUY
        assert sig.confidence == 80
        assert sig.reason == "test signal"
        assert sig.strategy_name == "test_strat"

    def test_is_actionable_buy(self):
        sig = SignalResult(
            direction=Direction.BUY,
            confidence=80,
            reason="good",
            strategy_name="strat",
        )
        assert sig.is_actionable is True

    def test_is_actionable_sell(self):
        sig = SignalResult(
            direction=Direction.SELL,
            confidence=60,
            reason="ok",
            strategy_name="strat",
        )
        assert sig.is_actionable is True

    def test_not_actionable_hold(self):
        sig = SignalResult.hold("strat")
        assert sig.is_actionable is False

    def test_not_actionable_low_confidence(self):
        sig = SignalResult(
            direction=Direction.BUY,
            confidence=30,
            reason="weak",
            strategy_name="strat",
        )
        assert sig.is_actionable is False

    def test_hold_factory(self):
        sig = SignalResult.hold("strat", reason="no setup")
        assert sig.direction == Direction.HOLD
        assert sig.confidence == 0
        assert sig.reason == "no setup"
        assert sig.strategy_name == "strat"

    def test_hold_factory_default_reason(self):
        sig = SignalResult.hold("strat")
        assert sig.reason == "No signal"

    def test_default_values(self):
        sig = SignalResult(
            direction=Direction.BUY,
            confidence=90,
            reason="default test",
            strategy_name="strat",
        )
        assert sig.metadata == {}
        assert sig.timestamp > 0

    def test_to_dict(self):
        sig = SignalResult(
            direction=Direction.BUY,
            confidence=75,
            reason="test",
            strategy_name="strat",
            metadata={"atr": 1.5},
        )
        d = sig.to_dict()
        assert d["direction"] == "BUY"
        assert d["confidence"] == 75
        assert d["reason"] == "test"
        assert d["strategy"] == "strat"
        assert d["metadata"] == {"atr": 1.5}


class TestOrderRequest:
    def test_basic_fields(self):
        req = OrderRequest(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            amount=0.1,
        )
        assert req.symbol == "BTC/USDT"
        assert req.side == OrderSide.BUY
        assert req.order_type == OrderType.MARKET
        assert req.amount == 0.1

    def test_optional_fields(self):
        req = OrderRequest(
            symbol="ETH/USDT",
            side=OrderSide.SELL,
            order_type=OrderType.LIMIT,
            amount=1.0,
            price=2000.0,
        )
        assert req.price == 2000.0
        assert req.metadata == {}
        assert req.reduce_only is False

    def test_with_stop_and_tp(self):
        req = OrderRequest(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            amount=0.5,
            price=50000.0,
            stop_loss=49000.0,
            take_profit=52000.0,
        )
        assert req.stop_loss == 49000.0
        assert req.take_profit == 52000.0


class TestOrderResult:
    def test_basic_fields(self):
        res = OrderResult(
            order_id="12345",
            symbol="BTC/USDT",
            status=OrderStatus.FILLED,
            side="buy",
            amount=0.1,
            price=50000.0,
            filled=0.1,
            cost=5000.0,
            fee=2.5,
        )
        assert res.order_id == "12345"
        assert res.status == OrderStatus.FILLED

    def test_default_status(self):
        res = OrderResult(order_id="1")
        assert res.status == OrderStatus.SUBMITTED
        assert res.filled == 0.0

    def test_cost_calculation(self):
        res = OrderResult(
            order_id="1",
            price=100.0,
            filled=2.0,
            cost=200.0,
        )
        assert res.cost == 200.0


class TestPositionInfo:
    def test_basic_fields(self):
        pos = PositionInfo(
            symbol="BTC/USDT",
            side=PositionSide.LONG,
            size=0.1,
            entry_price=50000.0,
            unrealized_pnl=100.0,
            leverage=10,
        )
        assert pos.symbol == "BTC/USDT"
        assert pos.side == PositionSide.LONG
        assert pos.size == 0.1
        assert pos.unrealized_pnl == 100.0

    def test_defaults(self):
        pos = PositionInfo(
            symbol="ETH/USDT",
            side=PositionSide.SHORT,
            size=1.0,
            entry_price=2000.0,
        )
        assert pos.mark_price == 0.0
        assert pos.leverage == 1
        assert pos.margin_mode == MarginMode.CROSS


class TestBalanceInfo:
    def test_basic_fields(self):
        bal = BalanceInfo(free=8000.0, used=2000.0, total=10000.0)
        assert bal.total == 10000.0
        assert bal.free == 8000.0
        assert bal.used == 2000.0

    def test_defaults(self):
        bal = BalanceInfo()
        assert bal.free == 0.0
        assert bal.currency == "USDT"


class TestTickerInfo:
    def test_basic_fields(self):
        tick = TickerInfo(
            symbol="BTC/USDT",
            last=50000.0,
            bid=49999.0,
            ask=50001.0,
            high=51000.0,
            low=49000.0,
            volume=1000.0,
        )
        assert tick.last == 50000.0
        assert tick.bid == 49999.0
        assert tick.ask == 50001.0
