"""Main trading engine — orchestrates all components via event-driven pipeline."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from scalpx.core.events import Event, EventBus, EventType
from scalpx.core.types import (
    BalanceInfo,
    Direction,
    OrderRequest,
    OrderSide,
    OrderType,
    SignalResult,
    TickerInfo,
)
from config.loader import Config

log = logging.getLogger("scalpx.engine")


class TradingEngine:
    """Central engine that wires together all subsystems.

    Pipeline: MarketData → Indicator → Strategy → Risk → Order → Fill → Position

    Supports multi-symbol concurrent trading with independent strategy instances.
    """

    def __init__(self, config: Config):
        log.debug(
            "ENTER TradingEngine.__init__ | exchange_id=%s symbols=%s timeframe=%s",
            config.exchange.id,
            config.trading.symbols,
            config.trading.timeframe,
        )
        self.config = config
        self.event_bus = EventBus(max_history=5000)
        self._running = False
        self._tasks: list[asyncio.Task] = []

        # Components (initialized via setup)
        self._exchange = None
        self._indicator_engine = None
        self._risk_manager = None
        self._order_manager = None
        self._position_manager = None
        self._notification_manager = None
        self._data_feed = None
        self._strategies: dict[str, Any] = {}  # symbol -> strategy instances

        # State
        self._balance = BalanceInfo()
        self._symbols: list[str] = list(config.trading.symbols)
        self._tick_count = 0
        log.debug(
            "EXIT TradingEngine.__init__ | symbols=%s balance=%s",
            self._symbols,
            self._balance.free,
        )

    # ─── Component Injection ──────────────────────────────────────────────

    def set_exchange(self, exchange: Any) -> None:
        log.debug("ENTER TradingEngine.set_exchange | exchange=%s", type(exchange).__name__)
        self._exchange = exchange
        log.debug("EXIT TradingEngine.set_exchange | done")

    def set_indicator_engine(self, engine: Any) -> None:
        log.debug("ENTER TradingEngine.set_indicator_engine | engine=%s", type(engine).__name__)
        self._indicator_engine = engine
        log.debug("EXIT TradingEngine.set_indicator_engine | done")

    def set_risk_manager(self, manager: Any) -> None:
        log.debug("ENTER TradingEngine.set_risk_manager | manager=%s", type(manager).__name__)
        self._risk_manager = manager
        log.debug("EXIT TradingEngine.set_risk_manager | done")

    def set_order_manager(self, manager: Any) -> None:
        log.debug("ENTER TradingEngine.set_order_manager | manager=%s", type(manager).__name__)
        self._order_manager = manager
        log.debug("EXIT TradingEngine.set_order_manager | done")

    def set_position_manager(self, manager: Any) -> None:
        log.debug("ENTER TradingEngine.set_position_manager | manager=%s", type(manager).__name__)
        self._position_manager = manager
        log.debug("EXIT TradingEngine.set_position_manager | done")

    def set_notification_manager(self, manager: Any) -> None:
        log.debug(
            "ENTER TradingEngine.set_notification_manager | manager=%s", type(manager).__name__
        )
        self._notification_manager = manager
        log.debug("EXIT TradingEngine.set_notification_manager | done")

    def set_data_feed(self, feed: Any) -> None:
        log.debug("ENTER TradingEngine.set_data_feed | feed=%s", type(feed).__name__)
        self._data_feed = feed
        log.debug("EXIT TradingEngine.set_data_feed | done")

    def set_strategies(self, strategies: dict[str, list[Any]]) -> None:
        """Set strategies per symbol. {symbol: [strategy1, strategy2, ...]}"""
        log.debug("ENTER TradingEngine.set_strategies | strategies=%s", strategies)
        self._strategies = strategies
        log.debug("EXIT TradingEngine.set_strategies | done")

    # ─── Lifecycle ────────────────────────────────────────────────────────

    async def start(self) -> None:
        """Start the trading engine."""
        log.debug("ENTER TradingEngine.start | running=%s", self._running)
        if self._running:
            log.warning("Engine already running")
            log.debug("EXIT TradingEngine.start | already running, return")
            return

        log.info("Starting SCALPX engine v2.0")
        self._running = True

        # Connect exchange
        if self._exchange:
            log.info("Connecting to exchange...")
            log.debug(
                "ENTER TradingEngine.start | connecting exchange=%s",
                type(self._exchange).__name__,
            )
            await self._exchange.connect()
            log.debug("ENTER TradingEngine.start | exchange connected, fetching balance")
            bal = await self._exchange.fetch_balance()
            self._balance = bal
            log.info("Connected — balance: %.2f %s", bal.free, bal.currency)
            log.info("STATE: free=%.2f used=%.2f total=%.2f", bal.free, bal.used, bal.total)
            log.debug(
                "EXIT TradingEngine.start | balance=%s %s used=%s total=%s",
                bal.free,
                bal.currency,
                bal.used,
                bal.total,
            )

        # Auto-select symbols if none configured
        if not self._symbols and self._exchange:
            log.info("Auto-selecting symbols...")
            log.debug("ENTER TradingEngine.start | auto-selecting symbols")
            self._symbols = await self._auto_select_symbols()
            log.info("Selected %d symbols: %s", len(self._symbols), self._symbols)
            log.debug("EXIT TradingEngine.start | auto-selected symbols=%s", self._symbols)

        # Register event handlers
        self._register_handlers()
        log.debug("Event handlers registered")
        log.debug("ENTER TradingEngine.start | event handlers registered")

        # Start main loop
        task = asyncio.create_task(self._main_loop())
        self._tasks.append(task)
        log.debug(
            "ENTER TradingEngine.start | main loop task created, total tasks=%d",
            len(self._tasks),
        )

        await self.event_bus.publish(
            Event(
                type=EventType.ENGINE_STARTED,
                data={"symbols": self._symbols},
                source="engine",
            )
        )
        log.info("Engine started with %d symbols", len(self._symbols))
        log.debug(
            "EXIT TradingEngine.start | ENGINE_STARTED event published, symbols=%s",
            self._symbols,
        )

    async def stop(self) -> None:
        """Stop the trading engine gracefully."""
        log.debug("ENTER TradingEngine.stop | running=%s tasks=%d", self._running, len(self._tasks))
        log.info("Stopping engine...")
        self._running = False

        for task in self._tasks:
            task.cancel()
        self._tasks.clear()
        log.debug(
            "ENTER TradingEngine.stop | tasks cancelled, exchange=%s",
            type(self._exchange).__name__ if self._exchange else None,
        )

        if self._exchange:
            await self._exchange.disconnect()
            log.debug("ENTER TradingEngine.stop | exchange disconnected")

        await self.event_bus.publish(
            Event(
                type=EventType.ENGINE_STOPPED,
                source="engine",
            )
        )
        log.info("Engine stopped")
        log.debug("EXIT TradingEngine.stop | ENGINE_STOPPED published")

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def running(self) -> bool:
        return self._running

    # ─── Main Loop ───────────────────────────────────────────────────────

    async def _main_loop(self) -> None:
        """Main trading loop — polls market data and processes signals."""
        interval = self.config.trading.poll_interval_seconds
        log.debug("ENTER TradingEngine._main_loop | interval=%ss", interval)
        loop_count = 0

        while self._running:
            try:
                loop_count += 1
                if loop_count % 10 == 0:
                    log.debug("ENTER TradingEngine._main_loop | loop iteration=%d", loop_count)
                await self._tick()
            except asyncio.CancelledError:
                log.debug("EXIT TradingEngine._main_loop | CancelledError")
                break
            except Exception as e:
                log.debug("EXIT TradingEngine._main_loop | Exception: %s: %s", type(e).__name__, e)
                log.error("Tick error: %s", e)
                await self.event_bus.publish(
                    Event(
                        type=EventType.ERROR,
                        data={"error": str(e), "phase": "tick"},
                        source="engine",
                    )
                )
            await asyncio.sleep(interval)
        log.debug("EXIT TradingEngine._main_loop | loop ended")

    async def _tick(self) -> None:
        """Single tick: fetch data → compute indicators → generate signals → execute."""
        self._tick_count += 1

        # Heartbeat log every 10 ticks
        if self._tick_count % 10 == 0:
            log.info(
                "HEARTBEAT: tick=%d symbols=%d balance=%.2f running=%s",
                self._tick_count,
                len(self._symbols),
                self._balance.free if self._balance else 0,
                self._running,
            )
            log.debug(
                "ENTER TradingEngine._tick | tick=%d symbols=%d balance=%.2f",
                self._tick_count,
                len(self._symbols),
                self._balance.free if self._balance else 0,
            )

        # Update balance periodically
        if self._tick_count % 10 == 0 and self._exchange:
            self._balance = await self._exchange.fetch_balance()
            log.debug("Balance updated: %.2f %s", self._balance.free, self._balance.currency)

        for symbol in self._symbols:
            try:
                log.info("Processing symbol: %s", symbol)
                await self._process_symbol(symbol)
            except Exception as e:
                log.debug("EXIT TradingEngine._tick | Error on %s: %s", symbol, type(e).__name__)
                log.error("Error processing %s: %s", symbol, e)

    async def _process_symbol(self, symbol: str) -> None:
        """Process a single symbol through the pipeline."""
        log.debug("ENTER TradingEngine._process_symbol | symbol=%s", symbol)
        if not self._exchange or not self._indicator_engine:
            log.debug(
                "EXIT TradingEngine._process_symbol | missing exchange or indicator_engine, skip"
            )
            return

        # 1. Fetch market data
        timeframe = self.config.trading.timeframe
        df = await self._exchange.fetch_ohlcv(symbol, timeframe, 200)
        if df is None or len(df) < 55:
            log.debug("Insufficient data for %s: len=%s", symbol, len(df) if df is not None else 0)
            log.debug(
                "EXIT TradingEngine._process_symbol | insufficient data: df=%s",
                "None" if df is None else f"len={len(df)}",
            )
            return

        price = float(df["close"].iloc[-1])
        log.info(
            "PRICE[%s]: %.4f (close) bid=%.4f ask=%.4f volume=%.2f",
            symbol,
            price,
            float(df["close"].iloc[-2]) if len(df) > 1 else price,
            price,
            float(df["volume"].sum()) if len(df) > 0 else 0,
        )
        log.debug(
            "ENTER TradingEngine._process_symbol | %s close=%.4f rows=%d", symbol, price, len(df)
        )

        # 2. Compute indicators
        df = self._indicator_engine.compute(df)
        log.debug("Indicators computed for %s: %s", symbol, list(df.columns))
        log.debug(
            "ENTER TradingEngine._process_symbol | indicators computed, cols=%s",
            list(df.columns)[-5:],
        )

        # 3. Publish market data event
        await self.event_bus.publish(
            Event(
                type=EventType.CANDLE,
                data={"symbol": symbol, "timeframe": timeframe, "close": price},
                source="data_feed",
            )
        )

        # 4. Run strategies
        strategies = self._strategies.get(symbol, [])
        log.debug("Running %d strategies for %s", len(strategies), symbol)
        log.debug(
            "ENTER TradingEngine._process_symbol | running %d strategies for %s",
            len(strategies),
            symbol,
        )
        for strategy in strategies:
            try:
                sig = strategy.signal(df, pair=symbol)
                if sig.direction != Direction.HOLD:
                    log.info(
                        "ACTION: Signal %s for %s by %s",
                        sig.direction.value,
                        symbol,
                        sig.strategy_name,
                    )
                    log.debug(
                        "EXIT TradingEngine._process_symbol | SIGNAL %s from %s for %s",
                        sig.direction.value,
                        sig.strategy_name,
                        symbol,
                    )
                    await self.event_bus.publish(
                        Event(
                            type=EventType.SIGNAL,
                            data={"symbol": symbol, "signal": sig.to_dict()},
                            source=strategy.name,
                        )
                    )
                    await self._handle_signal(symbol, sig, df)
                else:
                    log.debug("Signal HOLD from %s for %s", sig.strategy_name, symbol)
            except Exception as e:
                log.debug(
                    "EXIT TradingEngine._process_symbol | strategy %s error: %s",
                    strategy.name,
                    type(e).__name__,
                )
                log.error("Strategy %s error on %s: %s", strategy.name, symbol, e)

    async def _handle_signal(self, symbol: str, signal: SignalResult, df: Any) -> None:
        """Route signal through risk check and order creation."""
        log.debug(
            "ENTER TradingEngine._handle_signal | symbol=%s direction=%s strategy=%s",
            symbol,
            signal.direction.value,
            signal.strategy_name,
        )
        if not self._risk_manager or not self._order_manager:
            log.warning("Risk/Order manager not set, skipping signal handling")
            log.debug(
                "EXIT TradingEngine._handle_signal | missing risk_manager=%s or order_manager=%s",
                self._risk_manager,
                self._order_manager,
            )
            return

        # Risk check
        risk_ok, risk_reason = self._risk_manager.check_signal(symbol, signal, self._balance, df)
        if not risk_ok:
            log.info("STATE: Signal BLOCKED by risk for %s — %s", symbol, risk_reason)
            log.debug("EXIT TradingEngine._handle_signal | BLOCKED: %s", risk_reason)
            return

        log.info("STATE: Signal APPROVED by risk for %s", symbol)
        log.debug("ENTER TradingEngine._handle_signal | APPROVED, creating order")

        # Create order
        side = OrderSide.BUY if signal.direction == Direction.BUY else OrderSide.SELL
        price = float(df["close"].iloc[-1])
        atr = (
            float(df["atr"].iloc[-1])
            if "atr" in df.columns and not df["atr"].isna().iloc[-1]
            else price * 0.003
        )

        log.info(
            "ACTION: Creating %s order for %s size=%.6f @ %.4f SL=%.4f TP=%.4f",
            side.value,
            symbol,
            self._balance.free,
            price,
            atr,
            price,
        )
        log.debug(
            "ENTER TradingEngine._handle_signal | side=%s price=%.4f atr=%.4f balance=%.2f",
            side.value,
            price,
            atr,
            self._balance.free,
        )

        # Calculate SL/TP
        sl = self._risk_manager.calc_stop_loss(price, atr, side.value)
        tp = self._risk_manager.calc_take_profit(price, sl, side.value)
        size = self._risk_manager.position_size(self._balance.free, price, sl)

        if size <= 0:
            log.warning("STATE: Calculated order size is 0 or negative, skipping")
            log.debug("EXIT TradingEngine._handle_signal | size=%.6f <= 0, skip", size)
            return

        log.info(
            "STATE: Order size calculated: %.6f (balance: %.2f %s)",
            size,
            self._balance.free,
            self._balance.currency,
        )
        log.debug("ENTER TradingEngine._handle_signal | sl=%.4f tp=%.4f size=%.6f", sl, tp, size)

        order = OrderRequest(
            symbol=symbol,
            side=side,
            order_type=OrderType.MARKET,
            amount=size,
            stop_loss=sl,
            take_profit=tp,
            metadata={"strategy": signal.strategy_name, "signal": signal.to_dict()},
        )

        await self.event_bus.publish(
            Event(
                type=EventType.ORDER_NEW,
                data={"symbol": symbol, "side": side.value, "size": size, "sl": sl, "tp": tp},
                source="engine",
            )
        )

        result = await self._order_manager.submit(order)
        if result:
            log.info(
                "STATE: Order SUBMITTED — %s %s size=%.6f SL=%.4f TP=%.4f",
                side.value,
                symbol,
                size,
                sl,
                tp,
            )
            log.debug(
                "EXIT TradingEngine._handle_signal | SUBMITTED: %s %s size=%.6f SL=%.4f TP=%.4f",
                side.value,
                symbol,
                size,
                sl,
                tp,
            )
        else:
            log.debug("EXIT TradingEngine._handle_signal | submit returned None")

    async def _auto_select_symbols(self) -> list[str]:
        """Auto-select top symbols by volume/volatility."""
        log.debug("ENTER TradingEngine._auto_select_symbols | no params")
        if not self._exchange:
            log.debug("EXIT TradingEngine._auto_select_symbols | no exchange, return []")
            return []
        try:
            tickers = await self._exchange.fetch_tickers()
            log.debug("ENTER TradingEngine._auto_select_symbols | got %d tickers", len(tickers))
            candidates = []
            for sym, t in tickers.items():
                if not sym.endswith("/USDT"):
                    continue
                vol = t.get("quote_volume", 0) or 0
                if vol < 500_000:
                    continue
                pct = abs(t.get("change_pct", 0) or 0)
                candidates.append({"symbol": sym, "volume": vol, "volatility": pct})
            candidates.sort(key=lambda x: x["volume"] * x["volatility"], reverse=True)
            selected = [c["symbol"] for c in candidates[: self.config.trading.max_symbols]]
            log.debug("EXIT TradingEngine._auto_select_symbols | selected=%s", selected)
            return selected
        except Exception as e:
            log.error("Auto-select failed: %s", e)
            log.debug(
                "EXIT TradingEngine._auto_select_symbols | exception=%s: %s", type(e).__name__, e
            )
            return []

    def _register_handlers(self) -> None:
        """Register default event handlers."""
        log.debug("ENTER TradingEngine._register_handlers | no params")
        self.event_bus.subscribe(EventType.ORDER_FILLED, self._on_order_filled)
        self.event_bus.subscribe(EventType.POSITION_SL_HIT, self._on_sl_hit)
        self.event_bus.subscribe(EventType.POSITION_TP_HIT, self._on_tp_hit)
        log.debug("EXIT TradingEngine._register_handlers | done")

    async def _on_order_filled(self, event: Event) -> None:
        """Handle order fill events."""
        log.debug("ENTER TradingEngine._on_order_filled | event.data=%s", event.data)
        log.info("Order filled: %s", event.data)
        log.debug("EXIT TradingEngine._on_order_filled | done")

    async def _on_sl_hit(self, event: Event) -> None:
        """Handle stop loss hit."""
        log.debug("ENTER TradingEngine._on_sl_hit | event.data=%s", event.data)
        log.info("Stop loss hit: %s", event.data)
        log.debug("EXIT TradingEngine._on_sl_hit | done")

    async def _on_tp_hit(self, event: Event) -> None:
        """Handle take profit hit."""
        log.debug("ENTER TradingEngine._on_tp_hit | event.data=%s", event.data)
        log.info("Take profit hit: %s", event.data)
        log.debug("EXIT TradingEngine._on_tp_hit | done")

    @property
    def connected(self) -> bool:
        return (
            self._exchange is not None
            and hasattr(self._exchange, "_connected")
            and self._exchange._connected
        )

    @property
    def balance(self) -> BalanceInfo:
        return self._balance

    @property
    def daily_pnl(self) -> float:
        return getattr(self._position_manager, "_daily_pnl", 0.0) if self._position_manager else 0.0

    @property
    def total_pnl(self) -> float:
        return getattr(self._position_manager, "_total_pnl", 0.0) if self._position_manager else 0.0

    @property
    def trades_today(self) -> int:
        return getattr(self._position_manager, "_trades_today", 0) if self._position_manager else 0

    @property
    def open_positions(self) -> list:
        return []
