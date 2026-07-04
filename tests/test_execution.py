from __future__ import annotations

import asyncio
import time
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import dataclass
from scalpx.execution.algorithms import (
    AlgoOrderResult,
    TWAPExecutor,
    VWAPExecutor,
    IcebergExecutor,
)
from scalpx.execution.pipeline import ExecutionPipeline
from scalpx.core.events import EventBus, Event, EventType
from scalpx.core.types import SignalResult, Direction, OrderSide as CoreOrderSide
from scalpx.orders.types import (
    OrderRequest as OrdersOrderRequest,
    OrderResult,
    OrderSide,
    OrderType,
    OrderStatus,
)


# ─── Helper: mock order result object ────────────────────────────────────────
def make_order_result(
    order_id: str = "order_1",
    filled_size: float = 0.1,
    average_price: float = 50000.0,
    fees: float = 2.5,
    status: OrderStatus = OrderStatus.FILLED,
) -> OrderResult:
    """Build an orders.types.OrderResult with sensible defaults."""
    return OrderResult(
        order_id=order_id,
        symbol="BTC/USDT",
        side="buy",
        order_type="market",
        size=filled_size,
        price=average_price,
        filled_size=filled_size,
        average_price=average_price,
        status=status,
        fees=fees,
    )


# ─── Fixtures ────────────────────────────────────────────────────────────────
@pytest.fixture
def mock_exchange():
    """Mock exchange that returns OrderResult objects (what algorithms expect)."""
    ex = AsyncMock()
    ex.create_order = AsyncMock(return_value=make_order_result())
    ex.fetch_ticker = AsyncMock(return_value=MagicMock(last=50000.0, volume=1000.0))
    ex.fetch_ohlcv = AsyncMock(return_value=None)
    ex.price_to_precision = MagicMock(return_value=50000.0)
    ex.cancel_order = AsyncMock(return_value=True)
    return ex


@pytest.fixture
def event_bus():
    return EventBus()


@pytest.fixture
def risk_manager():
    rm = MagicMock()
    rm.check_signal.return_value = (True, "ok")
    rm.calc_stop_loss.return_value = 49000.0
    rm.calc_take_profit.return_value = 52000.0
    rm.investment_amount = 10000.0
    rm.position_size.return_value = 0.1
    rm.on_trade_closed = MagicMock()
    return rm


@pytest.fixture
def order_manager():
    om = AsyncMock()
    om.submit = AsyncMock(return_value=make_order_result())
    return om


# ─── AlgoOrderResult ─────────────────────────────────────────────────────────
class TestAlgoOrderResult:
    def test_basic_fields(self):
        r = AlgoOrderResult()
        assert r.total_filled == 0.0
        assert r.average_price == 0.0
        assert r.total_fees == 0.0
        assert r.elapsed_seconds == 0.0
        assert r.orders == []

    def test_success_property(self):
        r = AlgoOrderResult(total_filled=0.0)
        assert r.success is False
        r.total_filled = 0.5
        assert r.success is True

    def test_with_orders(self):
        o1 = make_order_result(filled_size=0.05, average_price=50000, fees=1.0)
        o2 = make_order_result(order_id="order_2", filled_size=0.05, average_price=50100, fees=1.5)
        r = AlgoOrderResult(
            orders=[o1, o2],
            total_filled=0.1,
            average_price=50050.0,
            total_fees=2.5,
            elapsed_seconds=10.0,
        )
        assert len(r.orders) == 2
        assert r.total_filled == 0.1
        assert r.success is True


# ─── TWAPExecutor ────────────────────────────────────────────────────────────
class TestTWAPExecutor:
    @pytest.mark.asyncio
    async def test_execute_basic(self, mock_exchange, event_bus):
        executor = TWAPExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            num_slices=3,
            interval_seconds=0.01,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.3,
        )
        assert result.total_filled > 0
        assert len(result.orders) == 3
        assert result.success is True

    @pytest.mark.asyncio
    async def test_execute_asks_exchange(self, mock_exchange, event_bus):
        executor = TWAPExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            num_slices=2,
            interval_seconds=0.01,
        )
        await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.2,
        )
        assert mock_exchange.create_order.call_count == 2

    @pytest.mark.asyncio
    async def test_execute_price_limit_blocks_buy(self, mock_exchange, event_bus):
        """TWAP skips slices when price exceeds limit."""
        mock_exchange.fetch_ticker = AsyncMock(return_value=MagicMock(last=60000.0, volume=1000.0))
        executor = TWAPExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            num_slices=2,
            interval_seconds=0.01,
            max_slippage_pct=1.0,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.2,
            price_limit=50000.0,
        )
        # Price 60000 > limit 50000 * 1.01 = 50500, so slices are skipped
        assert result.total_filled == 0.0

    @pytest.mark.asyncio
    async def test_execute_reduce_only(self, mock_exchange, event_bus):
        executor = TWAPExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            num_slices=1,
            interval_seconds=0.01,
        )
        await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.SELL,
            total_size=0.1,
            reduce_only=True,
        )
        call_args = mock_exchange.create_order.call_args[0][0]
        assert call_args.reduce_only is True

    @pytest.mark.asyncio
    async def test_execute_handles_exchange_error(self, mock_exchange, event_bus):
        call_count = 0

        async def flaky_create_order(request):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise RuntimeError("exchange error")
            return make_order_result(order_id=f"order_{call_count}")

        mock_exchange.create_order = AsyncMock(side_effect=flaky_create_order)
        executor = TWAPExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            num_slices=3,
            interval_seconds=0.01,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.3,
        )
        # Only 2 of 3 slices succeeded
        assert len(result.orders) == 2
        assert result.success is True


# ─── VWAPExecutor ────────────────────────────────────────────────────────────
class TestVWAPExecutor:
    @pytest.mark.asyncio
    async def test_execute_fallback_to_twap(self, mock_exchange, event_bus):
        """When no volume data, VWAP falls back to TWAP (equal slices)."""
        mock_exchange.fetch_ohlcv = AsyncMock(return_value=None)
        mock_exchange.fetch_ticker = AsyncMock(return_value=MagicMock(last=50000.0, volume=1000.0))
        executor = VWAPExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            num_slices=3,
            interval_seconds=0.01,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.3,
        )
        assert result.total_filled > 0
        assert len(result.orders) == 3

    @pytest.mark.asyncio
    async def test_execute_with_volume_profile(self, mock_exchange, event_bus):
        """VWAP uses volume profile when available."""
        import pandas as pd

        mock_exchange.fetch_ohlcv = AsyncMock(
            return_value=pd.DataFrame({"volume": [100, 200, 300]})
        )
        mock_exchange.fetch_ticker = AsyncMock(return_value=MagicMock(last=50000.0, volume=1000.0))
        executor = VWAPExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            num_slices=3,
            interval_seconds=0.01,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.3,
        )
        assert result.total_filled > 0
        assert len(result.orders) == 3

    @pytest.mark.asyncio
    async def test_execute_reduce_only(self, mock_exchange, event_bus):
        mock_exchange.fetch_ohlcv = AsyncMock(return_value=None)
        mock_exchange.fetch_ticker = AsyncMock(return_value=MagicMock(last=50000.0, volume=1000.0))
        executor = VWAPExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            num_slices=1,
            interval_seconds=0.01,
        )
        await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.SELL,
            total_size=0.1,
            reduce_only=True,
        )
        call_args = mock_exchange.create_order.call_args[0][0]
        assert call_args.reduce_only is True


# ─── IcebergExecutor ─────────────────────────────────────────────────────────
class TestIcebergExecutor:
    @pytest.mark.asyncio
    async def test_execute_basic(self, mock_exchange, event_bus):
        """Iceberg places visible portion and replenishes."""
        executor = IcebergExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            visible_size=0.05,
            price_offset_pct=0.1,
            refresh_seconds=0.01,
            max_attempts=10,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.15,
        )
        assert result.total_filled > 0
        assert result.success is True
        assert mock_exchange.create_order.call_count >= 1

    @pytest.mark.asyncio
    async def test_execute_visible_pct(self, mock_exchange, event_bus):
        """Iceberg calculates visible size from percentage when visible_size=0."""
        executor = IcebergExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            visible_size=0.0,
            visible_pct=10.0,
            price_offset_pct=0.1,
            refresh_seconds=0.01,
            max_attempts=10,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.1,
        )
        assert result.total_filled > 0

    @pytest.mark.asyncio
    async def test_execute_price_limit_blocks(self, mock_exchange, event_bus):
        """Iceberg stops when price exceeds limit."""
        mock_exchange.fetch_ticker = AsyncMock(return_value=MagicMock(last=60000.0))
        executor = IcebergExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            visible_size=0.05,
            price_offset_pct=0.1,
            refresh_seconds=0.01,
            max_attempts=5,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.BUY,
            total_size=0.1,
            price_limit=50000.0,
        )
        assert result.total_filled == 0.0

    @pytest.mark.asyncio
    async def test_execute_sell_side(self, mock_exchange, event_bus):
        executor = IcebergExecutor(
            exchange=mock_exchange,
            event_bus=event_bus,
            visible_size=0.05,
            price_offset_pct=0.1,
            refresh_seconds=0.01,
            max_attempts=10,
        )
        result = await executor.execute(
            symbol="BTC/USDT",
            side=OrderSide.SELL,
            total_size=0.1,
        )
        assert result.total_filled > 0


# ─── ExecutionPipeline ───────────────────────────────────────────────────────
class TestExecutionPipeline:
    @pytest.mark.asyncio
    async def test_wire_subscribes_to_events(self, event_bus):
        pipeline = ExecutionPipeline(
            event_bus=event_bus,
            exchange=AsyncMock(),
            risk_manager=MagicMock(),
            position_manager=MagicMock(),
        )
        pipeline.wire()
        assert len(event_bus._handlers[EventType.SIGNAL]) > 0
        assert len(event_bus._handlers[EventType.ORDER_FILLED]) > 0

    @pytest.mark.asyncio
    async def test_get_stats(self, event_bus):
        pipeline = ExecutionPipeline(
            event_bus=event_bus,
            exchange=AsyncMock(),
            risk_manager=MagicMock(),
            position_manager=MagicMock(),
        )
        stats = pipeline.get_stats()
        assert "executed" in stats
        assert "blocked" in stats
        assert "pending_signals" in stats
        assert stats["executed"] == 0
        assert stats["blocked"] == 0

    @pytest.mark.asyncio
    async def test_on_signal_risk_check_pass(self, event_bus, risk_manager, order_manager):
        exchange = AsyncMock()
        exchange.fetch_balance = AsyncMock(
            return_value={"free": 10000.0, "used": 0.0, "total": 10000.0}
        )
        exchange.fetch_ticker = AsyncMock(return_value=MagicMock(last=50000.0))

        pipeline = ExecutionPipeline(
            event_bus=event_bus,
            exchange=exchange,
            risk_manager=risk_manager,
            order_manager=order_manager,
        )
        pipeline.wire()

        event = Event(
            type=EventType.SIGNAL,
            data={
                "symbol": "BTC/USDT",
                "signal": {
                    "direction": "BUY",
                    "confidence": 85,
                    "reason": "test signal",
                    "strategy": "test_strat",
                    "metadata": {},
                },
            },
            source="test",
        )
        await event_bus.publish(event)

        stats = pipeline.get_stats()
        assert stats["executed"] == 1
        assert stats["blocked"] == 0

    @pytest.mark.asyncio
    async def test_on_signal_risk_check_fail(self, event_bus, order_manager):
        risk = MagicMock()
        risk.check_signal.return_value = (False, "max positions reached")

        pipeline = ExecutionPipeline(
            event_bus=event_bus,
            exchange=AsyncMock(),
            risk_manager=risk,
            order_manager=order_manager,
        )
        pipeline.wire()

        event = Event(
            type=EventType.SIGNAL,
            data={
                "symbol": "BTC/USDT",
                "signal": {
                    "direction": "BUY",
                    "confidence": 85,
                    "reason": "test",
                    "strategy": "test_strat",
                    "metadata": {},
                },
            },
            source="test",
        )
        await event_bus.publish(event)

        stats = pipeline.get_stats()
        assert stats["blocked"] == 1
        assert stats["executed"] == 0

    @pytest.mark.asyncio
    async def test_on_signal_not_actionable(self, event_bus, risk_manager, order_manager):
        pipeline = ExecutionPipeline(
            event_bus=event_bus,
            exchange=AsyncMock(),
            risk_manager=risk_manager,
            order_manager=order_manager,
        )
        pipeline.wire()

        event = Event(
            type=EventType.SIGNAL,
            data={
                "symbol": "BTC/USDT",
                "signal": {
                    "direction": "HOLD",
                    "confidence": 0,
                    "reason": "no signal",
                    "strategy": "test_strat",
                    "metadata": {},
                },
            },
            source="test",
        )
        await event_bus.publish(event)

        stats = pipeline.get_stats()
        assert stats["executed"] == 0
        assert stats["blocked"] == 0

    @pytest.mark.asyncio
    async def test_on_signal_no_order_manager(self, event_bus, risk_manager):
        pipeline = ExecutionPipeline(
            event_bus=event_bus,
            exchange=AsyncMock(),
            risk_manager=risk_manager,
            order_manager=None,
        )
        pipeline.wire()

        event = Event(
            type=EventType.SIGNAL,
            data={
                "symbol": "BTC/USDT",
                "signal": {
                    "direction": "BUY",
                    "confidence": 85,
                    "reason": "test",
                    "strategy": "test_strat",
                    "metadata": {},
                },
            },
            source="test",
        )
        await event_bus.publish(event)

        stats = pipeline.get_stats()
        assert stats["executed"] == 0

    @pytest.mark.asyncio
    async def test_position_closed_handler(self, event_bus, risk_manager):
        pipeline = ExecutionPipeline(
            event_bus=event_bus,
            exchange=AsyncMock(),
            risk_manager=risk_manager,
        )
        pipeline.wire()

        event = Event(
            type=EventType.POSITION_SL_HIT,
            data={
                "symbol": "BTC/USDT",
                "side": "long",
                "unrealized_pnl": -50.0,
                "realized_pnl": -50.0,
                "close_reason": "stop_loss",
            },
            source="test",
        )
        await event_bus.publish(event)
        risk_manager.on_trade_closed.assert_called_once_with(-50.0)
