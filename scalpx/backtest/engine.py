"""Backtesting engine with historical replay and performance metrics."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd

from scalpx.core.types import OHLCV, OrderSide, Signal

logger = logging.getLogger("scalpx.backtest")


@dataclass
class BacktestTrade:
    symbol: str
    side: OrderSide
    entry_price: float
    exit_price: float = 0.0
    amount: float = 0.0
    entry_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    exit_time: Optional[datetime] = None
    pnl: float = 0.0
    pnl_pct: float = 0.0
    strategy: str = ""
    reason_code: str = ""


@dataclass
class BacktestReport:
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    total_pnl: float = 0.0
    total_return_pct: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    profit_factor: float = 0.0
    expectancy: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    trades: list[BacktestTrade] = field(default_factory=list)
    equity_curve: list[float] = field(default_factory=list)


class BacktestEngine:
    """Historical backtesting engine."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.initial_capital = config.get("initial_capital", 10000.0)
        self.commission_pct = config.get("commission_percent", 0.06)
        self.slippage_pct = config.get("slippage_percent", 0.01)

    async def run(
        self,
        strategy: Any,
        data: dict[str, pd.DataFrame],
        symbols: list[str],
    ) -> BacktestReport:
        """Run a backtest on historical data."""
        capital = self.initial_capital
        peak_capital = capital
        trades: list[BacktestTrade] = []
        equity_curve = [capital]
        active_trade: Optional[BacktestTrade] = None

        # Get the longest DataFrame to iterate
        primary_symbol = symbols[0]
        df = data.get(primary_symbol)
        if df is None or len(df) < 50:
            logger.error("Insufficient data for backtest")
            return BacktestReport()

        for i in range(50, len(df)):
            # Create a windowed DataFrame
            window = df.iloc[:i + 1].copy()
            current_price = df["close"].iloc[i]
            current_time = df["timestamp"].iloc[i] if "timestamp" in df.columns else datetime.now(timezone.utc)

            # Check for exit signal if we have an active position
            if active_trade:
                # Check PnL-based exits
                if active_trade.side == OrderSide.BUY:
                    pnl_pct = ((current_price - active_trade.entry_price) / active_trade.entry_price) * 100
                else:
                    pnl_pct = ((active_trade.entry_price - current_price) / active_trade.entry_price) * 100

                sell_signal = await strategy.should_sell(primary_symbol, window)
                buy_signal = await strategy.should_buy(primary_symbol, window)

                should_exit = False
                if active_trade.side == OrderSide.BUY and sell_signal:
                    should_exit = True
                elif active_trade.side == OrderSide.SELL and buy_signal:
                    should_exit = True

                if should_exit:
                    # Apply slippage
                    slippage = current_price * (self.slippage_pct / 100)
                    if active_trade.side == OrderSide.BUY:
                        exit_price = current_price - slippage
                        pnl = (exit_price - active_trade.entry_price) * active_trade.amount
                    else:
                        exit_price = current_price + slippage
                        pnl = (active_trade.entry_price - exit_price) * active_trade.amount

                    # Commission
                    commission = active_trade.amount * current_price * (self.commission_pct / 100) * 2
                    pnl -= commission

                    active_trade.exit_price = exit_price
                    active_trade.exit_time = current_time
                    active_trade.pnl = pnl
                    active_trade.pnl_pct = pnl_pct

                    capital += pnl
                    trades.append(active_trade)
                    active_trade = None

                    equity_curve.append(capital)
                    if capital > peak_capital:
                        peak_capital = capital

            # Check for entry signal
            if active_trade is None:
                buy_signal = await strategy.should_buy(primary_symbol, window)
                if buy_signal:
                    slippage = current_price * (self.slippage_pct / 100)
                    entry_price = current_price + slippage
                    amount = (capital * 0.95) / entry_price  # Use 95% of capital
                    active_trade = BacktestTrade(
                        symbol=primary_symbol,
                        side=OrderSide.BUY,
                        entry_price=entry_price,
                        amount=amount,
                        entry_time=current_time,
                        strategy=strategy.name,
                        reason_code=buy_signal.reason_code,
                    )

                sell_signal = await strategy.should_sell(primary_symbol, window)
                if sell_signal and active_trade is None:
                    slippage = current_price * (self.slippage_pct / 100)
                    entry_price = current_price - slippage
                    amount = (capital * 0.95) / entry_price
                    active_trade = BacktestTrade(
                        symbol=primary_symbol,
                        side=OrderSide.SELL,
                        entry_price=entry_price,
                        amount=amount,
                        entry_time=current_time,
                        strategy=strategy.name,
                        reason_code=sell_signal.reason_code,
                    )

        # Close any remaining position
        if active_trade:
            final_price = df["close"].iloc[-1]
            if active_trade.side == OrderSide.BUY:
                pnl = (final_price - active_trade.entry_price) * active_trade.amount
            else:
                pnl = (active_trade.entry_price - final_price) * active_trade.amount
            active_trade.exit_price = final_price
            active_trade.pnl = pnl
            capital += pnl
            trades.append(active_trade)
            equity_curve.append(capital)

        return self._generate_report(trades, equity_curve, capital)

    def _generate_report(
        self,
        trades: list[BacktestTrade],
        equity_curve: list[float],
        final_capital: float,
    ) -> BacktestReport:
        """Generate performance report from trade history."""
        report = BacktestReport()
        report.trades = trades
        report.equity_curve = equity_curve
        report.total_trades = len(trades)

        if not trades:
            return report

        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl <= 0]

        report.winning_trades = len(wins)
        report.losing_trades = len(losses)
        report.win_rate = len(wins) / len(trades) * 100
        report.total_pnl = sum(t.pnl for t in trades)
        report.total_return_pct = ((final_capital - self.initial_capital) / self.initial_capital) * 100

        report.avg_win = sum(t.pnl for t in wins) / len(wins) if wins else 0
        report.avg_loss = sum(t.pnl for t in losses) / len(losses) if losses else 0

        total_win = sum(t.pnl for t in wins)
        total_loss = abs(sum(t.pnl for t in losses))
        report.profit_factor = total_win / total_loss if total_loss > 0 else float("inf")

        report.expectancy = (
            (report.win_rate / 100 * report.avg_win) +
            ((1 - report.win_rate / 100) * report.avg_loss)
        )

        # Max drawdown
        peak = equity_curve[0]
        max_dd = 0
        for eq in equity_curve:
            if eq > peak:
                peak = eq
            dd = peak - eq
            if dd > max_dd:
                max_dd = dd
        report.max_drawdown = max_dd
        report.max_drawdown_pct = (max_dd / peak * 100) if peak > 0 else 0

        # Sharpe ratio (simplified, annualized assuming daily returns)
        if len(equity_curve) > 1:
            returns = pd.Series(equity_curve).pct_change().dropna()
            if returns.std() > 0:
                report.sharpe_ratio = (returns.mean() / returns.std()) * (252 ** 0.5)
                downside = returns[returns < 0]
                if len(downside) > 0 and downside.std() > 0:
                    report.sortino_ratio = (returns.mean() / downside.std()) * (252 ** 0.5)

        # Consecutive wins/losses
        streak = 0
        max_win_streak = 0
        max_loss_streak = 0
        for t in trades:
            if t.pnl > 0:
                if streak > 0:
                    streak += 1
                else:
                    streak = 1
                max_win_streak = max(max_win_streak, streak)
            else:
                if streak < 0:
                    streak -= 1
                else:
                    streak = -1
                max_loss_streak = max(max_loss_streak, abs(streak))

        report.max_consecutive_wins = max_win_streak
        report.max_consecutive_losses = max_loss_streak

        return report