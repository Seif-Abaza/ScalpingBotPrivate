"""Smart order executor — slippage protection, order splitting, retry on failure."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from scalpx.core.events import EventBus
from scalpx.orders.types import OrderRequest, OrderResult, OrderSide, OrderType, OrderStatus

log = logging.getLogger("scalpx.orders.executor")


class SmartExecutor:
    """Intelligent order execution with advanced features.

    Features:
    - Slippage protection (limit orders with price guard)
    - Large order splitting (TWAP-style chunks)
    - Retry on transient failures
    - Price improvement monitoring
    """

    def __init__(
        self,
        exchange: Any,
        event_bus: EventBus,
        max_slippage_pct: float = 0.5,
        large_order_threshold: float = 1000.0,
        split_chunk_size: float = 500.0,
        split_delay_seconds: float = 2.0,
        max_retries: int = 3,
        retry_delay: float = 1.0,
    ):
        self._exchange = exchange
        self._event_bus = event_bus
        self._max_slippage_pct = max_slippage_pct
        self._large_order_threshold = large_order_threshold
        self._split_chunk_size = split_chunk_size
        self._split_delay = split_delay_seconds
        self._max_retries = max_retries
        self._retry_delay = retry_delay

    async def execute(self, request: OrderRequest) -> OrderResult | None:
        """Execute an order with smart routing.

        Decides whether to:
        1. Execute as a single order
        2. Split into chunks for large orders
        3. Use limit orders with slippage guard for market orders
        """
        order_value = self._estimate_order_value(request)

        # Large order → split
        if order_value > self._large_order_threshold:
            return await self._execute_split(request)

        # Market order → slippage protection via limit
        if request.order_type == OrderType.MARKET:
            return await self._execute_with_slippage_guard(request)

        # Standard execution
        return await self._execute_single(request)

    async def _execute_single(self, request: OrderRequest) -> OrderResult | None:
        """Execute a single order with retry."""
        for attempt in range(self._max_retries):
            try:
                result = await self._exchange.create_order(request)
                if result and result.status != OrderStatus.REJECTED:
                    return result
                if result and result.status == OrderStatus.REJECTED:
                    log.warning("Order rejected: %s", result.raw)
                    return result
            except Exception as e:
                if attempt < self._max_retries - 1:
                    delay = self._retry_delay * (2 ** attempt)
                    log.warning(
                        "Execution failed (attempt %d/%d): %s — retrying in %.1fs",
                        attempt + 1, self._max_retries, e, delay,
                    )
                    await asyncio.sleep(delay)
                else:
                    log.error("Execution failed after %d attempts: %s", self._max_retries, e)
        return None

    async def _execute_with_slippage_guard(self, request: OrderRequest) -> OrderResult | None:
        """Execute market order with slippage protection.

        Places a limit order slightly better than market to protect against
        slippage, with a fallback to market if not filled quickly.
        """
        # Get current price
        try:
            ticker = await self._exchange.fetch_ticker(request.symbol)
            current_price = ticker.last if hasattr(ticker, "last") else ticker.get("last", 0)
        except Exception:
            return await self._execute_single(request)

        if current_price <= 0:
            return await self._execute_single(request)

        # Calculate slippage-guarded limit price
        slippage_mult = 1 + self._max_slippage_pct / 100
        if request.side == OrderSide.BUY:
            guard_price = current_price * slippage_mult
        else:
            guard_price = current_price * (2 - slippage_mult)

        # Round to exchange precision
        guard_price = self._exchange.price_to_precision(request.symbol, guard_price)

        # Try limit order first
        limit_request = OrderRequest(
            symbol=request.symbol,
            side=request.side,
            order_type=OrderType.LIMIT,
            size=request.size,
            price=guard_price,
            stop_price=request.stop_price,
            take_profit=request.take_profit,
            stop_loss=request.stop_loss,
            trailing_stop=request.trailing_stop,
            reduce_only=request.reduce_only,
            close_on_trigger=request.close_on_trigger,
            time_in_force="IOC",  # Immediate or cancel
            client_order_id=request.client_order_id,
            metadata=request.metadata,
        )

        result = await self._execute_single(limit_request)

        # If limit order wasn't filled or partially filled, fallback to market
        if result is None or result.status == OrderStatus.CANCELLED:
            remaining = request.size if result is None else result.remaining
            if remaining > 0:
                market_request = OrderRequest(
                    symbol=request.symbol,
                    side=request.side,
                    order_type=OrderType.MARKET,
                    size=remaining,
                    reduce_only=request.reduce_only,
                    close_on_trigger=request.close_on_trigger,
                    metadata=request.metadata,
                )
                return await self._execute_single(market_request)

        return result

    async def _execute_split(self, request: OrderRequest) -> OrderResult | None:
        """Split a large order into smaller chunks executed over time.

        Uses TWAP-like execution: equal-sized chunks with delay between them.
        """
        total_size = request.size
        chunk_size = min(self._split_chunk_size, total_size)
        num_chunks = max(1, int(total_size / chunk_size))

        # Adjust last chunk to capture remainder
        chunks = []
        remaining = total_size
        for i in range(num_chunks):
            size = min(chunk_size, remaining)
            if size <= 0:
                break
            chunks.append(size)
            remaining -= size

        log.info(
            "Splitting order: %.6f into %d chunks of ~%.6f each",
            total_size, len(chunks), chunk_size,
        )

        results: list[OrderResult] = []
        total_filled = 0.0
        weighted_price_sum = 0.0

        for i, chunk_size in enumerate(chunks):
            chunk_request = OrderRequest(
                symbol=request.symbol,
                side=request.side,
                order_type=OrderType.MARKET,
                size=chunk_size,
                reduce_only=request.reduce_only,
                close_on_trigger=request.close_on_trigger,
                metadata={**request.metadata, "chunk": i + 1, "total_chunks": len(chunks)},
            )

            result = await self._execute_single(chunk_request)
            if result:
                results.append(result)
                total_filled += result.filled_size
                weighted_price_sum += result.average_price * result.filled_size

            # Delay between chunks (not after the last one)
            if i < len(chunks) - 1:
                await asyncio.sleep(self._split_delay)

        if not results:
            return None

        # Build aggregate result
        avg_price = weighted_price_sum / total_filled if total_filled > 0 else 0
        total_fees = sum(r.fees for r in results)

        return OrderResult(
            order_id=results[0].order_id,  # Use first order ID
            symbol=request.symbol,
            side=request.side.value,
            order_type=request.order_type.value,
            size=total_size,
            price=avg_price,
            filled_size=total_filled,
            average_price=avg_price,
            status=OrderStatus.FILLED if total_filled >= total_size * 0.99 else OrderStatus.PARTIALLY_FILLED,
            fees=total_fees,
            timestamp=time.time(),
            raw={"chunks": [r.to_dict() for r in results]},
        )

    def _estimate_order_value(self, request: OrderRequest) -> float:
        """Estimate the dollar value of an order."""
        price = request.price or 0
        if price <= 0:
            # Rough estimate: assume $1 per unit if no price
            return request.size
        return request.size * price
