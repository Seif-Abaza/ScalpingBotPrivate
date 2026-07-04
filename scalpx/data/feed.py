"""Market data feed — polling and WebSocket aggregation."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from scalpx.core.events import EventBus, Event, EventType, MarketEvent
from scalpx.core.types import OHLCV, Ticker

logger = logging.getLogger("scalpx.data")


class DataFeed:
    """Aggregates market data from exchange and publishes to event bus."""

    def __init__(
        self,
        exchange: Any,
        event_bus: EventBus,
        symbols: list[str],
        timeframes: list[str],
        poll_interval: float = 5.0,
    ) -> None:
        self.exchange = exchange
        self.event_bus = event_bus
        self.symbols = symbols
        self.timeframes = timeframes
        self.poll_interval = poll_interval
        self._running = False
        self._latest_tickers: dict[str, Ticker] = {}

    async def start(self) -> None:
        """Start polling for market data."""
        self._running = True
        logger.info("Data feed starting for %s", self.symbols)

        while self._running:
            for symbol in self.symbols:
                try:
                    # Fetch ticker
                    ticker = await self.exchange.get_ticker(symbol)
                    self._latest_tickers[symbol] = ticker
                    await self.event_bus.publish(MarketEvent(
                        event_type=EventType.TICKER,
                        ticker=ticker,
                        symbol=symbol,
                        source="data_feed",
                    ))

                    # Fetch OHLCV for each timeframe
                    for tf in self.timeframes:
                        ohlcv_list = await self.exchange.get_ohlcv(symbol, tf, limit=200)
                        if ohlcv_list:
                            await self.event_bus.publish(MarketEvent(
                                event_type=EventType.OHLCV,
                                ohlcv=ohlcv_list[-1],
                                symbol=symbol,
                                timeframe=tf,
                                source="data_feed",
                            ))

                except Exception as e:
                    logger.error("Data feed error for %s: %s", symbol, e)

            await asyncio.sleep(self.poll_interval)

    async def stop(self) -> None:
        self._running = False
        logger.info("Data feed stopped")

    def get_latest_ticker(self, symbol: str) -> Ticker | None:
        return self._latest_tickers.get(symbol)