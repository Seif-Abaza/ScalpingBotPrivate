from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest

from scalpx.position.models import Position, PositionStatus, TakeProfitLevel


class TestPositionModel:
    def test_basic_fields(self):
        pos = Position(
            id="pos_1",
            symbol="BTC/USDT",
            side="long",
            entry_price=50000.0,
            size=0.1,
        )
        assert pos.id == "pos_1"
        assert pos.symbol == "BTC/USDT"
        assert pos.side == "long"
        assert pos.entry_price == 50000.0
        assert pos.size == 0.1

    def test_is_open(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=100, size=1)
        assert pos.is_open is True

    def test_is_long(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=100, size=1)
        assert pos.is_long is True
        assert pos.is_short is False

    def test_is_short(self):
        pos = Position(id="1", symbol="X", side="short", entry_price=100, size=1)
        assert pos.is_short is True
        assert pos.is_long is False

    def test_update_price_long_pnl(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=100, size=1)
        pos.update_price(110)
        assert pos.current_price == 110
        assert pos.unrealized_pnl == pytest.approx(10.0)

    def test_update_price_short_pnl(self):
        pos = Position(id="1", symbol="X", side="short", entry_price=100, size=1)
        pos.update_price(90)
        assert pos.current_price == 90
        assert pos.unrealized_pnl == pytest.approx(10.0)

    def test_update_price_long_loss(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=100, size=1)
        pos.update_price(90)
        assert pos.unrealized_pnl == pytest.approx(-10.0)

    def test_pnl_pct(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=100, size=1)
        pos.update_price(110)
        assert pos.pnl_pct == pytest.approx(10.0)

    def test_notional_value(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=50000, size=0.5)
        pos.update_price(50000)
        assert pos.notional_value == pytest.approx(25000.0)

    def test_to_dict(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=100, size=1)
        d = pos.to_dict()
        assert d["id"] == "1"
        assert d["symbol"] == "X"
        assert d["side"] == "long"
        assert d["entry_price"] == 100

    def test_duration_seconds(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=100, size=1)
        pos.opened_at = time.time() - 60
        assert pos.duration_seconds >= 59
        assert pos.duration_seconds <= 61

    def test_default_fields(self):
        pos = Position(id="1", symbol="X", side="long", entry_price=100, size=1)
        assert pos.stop_loss == 0.0
        assert pos.take_profit == 0.0
        assert pos.trailing_stop is None
        assert pos.tp_levels == []
        assert pos.scale_entries == []
        assert pos.breakeven_activated is False
        assert pos.realized_pnl == 0.0
        assert pos.remaining_size == 1.0


class TestPositionStatus:
    def test_values(self):
        assert "open" in [s.value for s in PositionStatus]
        assert "closed" in [s.value for s in PositionStatus]
        assert "partially_closed" in [s.value for s in PositionStatus]


class TestTakeProfitLevel:
    def test_basic_fields(self):
        tp = TakeProfitLevel(pct=0.5, target_atr=2.0, price=60000.0, filled=False)
        assert tp.price == 60000.0
        assert tp.pct == 0.5
        assert tp.filled is False

    def test_triggered(self):
        tp = TakeProfitLevel(pct=1.0, target_atr=3.0, price=60000.0, filled=True)
        assert tp.filled is True
