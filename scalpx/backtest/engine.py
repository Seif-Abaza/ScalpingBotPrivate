"""Backtest engine — historical replay with walk-forward testing."""

from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np
import pandas as pd

from scalpx.core.events import EventBus
from scalpx.core.types import Direction, OrderSide, OrderType, SignalResult
from scalpx.backtest.metrics import Trade, PerformanceMetrics

log = logging.getLogger("scalpx.backtest")


class BacktestEngine:
    """Backtesting engine with historical replay.

    Features:
    - Candle-by-candle replay
    - Same execution pipeline as live trading
    - Walk-forward testing support
    - Configurable fees and slippage
    - Trade recording and performance metrics
    """

    def __init__(
        self,
        strategies: list[Any] | None = None,
        indicator_engine: Any = None,
        risk_manager: Any = None,
        initial_balance: float = 1000.0,
        fees_pct: float = 0.1,
        slippage_pct: float = 0.05,
        leverage: int = 1,
    ):
        self._strategies = strategies or []
        self._indicator_engine = indicator_engine
        self._risk_manager = risk_manager
        self._initial_balance = initial_balance
        self._fees_pct = fees_pct / 100
        self._slippage_pct = slippage_pct / 100
        self._leverage = leverage

        # State
        self._balance = initial_balance
        self._position: dict[str, Any] | None = None
        self._trades: list[Trade] = []
        self._equity_curve: list[float] = []
        self._signals: list[dict] = []
        self._current_idx = 0

    @property
    def trades(self) -> list[Trade]:
        return list(self._trades)

    @property
    def balance(self) -> float:
        return self._balance

    @property
    def equity_curve(self) -> list[float]:
        return list(self._equity_curve)

    async def run(
        self,
        df: pd.DataFrame,
        symbol: str = "BTC/USDT",
        timeframe: str = "1m",
        warmup_bars: int = 50,
    ) -> dict[str, Any]:
        """Run backtest on historical data.

        Args:
            df: OHLCV DataFrame with columns: open, high, low, close, volume
            symbol: Trading pair symbol
            timeframe: Timeframe string
            warmup_bars: Number of bars to skip for indicator warmup

        Returns:
            Performance metrics dict
        """
        if len(df) < warmup_bars + 10:
            return {"error": "Insufficient data"}

        # Compute indicators
        if self._indicator_engine:
            df = self._indicator_engine.compute(df)

        self._balance = self._initial_balance
        self._position = None
        self._trades = []
        self._equity_curve = []
        self._signals = []

        log.info(
            "Backtest: %s %s %d bars (warmup=%d) balance=%.2f",
            symbol, timeframe, len(df), warmup_bars, self._initial_balance,
        )

        # Replay bars
        for i in range(warmup_bars, len(df)):
            self._current_idx = i
            bar_df = df.iloc[:i + 1].copy()
            current_bar = df.iloc[i]

            close = float(current_bar["close"])
            high = float(current_bar["high"])
            low = float(current_bar["low"])

            # Update equity
            unrealized = 0.0
            if self._position:
                if self._position["side"] == "long":
                    unrealized = (close - self._position["entry"]) * self._position["size"]
                else:
                    unrealized = (self._position["entry"] - close) * self._position["size"]
            self._equity_curve.append(self._balance + unrealized)

            # Check SL/TP on existing position
            if self._position:
                closed = self._check_sl_tp(high, low, close)
                if closed:
                    continue

            # Generate signals from all strategies
            for strategy in self._strategies:
                try:
                    signal = strategy.signal(bar_df, pair=symbol, candle_idx=i)
                    if signal.is_actionable:
                        self._signals.append({
                            "idx": i,
                            "direction": signal.direction.value,
                            "confidence": signal.confidence,
                            "strategy": signal.strategy_name,
                        })
                        await self._execute_signal(signal, close, symbol)
                except Exception as e:
                    log.error("Strategy %s error at bar %d: %s", strategy.name, i, e)

        # Close any remaining position
        if self._position:
            last_close = float(df.iloc[-1]["close"])
            self._close_position(last_close, "end_of_backtest")

        # Calculate metrics
        metrics = PerformanceMetrics.calculate_all(
            trades=self._trades,
            initial_balance=self._initial_balance,
        )
        metrics["symbol"] = symbol
        metrics["timeframe"] = timeframe
        metrics["total_bars"] = len(df)
        metrics["warmup_bars"] = warmup_bars
        metrics["signals_generated"] = len(self._signals)

        log.info("Backtest complete: %d trades, PnL=$%.2f", len(self._trades), metrics["total_pnl"])

        return metrics

    async def walk_forward(
        self,
        df: pd.DataFrame,
        symbol: str = "BTC/USDT",
        in_sample_pct: float = 0.7,
        n_splits: int = 3,
    ) -> list[dict[str, Any]]:
        """Walk-forward testing.

        Splits data into in-sample (training) and out-of-sample (testing)
        periods, optimizing on in-sample and validating on out-of-sample.

        Args:
            df: Full historical DataFrame
            symbol: Trading pair
            in_sample_pct: Percentage of data for in-sample
            n_splits: Number of walk-forward splits

        Returns:
            List of performance metrics for each out-of-sample period
        """
        total_bars = len(df)
        split_size = total_bars // n_splits
        results = []

        for i in range(n_splits):
            start = i * split_size
            end = min(start + split_size, total_bars)
            split_df = df.iloc[start:end].copy()

            if len(split_df) < 60:
                continue

            # Split into in-sample and out-of-sample
            is_end = int(len(split_df) * in_sample_pct)
            oos_df = split_df.iloc[is_end:]

            if len(oos_df) < 20:
                continue

            log.info(
                "Walk-forward split %d/%d: IS=%d bars, OOS=%d bars",
                i + 1, n_splits, is_end, len(oos_df),
            )

            # Run backtest on out-of-sample
            metrics = await self.run(oos_df, symbol=symbol, warmup_bars=min(30, is_end))
            metrics["split"] = i + 1
            results.append(metrics)

        return results

    async def _execute_signal(self, signal: SignalResult, price: float, symbol: str) -> None:
        """Execute a signal in the backtest."""
        if self._risk_manager:
            # Risk check
            class FakeBalance:
                def __init__(self, v):
                    self.free = v
            ok, reason = self._risk_manager.check_signal(
                symbol, signal, FakeBalance(self._balance), None
            )
            if not ok:
                return

        side = "long" if signal.direction == Direction.BUY else "short"

        # Apply slippage
        if side == "long":
            entry_price = price * (1 + self._slippage_pct)
        else:
            entry_price = price * (1 - self._slippage_pct)

        # Calculate position size
        if self._risk_manager:
            # Use a simple ATR estimate for sizing
            size = self._risk_manager.position_size(self._balance, entry_price, entry_price * 0.99)
        else:
            size = (self._balance * 0.1) / entry_price  # Use 10% of balance

        if size <= 0:
            return

        # Close existing position if opposite direction
        if self._position:
            if self._position["side"] != side:
                self._close_position(entry_price, "signal_reversal")
            else:
                return  # Already in same direction

        # Calculate SL/TP
        atr = entry_price * 0.003  # Simple ATR estimate
        if self._risk_manager:
            sl = self._risk_manager.calc_stop_loss(entry_price, atr, "buy" if side == "long" else "sell")
            tp = self._risk_manager.calc_take_profit(entry_price, sl, "buy" if side == "long" else "sell")
        else:
            sl = entry_price * (0.99 if side == "long" else 1.01)
            tp = entry_price * (1.02 if side == "long" else 0.98)

        # Entry fee
        fee = size * entry_price * self._fees_pct
        self._balance -= fee

        self._position = {
            "side": side,
            "entry": entry_price,
            "size": size,
            "sl": sl,
            "tp": tp,
            "entry_time": self._current_idx,
            "fees": fee,
        }

    def _check_sl_tp(self, high: float, low: float, close: float) -> bool:
        """Check if SL or TP is hit on current bar."""
        if not self._position:
            return False

        pos = self._position

        if pos["side"] == "long":
            if low <= pos["sl"]:
                self._close_position(pos["sl"], "stop_loss")
                return True
            if high >= pos["tp"]:
                self._close_position(pos["tp"], "take_profit")
                return True
        else:
            if high >= pos["sl"]:
                self._close_position(pos["sl"], "stop_loss")
                return True
            if low <= pos["tp"]:
                self._close_position(pos["tp"], "take_profit")
                return True

        return False

    def _close_position(self, exit_price: float, reason: str) -> None:
        """Close the current position and record the trade."""
        if not self._position:
            return

        pos = self._position

        # Apply slippage
        if pos["side"] == "long":
            actual_exit = exit_price * (1 - self._slippage_pct)
        else:
            actual_exit = exit_price * (1 + self._slippage_pct)

        # Exit fee
        fee = pos["size"] * actual_exit * self._fees_pct
        self._balance -= fee

        # Calculate PnL
        if pos["side"] == "long":
            pnl = (actual_exit - pos["entry"]) * pos["size"] - pos["fees"] - fee
        else:
            pnl = (pos["entry"] - actual_exit) * pos["size"] - pos["fees"] - fee

        self._balance += pnl + pos["entry"] * pos["size"]  # Return capital + profit

        trade = Trade(
            entry_price=pos["entry"],
            exit_price=actual_exit,
            size=pos["size"],
            side=pos["side"],
            entry_time=float(pos["entry_time"]),
            exit_time=float(self._current_idx),
            fees=pos["fees"] + fee,
        )
        self._trades.append(trade)

        if self._risk_manager:
            self._risk_manager.on_trade_closed(pnl)

        self._position = None

    def get_trades_df(self) -> pd.DataFrame:
        """Get trades as a DataFrame."""
        if not self._trades:
            return pd.DataFrame()
        return pd.DataFrame([
            {
                "entry_price": t.entry_price,
                "exit_price": t.exit_price,
                "size": t.size,
                "side": t.side,
                "pnl": t.pnl,
                "pnl_pct": t.pnl_pct,
                "fees": t.fees,
                "duration": t.duration,
                "is_win": t.is_win,
            }
            for t in self._trades
        ])
