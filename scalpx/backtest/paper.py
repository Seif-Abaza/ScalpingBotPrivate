"""Paper trading mode — same pipeline as live, but no real orders."""

from __future__ import annotations

import logging
import time
from typing import Any

from scalpx.core.events import Event, EventBus, EventType
from scalpx.core.types import Direction, OrderSide, OrderType, OrderRequest, OrderResult, OrderStatus

log = logging.getLogger("scalpx.backtest.paper")


class PaperTrader:
    """Paper trading simulator.

    Simulates order execution with configurable latency, slippage, and fill
    rates. Uses the same EventBus for event-driven integration.
    """

    def __init__(
        self,
        event_bus: EventBus,
        initial_balance: float = 1000.0,
        fees_pct: float = 0.1,
        slippage_pct: float = 0.05,
        fill_rate: float = 1.0,  # 1.0 = always fill, 0.95 = 95% fill rate
        latency_ms: float = 0.0,
    ):
        self._event_bus = event_bus
        self._initial_balance = initial_balance
        self._fees_pct = fees_pct / 100
        self._slippage_pct = slippage_pct / 100
        self._fill_rate = fill_rate
        self._latency_ms = latency_ms

        # State
        self._balance = initial_balance
        self._positions: dict[str, dict[str, Any]] = {}
        self._order_counter = 0
        self._trade_history: list[dict[str, Any]] = []
        self._order_history: list[OrderResult] = []
        self._current_prices: dict[str, float] = {}

    @property
    def balance(self) -> float:
        return self._balance

    @property
    def positions(self) -> dict[str, dict[str, Any]]:
        return dict(self._positions)

    @property
    def equity(self) -> float:
        """Balance + unrealized PnL."""
        unrealized = sum(p.get("unrealized_pnl", 0) for p in self._positions.values())
        return self._balance + unrealized

    def update_price(self, symbol: str, price: float) -> None:
        """Update current price for a symbol."""
        self._current_prices[symbol] = price
        # Update position PnL
        if symbol in self._positions:
            pos = self._positions[symbol]
            if pos["side"] == "long":
                pos["unrealized_pnl"] = (price - pos["entry_price"]) * pos["size"]
            else:
                pos["unrealized_pnl"] = (pos["entry_price"] - price) * pos["size"]
            pos["current_price"] = price

    async def execute_order(self, request: OrderRequest) -> OrderResult | None:
        """Simulate order execution."""
        import asyncio
        import random

        self._order_counter += 1
        order_id = f"PAPER-{self._order_counter:06d}"

        # Simulate latency
        if self._latency_ms > 0:
            await asyncio.sleep(self._latency_ms / 1000)

        # Check fill rate
        if random.random() > self._fill_rate:
            result = OrderResult(
                order_id=order_id,
                symbol=request.symbol,
                side=request.side.value,
                order_type=request.order_type.value,
                size=request.size,
                status=OrderStatus.REJECTED,
                timestamp=time.time(),
            )
            self._order_history.append(result)
            log.info("Paper order rejected (fill rate): %s", order_id)
            return result

        # Get price
        price = self._current_prices.get(request.symbol, request.price or 0)
        if price <= 0:
            result = OrderResult(
                order_id=order_id,
                symbol=request.symbol,
                side=request.side.value,
                order_type=request.order_type.value,
                size=request.size,
                status=OrderStatus.REJECTED,
                timestamp=time.time(),
            )
            self._order_history.append(result)
            return result

        # Apply slippage
        if request.side == OrderSide.BUY:
            fill_price = price * (1 + self._slippage_pct)
        else:
            fill_price = price * (1 - self._slippage_pct)

        # Calculate fee
        fee = request.size * fill_price * self._fees_pct

        # Handle position
        await self._process_fill(request, fill_price, fee)

        result = OrderResult(
            order_id=order_id,
            symbol=request.symbol,
            side=request.side.value,
            order_type=request.order_type.value,
            size=request.size,
            price=fill_price,
            filled_size=request.size,
            average_price=fill_price,
            status=OrderStatus.FILLED,
            fees=fee,
            timestamp=time.time(),
        )
        self._order_history.append(result)

        # Publish events
        await self._event_bus.publish(Event(
            type=EventType.ORDER_FILLED,
            data=result.to_dict(),
            source="paper_trader",
        ))

        return result

    async def _process_fill(self, request: OrderRequest, fill_price: float, fee: float) -> None:
        """Process a fill — update positions and balance."""
        symbol = request.symbol
        side = "long" if request.side == OrderSide.BUY else "short"

        self._balance -= fee

        if symbol in self._positions:
            existing = self._positions[symbol]
            if existing["side"] == side:
                # Add to position
                total_cost = existing["entry_price"] * existing["size"] + fill_price * request.size
                existing["size"] += request.size
                existing["entry_price"] = total_cost / existing["size"]
                existing["fees"] += fee
            else:
                # Close and potentially reverse
                pnl = self._calc_pnl(existing, fill_price)
                self._balance += pnl + existing["entry_price"] * existing["size"]

                self._trade_history.append({
                    "symbol": symbol,
                    "side": existing["side"],
                    "entry_price": existing["entry_price"],
                    "exit_price": fill_price,
                    "size": existing["size"],
                    "pnl": pnl,
                    "fees": existing["fees"] + fee,
                    "timestamp": time.time(),
                })

                await self._event_bus.publish(Event(
                    type=EventType.POSITION_CLOSED,
                    data={"symbol": symbol, "side": existing["side"], "pnl": pnl},
                    source="paper_trader",
                ))

                del self._positions[symbol]
        else:
            # New position
            self._positions[symbol] = {
                "side": side,
                "entry_price": fill_price,
                "current_price": fill_price,
                "size": request.size,
                "unrealized_pnl": 0.0,
                "fees": fee,
                "opened_at": time.time(),
                "stop_loss": request.stop_loss,
                "take_profit": request.take_profit,
            }
            self._balance -= fill_price * request.size

            await self._event_bus.publish(Event(
                type=EventType.POSITION_OPENED,
                data={"symbol": symbol, "side": side, "entry_price": fill_price, "size": request.size},
                source="paper_trader",
            ))

    def _calc_pnl(self, position: dict[str, Any], exit_price: float) -> float:
        """Calculate PnL for a position."""
        if position["side"] == "long":
            return (exit_price - position["entry_price"]) * position["size"] - position["fees"]
        return (position["entry_price"] - exit_price) * position["size"] - position["fees"]

    def get_trade_history(self) -> list[dict[str, Any]]:
        return list(self._trade_history)

    def get_stats(self) -> dict[str, Any]:
        total_trades = len(self._trade_history)
        wins = sum(1 for t in self._trade_history if t["pnl"] > 0)
        total_pnl = sum(t["pnl"] for t in self._trade_history)

        return {
            "balance": self._balance,
            "equity": self.equity,
            "initial_balance": self._initial_balance,
            "total_pnl": total_pnl,
            "return_pct": (self.equity - self._initial_balance) / self._initial_balance * 100,
            "open_positions": len(self._positions),
            "total_trades": total_trades,
            "wins": wins,
            "losses": total_trades - wins,
            "win_rate": wins / total_trades if total_trades > 0 else 0.0,
        }
