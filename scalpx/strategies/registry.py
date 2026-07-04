"""Register all built-in strategies with the global registry."""

from scalpx.core.registry import registry


def register_all_strategies() -> None:
    """Import and register all strategy classes."""
    from scalpx.strategies.ema_cross import EMACrossStrategy
    from scalpx.strategies.macd import MACDStrategy
    from scalpx.strategies.rsi import RSIStrategy
    from scalpx.strategies.bollinger import BollingerStrategy
    from scalpx.strategies.vwap import VWAPStrategy
    from scalpx.strategies.supertrend import SuperTrendStrategy
    from scalpx.strategies.grid import GridStrategy
    from scalpx.strategies.dca import DCAStrategy
    from scalpx.strategies.breakout import BreakoutStrategy
    from scalpx.strategies.mean_reversion import MeanReversionStrategy
    from scalpx.strategies.scalping import ScalpingStrategy
    from scalpx.strategies.volume_spike import VolumeSpikeStrategy
    from scalpx.strategies.atr_breakout import ATRBreakoutStrategy
    from scalpx.strategies.percentage_trigger import PercentageTriggerStrategy
    from scalpx.strategies.composite import CompositeStrategy

    strategies = {
        "ema_cross": EMACrossStrategy,
        "macd": MACDStrategy,
        "rsi": RSIStrategy,
        "bollinger": BollingerStrategy,
        "vwap": VWAPStrategy,
        "supertrend": SuperTrendStrategy,
        "grid": GridStrategy,
        "dca": DCAStrategy,
        "breakout": BreakoutStrategy,
        "mean_reversion": MeanReversionStrategy,
        "scalping": ScalpingStrategy,
        "volume_spike": VolumeSpikeStrategy,
        "atr_breakout": ATRBreakoutStrategy,
        "percentage_trigger": PercentageTriggerStrategy,
        "composite": CompositeStrategy,
    }

    for name, cls in strategies.items():
        if name not in registry.list_strategies():
            registry.register_strategy(name, cls)