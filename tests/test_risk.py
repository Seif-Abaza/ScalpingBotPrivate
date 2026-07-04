"""Tests for the risk manager."""

from __future__ import annotations

import pytest
from scalpx.risk.manager import RiskManager


class TestRiskManager:
    def test_can_open_within_limits(self, risk_config):
        rm = RiskManager(risk_config)
        state = {
            "balance": 10000.0,
            "daily_pnl": 0.0,
            "peak_balance": 10000.0,
            "open_positions": [],
        }
        assert rm.can_open(state) is True

    def test_can_open_blocked_by_max_positions(self, risk_config):
        rm = RiskManager(risk_config)
        state = {
            "balance": 10000.0,
            "daily_pnl": 0.0,
            "peak_balance": 10000.0,
            "open_positions": [{}] * 5,
        }
        assert rm.can_open(state) is False

    def test_can_open_blocked_by_daily_loss(self, risk_config):
        rm = RiskManager(risk_config)
        state = {
            "balance": 10000.0,
            "daily_pnl": -350.0,  # > 3% of 10000
            "peak_balance": 10000.0,
            "open_positions": [],
        }
        assert rm.can_open(state) is False

    def test_can_open_blocked_by_drawdown(self, risk_config):
        rm = RiskManager(risk_config)
        state = {
            "balance": 8500.0,
            "daily_pnl": 0.0,
            "peak_balance": 10000.0,  # 15% drawdown > 10% limit
            "open_positions": [],
        }
        assert rm.can_open(state) is False

    def test_can_open_blocked_by_zero_balance(self, risk_config):
        rm = RiskManager(risk_config)
        state = {
            "balance": 0.0,
            "daily_pnl": 0.0,
            "peak_balance": 10000.0,
            "open_positions": [],
        }
        assert rm.can_open(state) is False

    def test_position_size(self, risk_config):
        rm = RiskManager(risk_config)
        size = rm.position_size(10000, 50000, 49500)
        assert size > 0

    def test_position_size_zero_on_bad_input(self, risk_config):
        rm = RiskManager(risk_config)
        assert rm.position_size(10000, 0, 49500) == 0
        assert rm.position_size(10000, 50000, 0) == 0

    def test_stop_loss_buy(self, risk_config):
        rm = RiskManager(risk_config)
        sl = rm.calc_stop_loss(100.0, 2.0, "buy")
        assert sl < 100.0
        assert sl == 100.0 - 2.0 * 1.5

    def test_stop_loss_sell(self, risk_config):
        rm = RiskManager(risk_config)
        sl = rm.calc_stop_loss(100.0, 2.0, "sell")
        assert sl > 100.0

    def test_take_profit_buy(self, risk_config):
        rm = RiskManager(risk_config)
        tp = rm.calc_take_profit(100.0, 97.0, "buy")
        assert tp > 100.0

    def test_take_profit_sell(self, risk_config):
        rm = RiskManager(risk_config)
        tp = rm.calc_take_profit(100.0, 103.0, "sell")
        assert tp < 100.0

    def test_trailing_stop_buy(self, risk_config):
        rm = RiskManager(risk_config)
        pos = {"side": "buy", "stop_loss": 95.0, "entry_price": 100.0}
        new_sl = rm.update_trailing_stop(pos, 105.0)
        assert new_sl > 95.0

    def test_trailing_stop_sell(self, risk_config):
        rm = RiskManager(risk_config)
        pos = {"side": "sell", "stop_loss": 105.0, "entry_price": 100.0}
        new_sl = rm.update_trailing_stop(pos, 95.0)
        assert new_sl < 105.0

    def test_trailing_stop_disabled(self, risk_config):
        risk_config["use_trailing_stop"] = False
        rm = RiskManager(risk_config)
        pos = {"side": "buy", "stop_loss": 95.0, "entry_price": 100.0}
        new_sl = rm.update_trailing_stop(pos, 105.0)
        assert new_sl == 95.0
