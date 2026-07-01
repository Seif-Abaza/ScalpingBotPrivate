"""Tests for risk management."""
import pytest
from scalpx.risk import RiskManager

class TestRisk:
    def test_can_open(self, risk_config):
        assert RiskManager(risk_config).can_open({"balance":10000,"daily_pnl":0,"peak_balance":10000,"open_positions":[]})
    def test_daily_loss(self, risk_config):
        assert not RiskManager(risk_config).can_open({"balance":10000,"daily_pnl":-350,"peak_balance":10000,"open_positions":[]})
    def test_drawdown(self, risk_config):
        assert not RiskManager(risk_config).can_open({"balance":8500,"daily_pnl":-1500,"peak_balance":10000,"open_positions":[]})
    def test_max_pos(self, risk_config):
        assert not RiskManager(risk_config).can_open({"balance":10000,"daily_pnl":0,"peak_balance":10000,"open_positions":[{"id":i} for i in range(5)]})
    def test_zero_bal(self, risk_config):
        assert not RiskManager(risk_config).can_open({"balance":0,"daily_pnl":0,"peak_balance":0,"open_positions":[]})
    def test_size(self, risk_config):
        assert abs(RiskManager(risk_config).position_size(10000,100,98) - 50.0) < 0.01
    def test_size_zero(self, risk_config):
        assert RiskManager(risk_config).position_size(10000,100,100) == 0
    def test_sl_buy(self, risk_config): assert RiskManager(risk_config).calc_stop_loss(100,2,"buy") == 97.0
    def test_sl_sell(self, risk_config): assert RiskManager(risk_config).calc_stop_loss(100,2,"sell") == 103.0
    def test_tp_buy(self, risk_config): assert abs(RiskManager(risk_config).calc_take_profit(100,97,"buy") - 106) < 0.01
    def test_tp_sell(self, risk_config): assert abs(RiskManager(risk_config).calc_take_profit(100,103,"sell") - 94) < 0.01
    def test_trailing_buy(self, risk_config):
        assert RiskManager(risk_config).update_trailing_stop({"side":"buy","stop_loss":95},110) > 95
    def test_trailing_sell(self, risk_config):
        assert RiskManager(risk_config).update_trailing_stop({"side":"sell","stop_loss":105},90) < 105
    def test_trailing_no_lower(self, risk_config):
        assert RiskManager(risk_config).update_trailing_stop({"side":"buy","stop_loss":99},98) == 99
    def test_trailing_off(self, risk_config):
        risk_config["use_trailing_stop"] = False
        assert RiskManager(risk_config).update_trailing_stop({"side":"buy","stop_loss":95},110) == 95
