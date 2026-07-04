"""Strategies module — pluggable trading strategies."""

from scalpx.strategies.base import StrategyBase
from scalpx.strategies.registry import build_strategy, get_all_strategies

__all__ = ["StrategyBase", "build_strategy", "get_all_strategies"]
