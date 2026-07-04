"""Composite strategy — combine multiple strategies with logic operators."""

from __future__ import annotations

import logging
from typing import Any, Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.core.types import OrderSide, OrderType, Signal

logger = logging.getLogger("scalpx.strategy.composite")


class CompositeStrategy(BaseStrategy):
    """
    Combine multiple strategies with AND / OR logic.

    Config example:
        composite:
            operator: AND  # AND | OR
            strategies:
              - name: ema_cross
                weight: 1.0
              - name: rsi
                weight: 1.0
    """

    name = "composite"
    description = "Combine multiple strategies with logical operators."

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.operator = self.params.get("operator", "AND").upper()
        self.sub_configs = self.params.get("strategies", [])
        self._sub_strategies: list[BaseStrategy] = []

    async def _init_sub_strategies(self) -> None:
        if self._sub_strategies:
            return
        from scalpx.strategies.base import load_strategy
        for cfg in self.sub_configs:
            sub = load_strategy(
                cfg["name"],
                params=cfg.get("params", {}),
                event_bus=self.event_bus,
                exchange=self.exchange,
                risk_manager=self.risk_manager,
            )
            sub.weight = cfg.get("weight", 1.0)
            self._sub_strategies.append(sub)

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        await self._init_sub_strategies()

        signals = []
        for sub in self._sub_strategies:
            sig = await sub.should_buy(symbol, df)
            if sig:
                signals.append(sig)

        if self.operator == "AND":
            if len(signals) == len(self._sub_strategies):
                avg_strength = sum(s.strength * getattr(s, "weight", 1.0) for s in signals) / len(signals)
                return Signal(
                    symbol=symbol, side=OrderSide.BUY, strength=avg_strength,
                    strategy=self.name,
                    reason=f"Composite AND: {', '.join(s.reason_code for s in signals)}",
                    reason_code="COMPOSITE_AND_BUY",
                    price=df["close"].iloc[-1],
                    order_type=OrderType.MARKET,
                )
        elif self.operator == "OR":
            if signals:
                best = max(signals, key=lambda s: s.strength)
                return Signal(
                    symbol=symbol, side=OrderSide.BUY, strength=best.strength,
                    strategy=self.name,
                    reason=f"Composite OR: {best.reason_code}",
                    reason_code="COMPOSITE_OR_BUY",
                    price=df["close"].iloc[-1],
                    order_type=OrderType.MARKET,
                )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        await self._init_sub_strategies()

        signals = []
        for sub in self._sub_strategies:
            sig = await sub.should_sell(symbol, df)
            if sig:
                signals.append(sig)

        if self.operator == "AND":
            if len(signals) == len(self._sub_strategies):
                avg_strength = sum(s.strength for s in signals) / len(signals)
                return Signal(
                    symbol=symbol, side=OrderSide.SELL, strength=avg_strength,
                    strategy=self.name,
                    reason=f"Composite AND: {', '.join(s.reason_code for s in signals)}",
                    reason_code="COMPOSITE_AND_SELL",
                    price=df["close"].iloc[-1],
                    order_type=OrderType.MARKET,
                )
        elif self.operator == "OR":
            if signals:
                best = max(signals, key=lambda s: s.strength)
                return Signal(
                    symbol=symbol, side=OrderSide.SELL, strength=best.strength,
                    strategy=self.name,
                    reason=f"Composite OR: {best.reason_code}",
                    reason_code="COMPOSITE_OR_SELL",
                    price=df["close"].iloc[-1],
                    order_type=OrderType.MARKET,
                )
        return None