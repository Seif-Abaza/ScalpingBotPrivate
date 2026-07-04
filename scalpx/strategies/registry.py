"""Strategy registry — dynamic strategy loading."""

from __future__ import annotations

import logging
from typing import Any, Dict

from scalpx.strategies.base import StrategyBase
from scalpx.core.registry import PluginRegistry

log = logging.getLogger("scalpx.strategies.registry")

_strategy_registry = PluginRegistry("strategies")


def register_built_in_strategies() -> None:
    """Register all built-in strategies."""
    from scalpx.strategies.ema_cross import EMACrossover
    from scalpx.strategies.macd import MACDMomentum
    from scalpx.strategies.rsi_bb import RSIBBReversion
    from scalpx.strategies.bollinger import BollingerStrategy
    from scalpx.strategies.vwap import VWAPPullback
    from scalpx.strategies.supertrend import SuperTrendMomentum
    from scalpx.strategies.grid import GridStrategy
    from scalpx.strategies.dca import DCAStrategy
    from scalpx.strategies.breakout import BreakoutStrategy
    from scalpx.strategies.mean_reversion import MeanReversionStrategy
    from scalpx.strategies.scalping import ScalpingStrategy
    from scalpx.strategies.volume_spike import VolumeSpikeStrategy
    from scalpx.strategies.atr_breakout import ATRBreakoutStrategy
    from scalpx.strategies.percentage_trigger import PercentageTriggerStrategy
    from scalpx.strategies.combination import CombinationStrategy

    strategies = [
        ("ema_cross", EMACrossover),
        ("macd_momentum", MACDMomentum),
        ("rsi_reversion", RSIBBReversion),
        ("bollinger", BollingerStrategy),
        ("vwap_pullback", VWAPPullback),
        ("supertrend_momentum", SuperTrendMomentum),
        ("grid", GridStrategy),
        ("dca", DCAStrategy),
        ("breakout", BreakoutStrategy),
        ("mean_reversion", MeanReversionStrategy),
        ("scalping", ScalpingStrategy),
        ("volume_spike", VolumeSpikeStrategy),
        ("atr_breakout", ATRBreakoutStrategy),
        ("percentage_trigger", PercentageTriggerStrategy),
        ("combination", CombinationStrategy),
    ]
    for sid, cls in strategies:
        _strategy_registry.register(sid, cls)


# Auto-register
register_built_in_strategies()


def build_strategy(cfg: Dict[str, Any]) -> StrategyBase:
    """Build a strategy instance from a configuration dict.

    Args:
        cfg: Dict with keys: "id", "params", and optionally "name",
             "buy_conditions", "sell_conditions", "logic", "weights".

    Returns:
        StrategyBase instance.
    """
    sid = cfg.get("id", "")
    params = cfg.get("params", {})

    if _strategy_registry.has(sid):
        return _strategy_registry.create(sid, params)

    # Fallback: try combination
    from scalpx.strategies.combination import CombinationStrategy
    return CombinationStrategy(params)


def get_all_strategies() -> list[dict[str, str]]:
    """Return metadata for all built-in strategies."""
    return _strategy_registry.list_plugins()
