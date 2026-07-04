"""Backtesting module — engine, paper trading, optimizer, metrics."""

from scalpx.backtest.engine import BacktestEngine
from scalpx.backtest.paper import PaperTrader
from scalpx.backtest.optimizer import ParameterOptimizer
from scalpx.backtest.metrics import PerformanceMetrics

__all__ = ["BacktestEngine", "PaperTrader", "ParameterOptimizer", "PerformanceMetrics"]
