"""Tests for backtest metrics: Trade dataclass and PerformanceMetrics."""

from __future__ import annotations

import numpy as np
import pytest

from scalpx.backtest.metrics import PerformanceMetrics, Trade


# ---------------------------------------------------------------------------
# Trade dataclass
# ---------------------------------------------------------------------------


class TestTrade:
    def test_long_pnl(self):
        t = Trade(entry_price=100, exit_price=110, size=1.0, side="long", fees=1.0)
        assert t.pnl == pytest.approx(9.0)

    def test_short_pnl(self):
        t = Trade(entry_price=110, exit_price=100, size=1.0, side="short", fees=0.5)
        assert t.pnl == pytest.approx(9.5)

    def test_long_pnl_pct(self):
        t = Trade(entry_price=100, exit_price=120, size=1.0, side="long")
        assert t.pnl_pct == pytest.approx(20.0)

    def test_short_pnl_pct(self):
        t = Trade(entry_price=100, exit_price=80, size=1.0, side="short")
        assert t.pnl_pct == pytest.approx(20.0)

    def test_is_win(self):
        t = Trade(entry_price=100, exit_price=110, size=1.0, side="long")
        assert t.is_win is True

    def test_is_loss(self):
        t = Trade(entry_price=100, exit_price=90, size=1.0, side="long")
        assert t.is_win is False

    def test_duration(self):
        t = Trade(
            entry_price=100, exit_price=110, size=1.0, side="long", entry_time=1.0, exit_time=5.0
        )
        assert t.duration == pytest.approx(4.0)

    def test_pnl_pct_zero_entry(self):
        t = Trade(entry_price=0, exit_price=10, size=1.0, side="long")
        assert t.pnl_pct == 0.0


# ---------------------------------------------------------------------------
# PerformanceMetrics.calculate_all
# ---------------------------------------------------------------------------


class TestCalculateAll:
    def test_with_trades(self):
        trades = [
            Trade(entry_price=100, exit_price=110, size=1.0, side="long", fees=0.5),
            Trade(entry_price=110, exit_price=105, size=1.0, side="long", fees=0.5),
            Trade(entry_price=105, exit_price=120, size=1.0, side="long", fees=0.5),
        ]
        result = PerformanceMetrics.calculate_all(trades=trades, initial_balance=1000)
        assert result["total_trades"] == 3
        assert result["win_count"] == 2
        assert result["loss_count"] == 1
        assert result["total_pnl"] == pytest.approx(18.5)
        assert result["win_rate"] == pytest.approx(0.6667, abs=0.001)

    def test_with_pnls(self):
        pnls = [10.0, -5.0, 20.0, -3.0, 15.0]
        result = PerformanceMetrics.calculate_all(pnls=pnls, initial_balance=1000)
        assert result["total_trades"] == 5
        assert result["win_count"] == 3
        assert result["loss_count"] == 2
        assert result["total_pnl"] == pytest.approx(37.0)
        assert 0 < result["win_rate"] <= 1.0

    def test_no_data_returns_error(self):
        result = PerformanceMetrics.calculate_all()
        assert "error" in result

    def test_all_wins(self):
        pnls = [10.0, 20.0, 30.0]
        result = PerformanceMetrics.calculate_all(pnls=pnls)
        assert result["win_rate"] == 1.0
        assert result["profit_factor"] == float("inf")

    def test_all_losses(self):
        pnls = [-10.0, -20.0, -30.0]
        result = PerformanceMetrics.calculate_all(pnls=pnls)
        assert result["win_rate"] == 0.0
        assert result["profit_factor"] == 0.0

    def test_single_trade(self):
        pnls = [5.0]
        result = PerformanceMetrics.calculate_all(pnls=pnls)
        assert result["total_trades"] == 1
        assert result["total_pnl"] == pytest.approx(5.0)

    def test_keys_present(self):
        result = PerformanceMetrics.calculate_all(pnls=[1.0, -0.5, 2.0])
        expected_keys = {
            "total_trades",
            "win_count",
            "loss_count",
            "win_rate",
            "total_pnl",
            "total_return_pct",
            "average_pnl",
            "avg_win",
            "avg_loss",
            "risk_reward_ratio",
            "profit_factor",
            "expectancy",
            "max_drawdown",
            "max_drawdown_pct",
            "sharpe_ratio",
            "sortino_ratio",
            "calmar_ratio",
            "max_consecutive_wins",
            "max_consecutive_losses",
            "avg_trade_duration",
            "initial_balance",
            "final_balance",
            "gross_profit",
            "gross_loss",
            "total_fees",
        }
        assert expected_keys.issubset(result.keys())

    def test_consecutive_wins(self):
        pnls = [1.0, 2.0, 3.0, -1.0, 1.0]
        result = PerformanceMetrics.calculate_all(pnls=pnls)
        assert result["max_consecutive_wins"] == 3
        assert result["max_consecutive_losses"] == 1

    def test_initial_final_balance(self):
        pnls = [10.0, -5.0]
        result = PerformanceMetrics.calculate_all(pnls=pnls, initial_balance=500)
        assert result["initial_balance"] == 500
        assert result["final_balance"] == pytest.approx(505.0)


# ---------------------------------------------------------------------------
# Private helper methods (direct access for edge-case coverage)
# ---------------------------------------------------------------------------


class TestPrivateMetrics:
    def test_sharpe_short_array(self):
        assert PerformanceMetrics._sharpe_ratio(np.array([0.01]), 0.0, 365) == 0.0

    def test_sharpe_zero_std(self):
        assert PerformanceMetrics._sharpe_ratio(np.array([0.01, 0.01, 0.01]), 0.0, 365) == 0.0

    def test_sortino_short_array(self):
        assert PerformanceMetrics._sortino_ratio(np.array([0.01]), 0.0, 365) == 0.0

    def test_sortino_no_downside(self):
        r = PerformanceMetrics._sortino_ratio(np.array([0.01, 0.02, 0.03]), 0.0, 365)
        assert r == float("inf")

    def test_max_drawdown_empty(self):
        assert PerformanceMetrics._max_drawdown(np.array([]), 100) == (0.0, 0.0)

    def test_max_drawdown_no_drawdown(self):
        eq = np.array([100, 110, 120, 130])
        dd, dd_pct = PerformanceMetrics._max_drawdown(eq, 100)
        assert dd == 0.0

    def test_max_drawdown_with_drawdown(self):
        eq = np.array([100, 110, 90, 95])
        dd, dd_pct = PerformanceMetrics._max_drawdown(eq, 100)
        assert dd == pytest.approx(20.0)
        assert dd_pct > 0

    def test_calmar_no_drawdown(self):
        r = PerformanceMetrics._calmar_ratio(0.1, 0.0)
        assert r == float("inf")

    def test_calmar_zero_return(self):
        r = PerformanceMetrics._calmar_ratio(0.0, 0.1)
        assert r == 0.0

    def test_calmar_normal(self):
        r = PerformanceMetrics._calmar_ratio(0.2, 0.1)
        assert r == pytest.approx(2.0)

    def test_consecutive_empty(self):
        assert PerformanceMetrics._consecutive(np.array([])) == (0, 0)

    def test_consecutive_mixed(self):
        arr = np.array([1.0, 1.0, -1.0, -1.0, -1.0, 1.0])
        w, l = PerformanceMetrics._consecutive(arr)
        assert w == 2
        assert l == 3


# ---------------------------------------------------------------------------
# format_report
# ---------------------------------------------------------------------------


class TestFormatReport:
    def test_returns_string(self):
        result = PerformanceMetrics.calculate_all(pnls=[10.0, -5.0, 20.0])
        report = PerformanceMetrics.format_report(result)
        assert isinstance(report, str)

    def test_contains_keywords(self):
        result = PerformanceMetrics.calculate_all(pnls=[10.0, -5.0, 20.0])
        report = PerformanceMetrics.format_report(result)
        assert "PERFORMANCE REPORT" in report
        assert "Total Trades" in report
        assert "Win Rate" in report
        assert "Sharpe Ratio" in report
        assert "Max Drawdown" in report
