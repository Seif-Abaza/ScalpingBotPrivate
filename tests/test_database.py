from __future__ import annotations

import pytest
from datetime import date, datetime
from unittest.mock import MagicMock, patch
from scalpx.database.models import (
    Trade,
    Position,
    Order,
    Signal,
    DailyPnl,
    BotState,
    BacktestResult,
)


class TestTradeModel:
    def test_basic_fields(self):
        t = Trade(
            exchange="bybit",
            symbol="BTC/USDT",
            side="buy",
            entry_price=50000.0,
            exit_price=51000.0,
            size=0.1,
            pnl=100.0,
            fees=5.0,
            strategy="ema_cross",
        )
        assert t.symbol == "BTC/USDT"
        assert t.side == "buy"
        assert t.pnl == 100.0
        assert t.fees == 5.0
        assert t.exchange == "bybit"

    def test_to_dict(self):
        t = Trade(
            exchange="bybit",
            symbol="ETH/USDT",
            side="sell",
            entry_price=2000.0,
            exit_price=1900.0,
            size=1.0,
            pnl=100.0,
            fees=2.0,
            strategy="rsi",
        )
        d = t.to_dict()
        assert d["symbol"] == "ETH/USDT"
        assert d["pnl"] == 100.0
        assert isinstance(d, dict)


class TestPositionModel:
    def test_basic_fields(self):
        p = Position(
            trade_id=1,
            exchange="bybit",
            symbol="BTC/USDT",
            side="long",
            entry_price=50000.0,
            size=0.1,
            stop_loss=49000.0,
            take_profit=52000.0,
        )
        assert p.symbol == "BTC/USDT"
        assert p.side == "long"
        assert p.stop_loss == 49000.0

    def test_to_dict(self):
        p = Position(
            trade_id=1,
            exchange="bybit",
            symbol="X",
            side="long",
            entry_price=100,
            size=1,
            stop_loss=90,
            take_profit=120,
        )
        d = p.to_dict()
        assert d["symbol"] == "X"
        assert d["side"] == "long"


class TestOrderModel:
    def test_basic_fields(self):
        o = Order(
            exchange="bybit",
            order_id="order_123",
            symbol="BTC/USDT",
            side="buy",
            order_type="market",
            amount=0.1,
            price=50000.0,
            status="filled",
            filled=0.1,
            fee=2.5,
        )
        assert o.order_id == "order_123"
        assert o.status == "filled"
        assert o.exchange == "bybit"

    def test_to_dict(self):
        o = Order(
            exchange="bybit",
            order_id="order_456",
            symbol="X",
            side="buy",
            order_type="limit",
            amount=1,
            price=100,
            status="open",
            filled=0,
            fee=0,
        )
        d = o.to_dict()
        assert d["exchange"] == "bybit"
        assert d["status"] == "open"


class TestSignalModel:
    def test_basic_fields(self):
        s = Signal(
            symbol="BTC/USDT",
            strategy="macd",
            direction="long",
            confidence=85,
            reason="bullish divergence",
        )
        assert s.symbol == "BTC/USDT"
        assert s.direction == "long"
        assert s.confidence == 85

    def test_to_dict(self):
        s = Signal(
            symbol="X",
            strategy="rsi",
            direction="short",
            confidence=60,
            reason="overbought",
        )
        d = s.to_dict()
        assert d["strategy"] == "rsi"
        assert d["confidence"] == 60


class TestDailyPnlModel:
    def test_basic_fields(self):
        d = DailyPnl(
            date=date(2024, 1, 15),
            starting_balance=10000.0,
            ending_balance=10500.0,
            pnl=500.0,
            total_trades=10,
            wins=6,
            losses=4,
        )
        assert d.pnl == 500.0
        assert d.total_trades == 10

    def test_to_dict(self):
        d = DailyPnl(
            date=date(2024, 1, 15),
            starting_balance=10000.0,
            ending_balance=10500.0,
            pnl=500.0,
            total_trades=10,
            wins=6,
            losses=4,
        )
        result = d.to_dict()
        assert result["date"] == "2024-01-15"
        assert result["pnl"] == 500.0


class TestBotStateModel:
    def test_basic_fields(self):
        bs = BotState(
            key="last_signal",
            value_json="long_btc",
        )
        assert bs.key == "last_signal"
        assert bs.value_json == "long_btc"

    def test_attributes(self):
        bs = BotState(key="running", value_json="true")
        assert bs.key == "running"
        assert bs.value_json == "true"
        assert bs.id is None
        assert bs.updated_at is None


class TestBacktestResultModel:
    def test_basic_fields(self):
        br = BacktestResult(
            pairs_json='["BTC/USDT", "ETH/USDT"]',
            strategies_json='["ema_cross"]',
            timeframe="1h",
            total_pnl=1500.0,
            max_drawdown=200.0,
            sharpe_ratio=1.5,
            win_rate=0.55,
            total_trades=50,
        )
        assert br.pairs_json == '["BTC/USDT", "ETH/USDT"]'
        assert br.total_pnl == 1500.0
        assert br.timeframe == "1h"

    def test_to_dict(self):
        br = BacktestResult(
            pairs_json='["ETH/USDT"]',
            strategies_json='["rsi"]',
            timeframe="15m",
            total_pnl=800.0,
            max_drawdown=150.0,
            sharpe_ratio=1.2,
            win_rate=0.52,
            total_trades=30,
        )
        d = br.to_dict()
        assert d["timeframe"] == "15m"
        assert d["sharpe_ratio"] == 1.2
