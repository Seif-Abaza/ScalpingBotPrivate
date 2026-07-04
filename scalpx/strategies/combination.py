"""Combination Strategy — AND/OR logic combining multiple sub-strategies."""

from __future__ import annotations
import logging
from typing import Dict, List, Optional
import pandas as pd
from scalpx.strategies.base import StrategyBase
from scalpx.core.types import Direction, SignalResult

log = logging.getLogger("scalpx.strategies.combination")


class CombinationStrategy(StrategyBase):
    """Combines multiple sub-strategies with AND/OR logic.

    Config:
        logic: "and" | "or"
        sub_strategies: List of {id, params} dicts
        weights: Optional {strategy_id: weight} dict
        min_agreement: Minimum fraction for OR logic (default 0.67)
    """

    name = "Combination"
    strategy_id = "combination"

    def __init__(self, params=None):
        super().__init__(params)
        self._sub_strategies: List[StrategyBase] = []
        self._build_subs()

    def _build_subs(self) -> None:
        from scalpx.strategies.registry import build_strategy
        sub_cfgs = self.params.get("sub_strategies", [])
        for cfg in sub_cfgs:
            try:
                self._sub_strategies.append(build_strategy(cfg))
            except Exception as e:
                log.warning("Failed to build sub-strategy %s: %s", cfg.get("id"), e)

    def _generate(self, df: pd.DataFrame) -> SignalResult:
        if not self._sub_strategies:
            return SignalResult.hold(self.name, "No sub-strategies configured")

        logic = self.params.get("logic", "and")
        weights = self.params.get("weights", {})
        min_agreement = self.params.get("min_agreement", 0.67)

        buy_weight = 0.0
        sell_weight = 0.0
        total_weight = 0.0
        reasons = []

        for sub in self._sub_strategies:
            try:
                result = sub._generate(df)
                w = weights.get(sub.strategy_id, 1.0)
                total_weight += w
                if result.direction == Direction.BUY:
                    buy_weight += w
                    reasons.append(f"{sub.name}:BUY({result.confidence})")
                elif result.direction == Direction.SELL:
                    sell_weight += w
                    reasons.append(f"{sub.name}:SELL({result.confidence})")
                else:
                    reasons.append(f"{sub.name}:HOLD")
            except Exception as e:
                log.debug("Sub-strategy %s failed: %s", sub.name, e)
                reasons.append(f"{sub.name}:ERR")

        if total_weight == 0:
            return SignalResult.hold(self.name, "All sub-strategies failed")

        agree_str = ", ".join(reasons)

        if logic == "and":
            # AND: all must agree
            all_buy = buy_weight == total_weight
            all_sell = sell_weight == total_weight
            if all_buy:
                conf = int(50 + buy_weight / total_weight * 40)
                return SignalResult(Direction.BUY, min(90, conf),
                    f"AND BUY: {agree_str}", self.name)
            if all_sell:
                conf = int(50 + sell_weight / total_weight * 40)
                return SignalResult(Direction.SELL, min(90, conf),
                    f"AND SELL: {agree_str}", self.name)
        else:
            # OR: configurable agreement
            buy_pct = buy_weight / total_weight
            sell_pct = sell_weight / total_weight
            if buy_pct >= min_agreement:
                conf = int(50 + buy_pct * 40)
                return SignalResult(Direction.BUY, min(90, conf),
                    f"OR BUY ({buy_pct:.0%} agree): {agree_str}", self.name)
            if sell_pct >= min_agreement:
                conf = int(50 + sell_pct * 40)
                return SignalResult(Direction.SELL, min(90, conf),
                    f"OR SELL ({sell_pct:.0%} agree): {agree_str}", self.name)

        return SignalResult.hold(self.name, f"No {logic.upper()} consensus: {agree_str}")
