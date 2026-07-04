"""Main trading engine — orchestrates all components."""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from scalpx.core.container import Container
from scalpx.core.events import (
    EventBus,
    Event,
    EventType,
    FillEvent,
    MarketEvent,
    OrderEvent,
    PositionEvent,
    RiskEvent,
    SignalEvent,
)
from scalpx.core.registry import PluginRegistry, registry
from scalpx.core.types import (
    Balance,
    OHLCV,
    Order,
    OrderRequest,
    OrderSide,
    OrderStatus,
    OrderType,
    Position,
    PositionSide,
    Signal,
    Ticker,
)

logger = logging.getLogger("scalpx.engine")


class TradingEngine:
    """Main trading engine coordinating all framework components."""

    def __init__(self, config: dict[str, Any], container: Optional[Container] = None) -> None:
        self.config = config
        self.container = container or Container()
        self.event_bus = EventBus()
        self.registry = registry
        self.running = False
        self._tasks: list[asyncio.Task] = []
        self._start_time: Optional[datetime] = None

        # Core state
        self.positions: dict[str, Position] = {}
        self.open_orders: dict[str, Order] = {}
        self.balances: dict[str, Balance] = {}
        self.latest_tickers: dict[str, Ticker] = {}
        self.latest_candles: dict[str, dict[str, list[OHLCV]]] = {}

        # Component references (set during initialize)
        self._exchange: Any = None
        self._strategy: Any = None
        self._risk_manager: Any = None
        self._order_manager: Any = None
        self._position_manager: Any = None
        self._data_feed: Any = None
        self._notification_manager: Any = None
        self._database: Any = None

        # Register event handlers
        self._register_handlers()

    def _register_handlers(self) -> None:
        """Register core engine event handlers."""
        self.event_bus.subscribe(EventType.FILL, self._on_fill)
        self.event_bus.subscribe(EventType.ORDER_UPDATE, self._on_order_update)
        self.event_bus.subscribe(EventType.POSITION_UPDATE, self._on_position_update)
        self.event_bus.subscribe(EventType.RISK_ALERT, self._on_risk_alert)
        self.event_bus.subscribe(EventType.ERROR, self._on_error)

    async def initialize(self) -> None:
        """Initialize all components."""
        from scalpx.exchange.factory import ExchangeFactory
        from scalpx.risk.manager import RiskManager
        from scalpx.orders.manager import OrderManager
        from scalpx.position.manager import PositionManager
        from scalpx.data.feed import DataFeed
        from scalpx.notifications.manager import NotificationManager
        from scalpx.database.repository import DatabaseRepository
        from scalpx.strategies.base import load_strategy

        logger.info("Initializing SCALPX Engine v3.0...")

        # Database
        db_config = self.config.get("database", {})
        self._database = DatabaseRepository(db_config)
        await self._database.initialize()
        self.container.register("database", self._database)

        # Exchange
        exc_config = self.config.get("exchange", {})
        self._exchange = ExchangeFactory.create(exc_config)
        await self._exchange.initialize()
        self.container.register("exchange", self._exchange)

        # Set leverage and margin mode
        trading = self.config.get("trading", {})
        for symbol in trading.get("symbols", []):
            try:
                await self._exchange.set_leverage(
                    symbol, trading.get("leverage", 1)
                )
                await self._exchange.set_margin_mode(
                    symbol, trading.get("margin_mode", "isolated")
                )
            except Exception as e:
                err_str = str(e).lower()
                # Bybit returns "not modified" for already-set values — safe to ignore
                if "not modified" in err_str or "110043" in err_str:
                    logger.debug("Config for %s already up to date", symbol)
                else:
                    logger.warning("Could not configure %s: %s", symbol, e)

        # Risk manager
        risk_config = self.config.get("risk", {})
        self._risk_manager = RiskManager(risk_config, self.event_bus)
        self.container.register("risk_manager", self._risk_manager)

        # Order manager
        order_config = self.config.get("orders", {})
        retry_config = self.config.get("execution", {}).get("retry", {})
        self._order_manager = OrderManager(
            order_config, self._exchange, self.event_bus, retry_config
        )
        self.container.register("order_manager", self._order_manager)

        # Position manager
        pos_config = self.config.get("position", {})
        self._position_manager = PositionManager(
            pos_config, self._exchange, self.event_bus
        )
        self.container.register("position_manager", self._position_manager)

        # Data feed
        data_config = self.config.get("exchange", {})
        self._data_feed = DataFeed(
            self._exchange, self.event_bus, trading.get("symbols", []),
            trading.get("timeframes", ["1m"]),
        )
        self.container.register("data_feed", self._data_feed)

        # Notifications
        notif_config = self.config.get("notifications", {})
        self._notification_manager = NotificationManager(notif_config, self.event_bus)
        self.container.register("notifications", self._notification_manager)

        # Strategy
        strat_config = self.config.get("strategy", {})
        active_name = strat_config.get("active", "percentage_trigger")
        strat_params = strat_config.get(active_name, strat_config.get("params", {}))

        self._strategy = load_strategy(
            active_name,
            params=strat_params,
            event_bus=self.event_bus,
            exchange=self._exchange,
            risk_manager=self._risk_manager,
        )
        self.container.register("strategy", self._strategy)

        # Wire up strategy to receive events
        self.event_bus.subscribe(EventType.TICKER, self._strategy.on_market_data)
        self.event_bus.subscribe(EventType.OHLCV, self._strategy.on_market_data)

        logger.info("Engine initialized. Strategy: %s", active_name)
        await self.event_bus.publish(Event(
            event_type=EventType.ENGINE_START,
            data={"strategy": active_name, "symbols": trading.get("symbols", [])},
            source="engine",
        ))

    async def start(self) -> None:
        """Start the trading engine."""
        if self.running:
            logger.warning("Engine already running")
            return

        self.running = True
        self._start_time = datetime.now(timezone.utc)
        logger.info("Starting SCALPX Engine...")

        # Start data feed
        self._tasks.append(asyncio.create_task(self._data_feed.start()))

        # Start strategy loop
        self._tasks.append(asyncio.create_task(self._strategy_loop()))

        # Start position management loop
        self._tasks.append(asyncio.create_task(self._position_loop()))

        # Start heartbeat
        self._tasks.append(asyncio.create_task(self._heartbeat_loop()))

        logger.info("Engine started successfully")

    async def stop(self) -> None:
        """Gracefully stop the engine."""
        logger.info("Stopping SCALPX Engine...")
        self.running = False

        # Cancel all tasks
        for task in self._tasks:
            task.cancel()

        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

        # Stop data feed
        if self._data_feed:
            await self._data_feed.stop()

        # Close exchange connections
        if self._exchange:
            await self._exchange.close()

        # Close database
        if self._database:
            await self._database.close()

        await self.event_bus.publish(Event(
            event_type=EventType.ENGINE_STOP,
            data={"uptime": str(datetime.now(timezone.utc) - self._start_time) if self._start_time else "N/A"},
            source="engine",
        ))
        logger.info("Engine stopped")

    async def _strategy_loop(self) -> None:
        """Main strategy evaluation loop."""
        symbols = self.config.get("trading", {}).get("symbols", [])
        while self.running:
            try:
                for symbol in symbols:
                    # Check risk before processing
                    can_trade, reason = await self._risk_manager.can_trade(symbol)
                    if not can_trade:
                        continue

                    # Strategy evaluation happens via event handlers
                    # but we also do a periodic explicit tick
                    await self._strategy.on_tick(symbol)

                await asyncio.sleep(1)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Strategy loop error: %s", e, exc_info=True)
                await self.event_bus.publish(Event(
                    event_type=EventType.ERROR,
                    data={"error": str(e), "component": "strategy_loop"},
                    source="engine",
                ))
                await asyncio.sleep(5)

    async def _position_loop(self) -> None:
        """Periodic position management (trailing stops, breakeven, etc.)."""
        while self.running:
            try:
                for symbol, position in list(self.positions.items()):
                    await self._position_manager.update_position(position)

                    # Check partial TP
                    if self.config.get("position", {}).get("partial_tp", {}).get("enabled"):
                        await self._position_manager.check_partial_tp(position)

                    # Check trailing stop
                    if self.config.get("position", {}).get("trailing_stop", {}).get("enabled"):
                        await self._position_manager.check_trailing_stop(position)

                    # Check breakeven
                    if self.config.get("position", {}).get("breakeven", {}).get("enabled"):
                        await self._position_manager.check_breakeven(position)

                    # Check position timeout
                    timeout = self.config.get("risk", {}).get("position_timeout_minutes", 0)
                    if timeout > 0:
                        await self._risk_manager.check_position_timeout(position, timeout)

                await asyncio.sleep(5)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Position loop error: %s", e, exc_info=True)
                await asyncio.sleep(5)

    async def _heartbeat_loop(self) -> None:
        """Periodic heartbeat."""
        while self.running:
            try:
                await self.event_bus.publish(Event(
                    event_type=EventType.HEARTBEAT,
                    data={
                        "positions": len(self.positions),
                        "open_orders": len(self.open_orders),
                        "running": self.running,
                    },
                    source="engine",
                ))
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(30)

    # ── Event handlers ────────────────────────────────────

    async def _on_fill(self, event: Event) -> None:
        """Handle fill events — update positions and notify."""
        if isinstance(event, FillEvent) and event.order:
            order = event.order
            logger.info(
                "FILL: %s %s %.4f @ %.2f (fee: %.4f)",
                order.side.value, order.symbol, event.fill_amount,
                event.fill_price, event.fee,
            )
            # Persist to database
            if self._database:
                await self._database.save_order(order)

    async def _on_order_update(self, event: Event) -> None:
        """Handle order updates."""
        if isinstance(event, OrderEvent) and event.order:
            order = event.order
            self.open_orders[order.client_order_id] = order
            if order.status in (OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED):
                self.open_orders.pop(order.client_order_id, None)

    async def _on_position_update(self, event: Event) -> None:
        """Handle position updates."""
        if isinstance(event, PositionEvent) and event.position:
            pos = event.position
            if pos.size == 0:
                self.positions.pop(pos.symbol, None)
            else:
                self.positions[pos.symbol] = pos

    async def _on_risk_alert(self, event: Event) -> None:
        """Handle risk alerts."""
        if isinstance(event, RiskEvent):
            logger.warning("RISK ALERT [%s]: %s", event.reason_code, event.message)
            if event.level == "critical":
                logger.critical("CRITICAL RISK — Triggering kill switch")
                await self._risk_manager.activate_kill_switch()

    async def _on_error(self, event: Event) -> None:
        """Handle error events."""
        logger.error("Engine error event: %s", event.data)

    # ── Utility methods ───────────────────────────────────

    async def place_order(self, request: OrderRequest) -> Optional[Order]:
        """High-level order placement with risk checks."""
        # Risk check
        allowed, reason = await self._risk_manager.check_order(request)
        if not allowed:
            logger.warning("Order rejected by risk: %s — %s", request.symbol, reason)
            return None

        return await self._order_manager.place_order(request)

    async def get_balance(self, currency: str = "USDT") -> Balance:
        """Get balance for a currency."""
        balance = await self._exchange.get_balance(currency)
        self.balances[currency] = balance
        return balance

    async def sync_positions(self) -> None:
        """Sync positions from exchange."""
        positions = await self._exchange.get_positions()
        for pos in positions:
            if pos.size != 0:
                self.positions[pos.symbol] = pos
            else:
                self.positions.pop(pos.symbol, None)

    def get_status(self) -> dict[str, Any]:
        """Get engine status summary."""
        return {
            "running": self.running,
            "uptime": str(datetime.now(timezone.utc) - self._start_time) if self._start_time else "N/A",
            "positions": {s: {
                "side": p.side.value,
                "size": p.size,
                "entry": p.entry_price,
                "mark": p.mark_price,
                "pnl": p.unrealized_pnl,
                "pnl_pct": p.pnl_percent,
            } for s, p in self.positions.items()},
            "open_orders": len(self.open_orders),
            "balances": {c: b.available for c, b in self.balances.items()},
            "strategy": self.config.get("strategy", {}).get("active", "unknown"),
        }