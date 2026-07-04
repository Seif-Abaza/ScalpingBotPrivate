"""Market data feed — REST polling and WebSocket streaming."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable, Awaitable

from scalpx.core.events import Event, EventBus, EventType
from scalpx.data.types import OHLCV, Ticker

log = logging.getLogger("scalpx.data.feed")


class DataFeed:
    """Market data feed with REST polling and optional WebSocket support.

    Publishes market data events to the EventBus for consumption by
    strategies, indicators, and other components.
    """

    def __init__(
        self,
        exchange: Any,
        event_bus: EventBus,
        symbols: list[str] | None = None,
        timeframe: str = "1m",
        poll_interval: float = 5.0,
        use_websocket: bool = False,
    ):
        self._exchange = exchange
        self._event_bus = event_bus
        self._symbols = symbols or []
        self._timeframe = timeframe
        self._poll_interval = poll_interval
        self._use_websocket = use_websocket

        # State
        self._running = False
        self._tasks: list[asyncio.Task] = []
        self._last_candles: dict[str, OHLCV] = {}
        self._last_tickers: dict[str, Ticker] = {}
        self._tick_count = 0

        # Callbacks for external consumers
        self._on_candle_callbacks: list[Callable[[str, OHLCV], Awaitable[None]]] = []
        self._on_ticker_callbacks: list[Callable[[str, Ticker], Awaitable[None]]] = []

    def on_candle(self, callback: Callable[[str, OHLCV], Awaitable[None]]) -> None:
        """Register a callback for new candle events."""
        self._on_candle_callbacks.append(callback)

    def on_ticker(self, callback: Callable[[str, Ticker], Awaitable[None]]) -> None:
        """Register a callback for ticker updates."""
        self._on_ticker_callbacks.append(callback)

    async def start(self) -> None:
        """Start the data feed."""
        if self._running:
            return
        self._running = True

        if self._use_websocket:
            task = asyncio.create_task(self._websocket_loop())
            self._tasks.append(task)
        else:
            task = asyncio.create_task(self._poll_loop())
            self._tasks.append(task)

        log.info("DataFeed started for %d symbols (%s)", len(self._symbols), self._timeframe)

    async def stop(self) -> None:
        """Stop the data feed."""
        self._running = False
        for task in self._tasks:
            task.cancel()
        self._tasks.clear()
        log.info("DataFeed stopped")

    @property
    def is_running(self) -> bool:
        return self._running

    def set_symbols(self, symbols: list[str]) -> None:
        """Update the symbol list."""
        self._symbols = symbols

    # ─── REST Polling ─────────────────────────────────────────────────────

    async def _poll_loop(self) -> None:
        """Poll exchange for market data at regular intervals."""
        while self._running:
            try:
                await self._poll_all()
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.error("Poll error: %s", e)
            await asyncio.sleep(self._poll_interval)

    async def _poll_all(self) -> None:
        """Poll all symbols."""
        self._tick_count += 1

        for symbol in self._symbols:
            try:
                await self._poll_symbol(symbol)
            except Exception as e:
                log.error("Poll error for %s: %s", symbol, e)

    async def _poll_symbol(self, symbol: str) -> None:
        """Poll a single symbol for candle and ticker data."""
        # Fetch OHLCV
        df = await self._exchange.fetch_ohlcv(symbol, self._timeframe, 2)
        if df is not None and len(df) >= 1:
            row = df.iloc[-1]
            candle = OHLCV(
                timestamp=float(row.get("timestamp", time.time())) if hasattr(row, "get") else float(row.name) if hasattr(row, "name") else time.time(),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row["volume"]),
            )
            self._last_candles[symbol] = candle

            # Publish event
            await self._event_bus.publish(Event(
                type=EventType.CANDLE,
                data={
                    "symbol": symbol,
                    "timeframe": self._timeframe,
                    "open": candle.open,
                    "high": candle.high,
                    "low": candle.low,
                    "close": candle.close,
                    "volume": candle.volume,
                    "timestamp": candle.timestamp,
                },
                source="data_feed",
            ))

            # Notify callbacks
            for cb in self._on_candle_callbacks:
                try:
                    await cb(symbol, candle)
                except Exception as e:
                    log.error("Candle callback error: %s", e)

        # Fetch ticker
        try:
            ticker_data = await self._exchange.fetch_ticker(symbol)
            if ticker_data:
                if hasattr(ticker_data, "last"):
                    ticker = Ticker(
                        symbol=symbol,
                        last=ticker_data.last,
                        bid=ticker_data.bid,
                        ask=ticker_data.ask,
                        volume=ticker_data.volume,
                        quote_volume=ticker_data.quote_volume,
                        change_pct=ticker_data.change_pct,
                        timestamp=ticker_data.timestamp,
                    )
                else:
                    ticker = Ticker(
                        symbol=symbol,
                        last=ticker_data.get("last", 0),
                        bid=ticker_data.get("bid", 0),
                        ask=ticker_data.get("ask", 0),
                        volume=ticker_data.get("volume", 0),
                        quote_volume=ticker_data.get("quote_volume", 0),
                        change_pct=ticker_data.get("change_pct", 0),
                        timestamp=ticker_data.get("timestamp", time.time()),
                    )
                self._last_tickers[symbol] = ticker

                await self._event_bus.publish(Event(
                    type=EventType.TICKER,
                    data=ticker.to_dict(),
                    source="data_feed",
                ))

                for cb in self._on_ticker_callbacks:
                    try:
                        await cb(symbol, ticker)
                    except Exception as e:
                        log.error("Ticker callback error: %s", e)
        except Exception as e:
            log.debug("Ticker fetch failed for %s: %s", symbol, e)

    # ─── WebSocket ────────────────────────────────────────────────────────

    async def _websocket_loop(self) -> None:
        """WebSocket streaming (placeholder — exchange-specific implementation needed)."""
        log.info("WebSocket feed not yet implemented, falling back to REST polling")
        await self._poll_loop()

    # ─── Queries ──────────────────────────────────────────────────────────

    def get_last_candle(self, symbol: str) -> OHLCV | None:
        return self._last_candles.get(symbol)

    def get_last_ticker(self, symbol: str) -> Ticker | None:
        return self._last_tickers.get(symbol)

    def get_all_tickers(self) -> dict[str, Ticker]:
        return dict(self._last_tickers)

    def get_stats(self) -> dict[str, Any]:
        return {
            "symbols": len(self._symbols),
            "timeframe": self._timeframe,
            "poll_interval": self._poll_interval,
            "tick_count": self._tick_count,
            "running": self._running,
            "last_candles": len(self._last_candles),
            "last_tickers": len(self._last_tickers),
        }
