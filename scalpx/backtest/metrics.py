"""Performance metrics for backtesting and live trading."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class Trade:
    """A completed trade for metrics calculation."""
    entry_price: float
    exit_price: float
    size: float
    side: str  # "long" or "short"
    entry_time: float = 0.0
    exit_time: float = 0.0
    fees: float = 0.0
    strategy: str = ""

    @property
    def pnl(self) -> float:
        if self.side == "long":
            return (self.exit_price - self.entry_price) * self.size - self.fees
        return (self.entry_price - self.exit_price) * self.size - self.fees

    @property
    def pnl_pct(self) -> float:
        if self.entry_price <= 0:
            return 0.0
        if self.side == "long":
            return (self.exit_price - self.entry_price) / self.entry_price * 100
        return (self.entry_price - self.exit_price) / self.entry_price * 100

    @property
    def is_win(self) -> bool:
        return self.pnl > 0

    @property
    def duration(self) -> float:
        return self.exit_time - self.entry_time


class PerformanceMetrics:
    """Calculate comprehensive trading performance metrics.

    All methods are static and accept either Trade objects or raw PnL arrays.
    """

    @staticmethod
    def calculate_all(
        trades: list[Trade] | None = None,
        pnls: list[float] | None = None,
        initial_balance: float = 1000.0,
        risk_free_rate: float = 0.0,
        periods_per_year: int = 365,
    ) -> dict[str, Any]:
        """Calculate all performance metrics.

        Args:
            trades: List of completed Trade objects
            pnls: Raw PnL values (used if trades not provided)
            initial_balance: Starting balance
            risk_free_rate: Annual risk-free rate for Sharpe/Sortino
            periods_per_year: Number of trading periods per year

        Returns:
            Dict with all metrics
        """
        if trades:
            pnl_list = [t.pnl for t in trades]
            win_count = sum(1 for t in trades if t.is_win)
            total_trades = len(trades)
            avg_win = np.mean([t.pnl for t in trades if t.is_win]) if win_count > 0 else 0.0
            avg_loss = np.mean([t.pnl for t in trades if not t.is_win]) if (total_trades - win_count) > 0 else 0.0
            avg_duration = np.mean([t.duration for t in trades if t.duration > 0]) if trades else 0.0
        elif pnls:
            pnl_list = list(pnls)
            win_count = sum(1 for p in pnl_list if p > 0)
            total_trades = len(pnl_list)
            avg_win = np.mean([p for p in pnl_list if p > 0]) if win_count > 0 else 0.0
            avg_loss = np.mean([p for p in pnl_list if p <= 0]) if (total_trades - win_count) > 0 else 0.0
            avg_duration = 0.0
        else:
            return {"error": "No data provided"}

        pnl_array = np.array(pnl_list)
        cumulative = np.cumsum(pnl_array)
        equity = initial_balance + cumulative

        # Basic stats
        total_pnl = float(np.sum(pnl_array))
        total_return_pct = total_pnl / initial_balance * 100

        # Win rate
        win_rate = win_count / total_trades if total_trades > 0 else 0.0

        # Profit factor
        gross_profit = float(np.sum(pnl_array[pnl_array > 0]))
        gross_loss = float(np.abs(np.sum(pnl_array[pnl_array < 0])))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")

        # Expectancy
        expectancy = float(np.mean(pnl_array)) if total_trades > 0 else 0.0

        # Max drawdown
        max_dd, max_dd_pct = PerformanceMetrics._max_drawdown(equity, initial_balance)

        # Sharpe ratio
        sharpe = PerformanceMetrics._sharpe_ratio(pnl_array, risk_free_rate, periods_per_year)

        # Sortino ratio
        sortino = PerformanceMetrics._sortino_ratio(pnl_array, risk_free_rate, periods_per_year)

        # Calmar ratio
        calmar = PerformanceMetrics._calmar_ratio(total_return_pct / 100, max_dd_pct / 100)

        # Risk/reward
        avg_rr = abs(avg_win / avg_loss) if avg_loss != 0 else float("inf")

        # Consecutive wins/losses
        max_consec_wins, max_consec_losses = PerformanceMetrics._consecutive(pnl_array)

        return {
            "total_trades": total_trades,
            "win_count": win_count,
            "loss_count": total_trades - win_count,
            "win_rate": round(win_rate, 4),
            "total_pnl": round(total_pnl, 2),
            "total_return_pct": round(total_return_pct, 2),
            "average_pnl": round(expectancy, 4),
            "avg_win": round(float(avg_win), 4),
            "avg_loss": round(float(avg_loss), 4),
            "risk_reward_ratio": round(avg_rr, 2),
            "profit_factor": round(profit_factor, 4),
            "expectancy": round(expectancy, 4),
            "max_drawdown": round(max_dd, 2),
            "max_drawdown_pct": round(max_dd_pct, 2),
            "sharpe_ratio": round(sharpe, 4),
            "sortino_ratio": round(sortino, 4),
            "calmar_ratio": round(calmar, 4),
            "max_consecutive_wins": max_consec_wins,
            "max_consecutive_losses": max_consec_losses,
            "avg_trade_duration": round(avg_duration, 2),
            "initial_balance": initial_balance,
            "final_balance": round(float(equity[-1]), 2) if len(equity) > 0 else initial_balance,
            "gross_profit": round(gross_profit, 2),
            "gross_loss": round(gross_loss, 2),
            "total_fees": round(sum(t.fees for t in trades), 2) if trades else 0.0,
        }

    @staticmethod
    def _max_drawdown(equity: np.ndarray, initial: float) -> tuple[float, float]:
        """Calculate maximum drawdown in absolute and percentage terms."""
        if len(equity) == 0:
            return 0.0, 0.0
        peak = np.maximum.accumulate(equity)
        drawdown = peak - equity
        max_dd = float(np.max(drawdown))
        max_dd_pct = max_dd / float(peak[np.argmax(drawdown)]) * 100 if peak[np.argmax(drawdown)] > 0 else 0.0
        return max_dd, max_dd_pct

    @staticmethod
    def _sharpe_ratio(returns: np.ndarray, risk_free: float, periods: int) -> float:
        """Annualized Sharpe ratio."""
        if len(returns) < 2:
            return 0.0
        excess = returns - risk_free / periods
        mean = np.mean(excess)
        std = np.std(excess, ddof=1)
        if std <= 0:
            return 0.0
        return float(mean / std * math.sqrt(periods))

    @staticmethod
    def _sortino_ratio(returns: np.ndarray, risk_free: float, periods: int) -> float:
        """Annualized Sortino ratio (only penalizes downside volatility)."""
        if len(returns) < 2:
            return 0.0
        excess = returns - risk_free / periods
        mean = np.mean(excess)
        downside = returns[returns < 0]
        if len(downside) == 0:
            return float("inf") if mean > 0 else 0.0
        downside_std = np.std(downside, ddof=1)
        if downside_std <= 0:
            return 0.0
        return float(mean / downside_std * math.sqrt(periods))

    @staticmethod
    def _calmar_ratio(total_return: float, max_dd_pct: float) -> float:
        """Calmar ratio: annualized return / max drawdown."""
        if max_dd_pct <= 0:
            return float("inf") if total_return > 0 else 0.0
        return total_return / max_dd_pct

    @staticmethod
    def _consecutive(pnl_array: np.ndarray) -> tuple[int, int]:
        """Calculate max consecutive wins and losses."""
        if len(pnl_array) == 0:
            return 0, 0

        max_wins = 0
        max_losses = 0
        current_wins = 0
        current_losses = 0

        for pnl in pnl_array:
            if pnl > 0:
                current_wins += 1
                current_losses = 0
                max_wins = max(max_wins, current_wins)
            else:
                current_losses += 1
                current_wins = 0
                max_losses = max(max_losses, current_losses)

        return max_wins, max_losses

    @staticmethod
    def format_report(metrics: dict[str, Any]) -> str:
        """Format metrics as a human-readable report."""
        lines = [
            "=" * 50,
            "  PERFORMANCE REPORT",
            "=" * 50,
            f"  Total Trades:     {metrics['total_trades']}",
            f"  Win/Loss:         {metrics['win_count']}/{metrics['loss_count']}",
            f"  Win Rate:         {metrics['win_rate']:.2%}",
            "",
            f"  Total PnL:        ${metrics['total_pnl']:.2f} ({metrics['total_return_pct']:.2f}%)",
            f"  Final Balance:    ${metrics['final_balance']:.2f}",
            "",
            f"  Avg Win:          ${metrics['avg_win']:.4f}",
            f"  Avg Loss:         ${metrics['avg_loss']:.4f}",
            f"  Risk/Reward:      {metrics['risk_reward_ratio']:.2f}",
            f"  Profit Factor:    {metrics['profit_factor']:.4f}",
            f"  Expectancy:       ${metrics['expectancy']:.4f}",
            "",
            f"  Max Drawdown:     ${metrics['max_drawdown']:.2f} ({metrics['max_drawdown_pct']:.2f}%)",
            f"  Sharpe Ratio:     {metrics['sharpe_ratio']:.4f}",
            f"  Sortino Ratio:    {metrics['sortino_ratio']:.4f}",
            f"  Calmar Ratio:     {metrics['calmar_ratio']:.4f}",
            "",
            f"  Max Consec Wins:  {metrics['max_consecutive_wins']}",
            f"  Max Consec Loss:  {metrics['max_consecutive_losses']}",
            f"  Total Fees:       ${metrics['total_fees']:.2f}",
            "=" * 50,
        ]
        return "\n".join(lines)
