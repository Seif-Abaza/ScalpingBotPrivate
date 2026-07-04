"""Advanced execution algorithms — TWAP, VWAP, Iceberg orders."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any
from dataclasses import dataclass, field

from scalpx.core.events import EventBus
from scalpx.orders.types import OrderRequest, OrderResult, OrderSide, OrderType, OrderStatus

log = logging.getLogger("scalpx.execution.algorithms")


@dataclass
class AlgoOrderResult:
    """Result from an algorithmic execution."""
    orders: list[OrderResult] = field(default_factory=list)
    total_filled: float = 0.0
    average_price: float = 0.0
    total_fees: float = 0.0
    elapsed_seconds: float = 0.0

    @property
    def success(self) -> bool:
        return self.total_filled > 0


class TWAPExecutor:
    """Time-Weighted Average Price execution.

    Splits a large order into equal-sized chunks executed at regular intervals
    to minimize market impact.
    """

    def __init__(
        self,
        exchange: Any,
        event_bus: EventBus,
        num_slices: int = 5,
        interval_seconds: float = 10.0,
        max_slippage_pct: float = 1.0,
    ):
        self._exchange = exchange
        self._event_bus = event_bus
        self._num_slices = num_slices
        self._interval = interval_seconds
        self._max_slippage_pct = max_slippage_pct

    async def execute(
        self,
        symbol: str,
        side: OrderSide,
        total_size: float,
        price_limit: float | None = None,
        reduce_only: bool = False,
    ) -> AlgoOrderResult:
        """Execute TWAP.

        Args:
            symbol: Trading pair
            side: Buy or sell
            total_size: Total size to execute
            price_limit: Maximum price (buy) or minimum price (sell)
            reduce_only: Whether this is a reduce-only order

        Returns:
            AlgoOrderResult with execution details
        """
        start = time.time()
        slice_size = total_size / self._num_slices
        result = AlgoOrderResult()

        log.info(
            "TWAP: %s %s %.6f in %d slices of %.6f every %.1fs",
            side.value, symbol, total_size, self._num_slices, slice_size, self._interval,
        )

        for i in range(self._num_slices):
            # Last slice gets any remainder
            current_size = slice_size if i < self._num_slices - 1 else total_size - result.total_filled
            if current_size <= 0:
                break

            # Price check
            if price_limit:
                current_price = await self._get_price(symbol)
                if current_price > 0:
                    if side == OrderSide.BUY and current_price > price_limit * (1 + self._max_slippage_pct / 100):
                        log.warning("TWAP: price %.4f exceeds limit %.4f, skipping slice", current_price, price_limit)
                        continue
                    if side == OrderSide.SELL and current_price < price_limit * (1 - self._max_slippage_pct / 100):
                        log.warning("TWAP: price %.4f below limit %.4f, skipping slice", current_price, price_limit)
                        continue

            # Execute slice
            request = OrderRequest(
                symbol=symbol,
                side=side,
                order_type=OrderType.MARKET,
                size=current_size,
                reduce_only=reduce_only,
                metadata={"algo": "twap", "slice": i + 1, "total_slices": self._num_slices},
            )

            try:
                order_result = await self._exchange.create_order(request)
                if order_result:
                    result.orders.append(order_result)
                    result.total_filled += order_result.filled_size
                    result.total_fees += order_result.fees
            except Exception as e:
                log.error("TWAP slice %d failed: %s", i + 1, e)

            # Wait before next slice (not after the last)
            if i < self._num_slices - 1:
                await asyncio.sleep(self._interval)

        # Calculate weighted average price
        if result.total_filled > 0:
            weighted_sum = sum(r.average_price * r.filled_size for r in result.orders if r.filled_size > 0)
            result.average_price = weighted_sum / result.total_filled

        result.elapsed_seconds = time.time() - start

        log.info(
            "TWAP complete: filled=%.6f avg=%.4f fees=%.4f time=%.1fs",
            result.total_filled, result.average_price, result.total_fees, result.elapsed_seconds,
        )

        return result

    async def _get_price(self, symbol: str) -> float:
        try:
            ticker = await self._exchange.fetch_ticker(symbol)
            return ticker.last if hasattr(ticker, "last") else ticker.get("last", 0)
        except Exception:
            return 0.0


class VWAPExecutor:
    """Volume-Weighted Average Price execution.

    Distributes order slices proportional to expected volume profile
    to match the VWAP benchmark.
    """

    def __init__(
        self,
        exchange: Any,
        event_bus: EventBus,
        num_slices: int = 10,
        interval_seconds: float = 5.0,
        participation_rate: float = 0.05,  # Max 5% of expected volume per slice
    ):
        self._exchange = exchange
        self._event_bus = event_bus
        self._num_slices = num_slices
        self._interval = interval_seconds
        self._participation_rate = participation_rate

    async def execute(
        self,
        symbol: str,
        side: OrderSide,
        total_size: float,
        reduce_only: bool = False,
    ) -> AlgoOrderResult:
        """Execute VWAP.

        Uses volume profile to determine slice sizes. Falls back to TWAP
        if volume data is unavailable.
        """
        start = time.time()
        result = AlgoOrderResult()

        # Fetch recent volume data for volume profile
        volume_profile = await self._estimate_volume_profile(symbol)

        if not volume_profile:
            log.info("VWAP: no volume data, falling back to TWAP")
            twap = TWAPExecutor(self._exchange, self._event_bus, self._num_slices, self._interval)
            return await twap.execute(symbol, side, total_size, reduce_only=reduce_only)

        # Normalize volume profile
        total_vol = sum(volume_profile)
        if total_vol <= 0:
            volume_profile = [1.0 / self._num_slices] * self._num_slices
        else:
            volume_profile = [v / total_vol for v in volume_profile]

        log.info(
            "VWAP: %s %s %.6f in %d slices (volume-weighted)",
            side.value, symbol, total_size, len(volume_profile),
        )

        for i, vol_weight in enumerate(volume_profile):
            slice_size = total_size * vol_weight
            if slice_size <= 0:
                continue

            # Cap at participation rate
            max_size = await self._get_max_size(symbol, self._participation_rate)
            if max_size > 0:
                slice_size = min(slice_size, max_size)

            request = OrderRequest(
                symbol=symbol,
                side=side,
                order_type=OrderType.MARKET,
                size=slice_size,
                reduce_only=reduce_only,
                metadata={"algo": "vwap", "slice": i + 1, "vol_weight": vol_weight},
            )

            try:
                order_result = await self._exchange.create_order(request)
                if order_result:
                    result.orders.append(order_result)
                    result.total_filled += order_result.filled_size
                    result.total_fees += order_result.fees
            except Exception as e:
                log.error("VWAP slice %d failed: %s", i + 1, e)

            if i < len(volume_profile) - 1:
                await asyncio.sleep(self._interval)

        if result.total_filled > 0:
            weighted_sum = sum(r.average_price * r.filled_size for r in result.orders if r.filled_size > 0)
            result.average_price = weighted_sum / result.total_filled

        result.elapsed_seconds = time.time() - start
        return result

    async def _estimate_volume_profile(self, symbol: str) -> list[float]:
        """Estimate volume profile from recent OHLCV data."""
        try:
            df = await self._exchange.fetch_ohlcv(symbol, "1m", self._num_slices)
            if df is not None and "volume" in df.columns:
                return df["volume"].tolist()[-self._num_slices:]
        except Exception as e:
            log.debug("VWAP: volume profile estimation failed: %s", e)
        return []

    async def _get_max_size(self, symbol: str, participation_rate: float) -> float:
        """Calculate max size based on participation rate."""
        try:
            ticker = await self._exchange.fetch_ticker(symbol)
            volume = ticker.volume if hasattr(ticker, "volume") else ticker.get("volume", 0)
            return volume * participation_rate / self._num_slices
        except Exception:
            return 0.0


class IcebergExecutor:
    """Iceberg order execution.

    Shows only a small portion of the total order to the market at a time,
    replenishing as each slice fills.
    """

    def __init__(
        self,
        exchange: Any,
        event_bus: EventBus,
        visible_size: float = 0.0,
        visible_pct: float = 10.0,  # Show 10% of total
        price_offset_pct: float = 0.1,  # Place slightly inside the spread
        refresh_seconds: float = 5.0,
        max_attempts: int = 50,
    ):
        self._exchange = exchange
        self._event_bus = event_bus
        self._visible_size = visible_size
        self._visible_pct = visible_pct
        self._price_offset = price_offset_pct
        self._refresh_seconds = refresh_seconds
        self._max_attempts = max_attempts

    async def execute(
        self,
        symbol: str,
        side: OrderSide,
        total_size: float,
        price_limit: float | None = None,
        reduce_only: bool = False,
    ) -> AlgoOrderResult:
        """Execute iceberg order.

        Places visible portion as a limit order, waits for fill,
        then replenishes until total is filled.
        """
        start = time.time()
        result = AlgoOrderResult()

        # Calculate visible size
        if self._visible_size > 0:
            visible = self._visible_size
        else:
            visible = total_size * self._visible_pct / 100

        visible = max(visible, 0.001)  # Minimum size
        remaining = total_size
        attempt = 0

        log.info(
            "Iceberg: %s %s total=%.6f visible=%.6f",
            side.value, symbol, total_size, visible,
        )

        while remaining > 0 and attempt < self._max_attempts:
            attempt += 1
            current_size = min(visible, remaining)

            # Get current price for limit order
            current_price = await self._get_price(symbol)
            if current_price <= 0:
                await asyncio.sleep(self._refresh_seconds)
                continue

            # Price limit check
            if price_limit:
                if side == OrderSide.BUY and current_price > price_limit:
                    log.warning("Iceberg: price %.4f exceeds limit %.4f", current_price, price_limit)
                    break
                if side == OrderSide.SELL and current_price < price_limit:
                    log.warning("Iceberg: price %.4f below limit %.4f", current_price, price_limit)
                    break

            # Place limit order slightly better than market
            if side == OrderSide.BUY:
                order_price = current_price * (1 + self._price_offset / 100)
            else:
                order_price = current_price * (1 - self._price_offset / 100)

            order_price = self._exchange.price_to_precision(symbol, order_price)

            request = OrderRequest(
                symbol=symbol,
                side=side,
                order_type=OrderType.LIMIT,
                size=current_size,
                price=order_price,
                reduce_only=reduce_only,
                time_in_force="GTC",
                metadata={"algo": "iceberg", "attempt": attempt},
            )

            try:
                order_result = await self._exchange.create_order(request)
                if order_result:
                    if order_result.status == OrderStatus.FILLED:
                        result.orders.append(order_result)
                        result.total_filled += order_result.filled_size
                        result.total_fees += order_result.fees
                        remaining -= order_result.filled_size
                    elif order_result.status == OrderStatus.PARTIALLY_FILLED:
                        result.orders.append(order_result)
                        result.total_filled += order_result.filled_size
                        result.total_fees += order_result.fees
                        remaining -= order_result.filled_size
                        # Cancel remaining and retry
                        await self._exchange.cancel_order(order_result.order_id, symbol)
                    else:
                        # Cancel unfilled order
                        await self._exchange.cancel_order(order_result.order_id, symbol)
                        await asyncio.sleep(self._refresh_seconds)
            except Exception as e:
                log.error("Iceberg attempt %d failed: %s", attempt, e)
                await asyncio.sleep(self._refresh_seconds)

        if result.total_filled > 0:
            weighted_sum = sum(r.average_price * r.filled_size for r in result.orders if r.filled_size > 0)
            result.average_price = weighted_sum / result.total_filled

        result.elapsed_seconds = time.time() - start

        log.info(
            "Iceberg complete: filled=%.6f/%.6f avg=%.4f attempts=%d",
            result.total_filled, total_size, result.average_price, attempt,
        )

        return result

    async def _get_price(self, symbol: str) -> float:
        try:
            ticker = await self._exchange.fetch_ticker(symbol)
            return ticker.last if hasattr(ticker, "last") else ticker.get("last", 0)
        except Exception:
            return 0.0
