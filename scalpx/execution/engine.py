"""Advanced execution algorithms: TWAP, VWAP, Iceberg."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from scalpx.core.types import OrderRequest, OrderSide, OrderType, Order

logger = logging.getLogger("scalpx.execution")


class ExecutionEngine:
    """Handles advanced order execution algorithms."""

    def __init__(self, exchange: Any, config: dict[str, Any]) -> None:
        self.exchange = exchange
        self.config = config

    async def execute(
        self, request: OrderRequest, algorithm: str = "direct"
    ) -> Optional[Order]:
        """Route order through the specified execution algorithm."""
        if algorithm == "twap":
            return await self._twap(request)
        elif algorithm == "vwap_exec":
            return await self._vwap(request)
        elif algorithm == "iceberg":
            return await self._iceberg(request)
        else:
            return await self.exchange.place_order(request)

    async def _twap(self, request: OrderRequest) -> Optional[Order]:
        """Time-Weighted Average Price execution — split into equal time slices."""
        slices = self.config.get("twap", {}).get("slices", 5)
        interval = self.config.get("twap", {}).get("interval_seconds", 10)

        slice_amount = request.amount / slices
        last_order = None

        for i in range(slices):
            slice_request = OrderRequest(
                symbol=request.symbol,
                side=request.side,
                order_type=OrderType.MARKET,
                amount=slice_amount,
                reduce_only=request.reduce_only,
                strategy=request.strategy,
                reason=f"TWAP slice {i + 1}/{slices}",
                reason_code=f"TWAP_{i + 1}",
            )
            try:
                last_order = await self.exchange.place_order(slice_request)
                logger.info("TWAP slice %d/%d executed: %.4f", i + 1, slices, slice_amount)
            except Exception as e:
                logger.error("TWAP slice %d failed: %s", i + 1, e)

            if i < slices - 1:
                await asyncio.sleep(interval)

        return last_order

    async def _vwap(self, request: OrderRequest) -> Optional[Order]:
        """VWAP execution — size slices based on recent volume profile."""
        slices = self.config.get("twap", {}).get("slices", 5)

        try:
            trades = await self.exchange.get_recent_trades(request.symbol, limit=100)
            if not trades:
                return await self.exchange.place_order(request)

            total_volume = sum(t.amount for t in trades)
            volume_per_slice = total_volume / slices
            remaining = request.amount
            last_order = None

            for i in range(slices):
                # Calculate slice size proportional to volume
                if total_volume > 0:
                    slice_amount = min(request.amount * (volume_per_slice / total_volume), remaining)
                else:
                    slice_amount = request.amount / slices

                if slice_amount <= 0:
                    break

                slice_request = OrderRequest(
                    symbol=request.symbol,
                    side=request.side,
                    order_type=OrderType.MARKET,
                    amount=slice_amount,
                    reduce_only=request.reduce_only,
                    strategy=request.strategy,
                    reason=f"VWAP slice {i + 1}/{slices}",
                    reason_code=f"VWAP_{i + 1}",
                )
                last_order = await self.exchange.place_order(slice_request)
                remaining -= slice_amount
                await asyncio.sleep(2)

            return last_order

        except Exception as e:
            logger.error("VWAP execution failed: %s, falling back to market", e)
            return await self.exchange.place_order(request)

    async def _iceberg(self, request: OrderRequest) -> Optional[Order]:
        """Iceberg execution — only show a small portion of the order."""
        visible_pct = self.config.get("iceberg", {}).get("visible_percent", 20)

        visible_amount = request.amount * (visible_pct / 100)
        remaining = request.amount
        last_order = None

        while remaining > 0:
            slice_amount = min(visible_amount, remaining)
            slice_request = OrderRequest(
                symbol=request.symbol,
                side=request.side,
                order_type=OrderType.LIMIT,
                amount=slice_amount,
                price=request.price,
                reduce_only=request.reduce_only,
                strategy=request.strategy,
                reason=f"Iceberg (remaining: {remaining:.4f})",
                reason_code="ICEBERG",
            )
            try:
                last_order = await self.exchange.place_order(slice_request)
                remaining -= slice_amount
                # Wait for fill before next slice
                await asyncio.sleep(5)
            except Exception as e:
                logger.error("Iceberg slice failed: %s", e)
                break

        return last_order