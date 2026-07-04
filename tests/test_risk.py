"""Tests for risk management."""

import pytest
from scalpx.risk.manager import RiskManager
from scalpx.core.events import EventBus
from scalpx.core.types import OrderRequest, OrderSide, OrderType


@pytest.fixture
def risk_manager():
    config = {
        "max_daily_loss_percent": 5.0,
        "max_position_size_usdt": 1000.0,
        "max_leverage": 10,
        "max_open_positions": 5,
        "cooldown_seconds": 0,  # Disable for testing
        "circuit_breaker": {
            "enabled": True,
            "max_consecutive_losses": 3,
            "cooldown_minutes": 1,
        },
    }
    return RiskManager(config, EventBus())


@pytest.mark.asyncio
async def test_can_trade_default(risk_manager):
    can, reason = await risk_manager.can_trade("BTCUSDT")
    assert can is True
    assert reason == "OK"


@pytest.mark.asyncio
async def test_kill_switch(risk_manager):
    await risk_manager.activate_kill_switch()
    can, reason = await risk_manager.can_trade("BTCUSDT")
    assert can is False
    assert "Kill switch" in reason

    risk_manager.deactivate_kill_switch()
    can, reason = await risk_manager.can_trade("BTCUSDT")
    assert can is True


@pytest.mark.asyncio
async def test_order_size_check(risk_manager):
    request = OrderRequest(
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        amount=1.0,
        price=100000.0,  # $100k > max $1k
    )
    allowed, reason = await risk_manager.check_order(request)
    assert allowed is False
    assert "exceeds max" in reason


@pytest.mark.asyncio
async def test_order_within_limits(risk_manager):
    request = OrderRequest(
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        amount=0.001,
        price=50000.0,  # $50 < max $1k
    )
    allowed, reason = await risk_manager.check_order(request)
    assert allowed is True


def test_consecutive_losses(risk_manager):
    risk_manager.record_trade_result(-100)
    risk_manager.record_trade_result(-50)
    risk_manager.record_trade_result(-30)
    assert risk_manager._consecutive_losses == 3


def test_consecutive_losses_reset(risk_manager):
    risk_manager.record_trade_result(-100)
    risk_manager.record_trade_result(50)  # Win resets
    assert risk_manager._consecutive_losses == 0