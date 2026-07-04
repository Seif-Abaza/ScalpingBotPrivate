"""Percentage Trigger strategy — the primary requested strategy."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd

from scalpx.strategies.base import BaseStrategy
from scalpx.core.types import OrderSide, OrderType, Signal

logger = logging.getLogger("scalpx.strategy.percentage_trigger")


class PercentageTriggerStrategy(BaseStrategy):
    """
    Buy when price drops X% from reference, sell when price rises Y%.
    Optionally reverse direction after each fill.
    """

    name = "percentage_trigger"
    description = "Buy on X% drop, sell on Y% rise from reference price."

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.reference_type = self.params.get("reference_price", "last_trade")
        self.buy_drop_pct = self.params.get("buy_drop_percent", 1.0)
        self.sell_rise_pct = self.params.get("sell_rise_percent", 1.0)
        self.reverse_after_fill = self.params.get("reverse_after_fill", True)
        self.side = self.params.get("side", "both")

        self._reference_prices: dict[str, float] = {}
        self._last_action: dict[str, str] = {}
        self._entry_prices: dict[str, float] = {}

    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if self.side == "short":
            return None

        close = df["close"].iloc[-1]
        ref_price = self._get_reference_price(symbol, df)
        if ref_price is None:
            return None

        drop_pct = ((ref_price - close) / ref_price) * 100

        if drop_pct >= self.buy_drop_pct:
            if self.reverse_after_fill and self._last_action.get(symbol) == "buy":
                return None

            self._reference_prices[symbol] = close
            self._entry_prices[symbol] = close
            self._last_action[symbol] = "buy"

            return Signal(
                symbol=symbol,
                side=OrderSide.BUY,
                strength=1.0,
                strategy=self.name,
                reason=f"Price dropped {drop_pct:.2f}% from ref {ref_price:.2f}",
                reason_code="PCT_TRIGGER_BUY",
                price=close,
                order_type=OrderType.LIMIT,
            )
        return None

    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if self.side == "long":
            return None

        close = df["close"].iloc[-1]
        entry = self._entry_prices.get(symbol)

        if entry is None:
            ref_price = self._get_reference_price(symbol, df)
            if ref_price is None:
                return None
            rise_pct = ((close - ref_price) / ref_price) * 100
            if rise_pct >= self.sell_rise_pct:
                self._reference_prices[symbol] = close
                self._entry_prices[symbol] = close
                self._last_action[symbol] = "sell"
                return Signal(
                    symbol=symbol, side=OrderSide.SELL, strength=1.0,
                    strategy=self.name,
                    reason=f"Short: price rose {rise_pct:.2f}% from ref {ref_price:.2f}",
                    reason_code="PCT_TRIGGER_SHORT",
                    price=close, order_type=OrderType.LIMIT,
                )
            return None

        rise_pct = ((close - entry) / entry) * 100

        if rise_pct >= self.sell_rise_pct:
            if self.reverse_after_fill and self._last_action.get(symbol) == "sell":
                return None

            self._reference_prices[symbol] = close
            self._last_action[symbol] = "sell"

            return Signal(
                symbol=symbol, side=OrderSide.SELL, strength=1.0,
                strategy=self.name,
                reason=f"Price rose {rise_pct:.2f}% from entry {entry:.2f}",
                reason_code="PCT_TRIGGER_SELL",
                price=close, order_type=OrderType.LIMIT,
            )
        return None

    def _get_reference_price(self, symbol: str, df: pd.DataFrame) -> Optional[float]:
        if symbol in self._reference_prices:
            return self._reference_prices[symbol]
        if self.reference_type == "vwap":
            from scalpx.indicators.trend import VWAPIndicator
            vwap_df = VWAPIndicator().calculate(df)
            return vwap_df["vwap"].iloc[-1]
        return df["close"].iloc[-1]

    async def on_tick(self, symbol: str) -> None:
        if symbol not in self._reference_prices:
            try:
                ticker = await self.exchange.get_ticker(symbol)
                self._reference_prices[symbol] = ticker.last
            except Exception:
                pass
        await super().on_tick(symbol)