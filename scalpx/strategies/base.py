"""Base strategy interface and strategy loader."""

from __future__ import annotations

import abc
import logging
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd

from scalpx.core.events import Event, EventBus, EventType, SignalEvent
from scalpx.core.types import (
    OrderSide, OrderType, Signal,
)

logger = logging.getLogger("scalpx.strategy")


class BaseStrategy(abc.ABC):
    """Abstract base strategy — all strategies must inherit this."""

    name: str = "base"
    description: str = ""

    def __init__(
        self,
        params: dict[str, Any],
        event_bus: EventBus,
        exchange: Any,
        risk_manager: Any,
    ) -> None:
        self.params = params
        self.event_bus = event_bus
        self.exchange = exchange
        self.risk_manager = risk_manager
        self.enabled = True
        self._last_signal_time: dict[str, datetime] = {}
        self._cooldown = params.get("cooldown_seconds", 0)

    @abc.abstractmethod
    async def should_buy(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        """Return a Signal if buy conditions are met, else None."""
        ...

    @abc.abstractmethod
    async def should_sell(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        """Return a Signal if sell conditions are met, else None."""
        ...

    async def on_tick(self, symbol: str) -> None:
        """Called periodically by the engine. Default: fetch data and evaluate."""
        if not self.enabled:
            return

        # Check cooldown
        if symbol in self._last_signal_time:
            elapsed = (datetime.now(timezone.utc) - self._last_signal_time[symbol]).total_seconds()
            if elapsed < self._cooldown:
                return

        try:
            df = await self._get_data(symbol)
            if df is None or len(df) < 50:
                return

            # Check signals
            buy_signal = await self.should_buy(symbol, df)
            if buy_signal:
                await self._emit_signal(buy_signal)
                return

            sell_signal = await self.should_sell(symbol, df)
            if sell_signal:
                await self._emit_signal(sell_signal)

        except Exception as e:
            logger.error("Strategy %s error on %s: %s", self.name, symbol, e, exc_info=True)

    async def on_market_data(self, event: Event) -> None:
        """Handle incoming market data events."""
        pass

    async def on_order_filled(self, order: Any) -> None:
        """Called when an order is filled. Override for custom logic."""
        pass

    async def _get_data(self, symbol: str, timeframe: str = "1m", limit: int = 200) -> Optional[pd.DataFrame]:
        """Fetch OHLCV data and return as DataFrame."""
        try:
            ohlcv_list = await self.exchange.get_ohlcv(symbol, timeframe, limit)
            if not ohlcv_list:
                return None
            data = {
                "timestamp": [c.timestamp for c in ohlcv_list],
                "open": [c.open for c in ohlcv_list],
                "high": [c.high for c in ohlcv_list],
                "low": [c.low for c in ohlcv_list],
                "close": [c.close for c in ohlcv_list],
                "volume": [c.volume for c in ohlcv_list],
            }
            return pd.DataFrame(data)
        except Exception as e:
            logger.error("Failed to fetch data for %s: %s", symbol, e)
            return None

    async def _emit_signal(self, signal: Signal) -> None:
        """Publish a signal event."""
        self._last_signal_time[signal.symbol] = datetime.now(timezone.utc)
        logger.info(
            "SIGNAL: %s %s %s (strength=%.2f, reason=%s)",
            self.name, signal.side.value, signal.symbol,
            signal.strength, signal.reason,
        )
        await self.event_bus.publish(SignalEvent(
            signal=signal,
            source=f"strategy.{self.name}",
        ))

    def stop(self) -> None:
        """Disable the strategy."""
        self.enabled = False
        logger.info("Strategy %s stopped", self.name)

    def start(self) -> None:
        """Enable the strategy."""
        self.enabled = True
        logger.info("Strategy %s started", self.name)


def load_strategy(
    name: str,
    params: dict[str, Any],
    event_bus: EventBus,
    exchange: Any,
    risk_manager: Any,
) -> BaseStrategy:
    """Load a strategy by name from the registry."""
    from scalpx.strategies.registry import register_all_strategies
    from scalpx.core.registry import registry

    register_all_strategies()
    strategy_cls = registry.get_strategy(name)
    return strategy_cls(
        params=params,
        event_bus=event_bus,
        exchange=exchange,
        risk_manager=risk_manager,
    )