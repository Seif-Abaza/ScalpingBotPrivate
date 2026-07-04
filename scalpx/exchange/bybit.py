"""Bybit exchange adapter using pybit v5+."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Optional
from concurrent.futures import ThreadPoolExecutor

from pybit.unified_trading import HTTP, WebSocket

from scalpx.exchange.base import BaseExchange
from scalpx.core.types import (
    Balance, MarginMode, OHLCV, Order, OrderRequest, OrderSide,
    OrderStatus, OrderType, Position, PositionSide, Ticker, TimeInForce, Trade,
)

logger = logging.getLogger("scalpx.exchange.bybit")

_executor = ThreadPoolExecutor(max_workers=4)


def _map_order_type(order_type: OrderType) -> str:
    mapping = {
        OrderType.MARKET: "Market",
        OrderType.LIMIT: "Limit",
        OrderType.STOP: "Stop",
        OrderType.STOP_MARKET: "Market",
        OrderType.TAKE_PROFIT: "Limit",
        OrderType.TAKE_PROFIT_MARKET: "Market",
        OrderType.TRAILING_STOP: "Market",
    }
    return mapping.get(order_type, "Market")


def _map_status(status: str) -> OrderStatus:
    mapping = {
        "New": OrderStatus.OPEN,
        "PartiallyFilled": OrderStatus.PARTIALLY_FILLED,
        "Untriggered": OrderStatus.OPEN,
        "Filled": OrderStatus.FILLED,
        "Cancelled": OrderStatus.CANCELLED,
        "Rejected": OrderStatus.REJECTED,
        "Deactivated": OrderStatus.CANCELLED,
    }
    return mapping.get(status, OrderStatus.PENDING)


class BybitExchange(BaseExchange):
    """Bybit Unified Trading API adapter."""

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self._client: Optional[HTTP] = None
        self._ws_public: Optional[WebSocket] = None
        self._ws_private: Optional[WebSocket] = None
        self._category = config.get("default_type", "linear")

    async def initialize(self) -> None:
        api_key = self.config.get("api_key", "")
        api_secret = self.config.get("api_secret", "")

        self._client = HTTP(
            testnet=self.testnet,
            api_key=api_key,
            api_secret=api_secret,
            recv_window=self.config.get("recv_window", 5000),
        )

        try:
            result = self._client.get_server_time()
            if result.get("retCode") == 0:
                logger.info("Connected to Bybit %s", "TESTNET" if self.testnet else "MAINNET")
            else:
                raise ConnectionError(f"Bybit server error: {result.get('retMsg')}")
        except Exception as e:
            logger.error("Failed to connect to Bybit: %s", e)
            raise

        logger.info("Bybit exchange initialized (category=%s)", self._category)

    async def close(self) -> None:
        if self._ws_public:
            self._ws_public.exit()
        if self._ws_private:
            self._ws_private.exit()
        logger.info("Bybit connections closed")

    def _run_sync(self, func, *args, **kwargs) -> Any:
        """Run synchronous pybit call in thread pool."""
        loop = asyncio.get_event_loop()
        return loop.run_in_executor(_executor, lambda: func(*args, **kwargs))

    # ── Market Data ───────────────────────────────────────

    async def get_ticker(self, symbol: str) -> Ticker:
        result = await self._run_sync(
            self._client.get_tickers, category=self._category, symbol=symbol
        )
        t = result.get("result", {}).get("list", [{}])[0]
        return Ticker(
            symbol=symbol,
            timestamp=datetime.now(timezone.utc),
            bid=float(t.get("bid1Price", 0)),
            ask=float(t.get("ask1Price", 0)),
            last=float(t.get("lastPrice", 0)),
            volume_24h=float(t.get("volume24h", 0)),
            high_24h=float(t.get("highPrice24h", 0)),
            low_24h=float(t.get("lowPrice24h", 0)),
            change_24h=float(t.get("price24hPcnt", 0)),
        )

    async def get_ohlcv(
        self, symbol: str, timeframe: str = "1m", limit: int = 200
    ) -> list[OHLCV]:
        interval_map = {
            "1m": "1", "3m": "3", "5m": "5", "15m": "15", "30m": "30",
            "1h": "60", "2h": "120", "4h": "240", "6h": "360",
            "12h": "720", "1d": "D", "1w": "W",
        }
        interval = interval_map.get(timeframe, "1")

        result = await self._run_sync(
            self._client.get_kline,
            category=self._category,
            symbol=symbol,
            interval=interval,
            limit=limit,
        )
        candles = result.get("result", {}).get("list", [])
        ohlcv_list = []
        for c in candles:
            ohlcv_list.append(OHLCV(
                symbol=symbol,
                timestamp=datetime.fromtimestamp(int(c[0]) / 1000, tz=timezone.utc),
                open=float(c[1]),
                high=float(c[2]),
                low=float(c[3]),
                close=float(c[4]),
                volume=float(c[5]),
                timeframe=timeframe,
            ))
        ohlcv_list.reverse()
        return ohlcv_list

    async def get_orderbook(self, symbol: str, limit: int = 20) -> dict[str, Any]:
        result = await self._run_sync(
            self._client.get_orderbook,
            category=self._category,
            symbol=symbol,
            limit=limit,
        )
        book = result.get("result", {})
        return {
            "bids": [(float(p), float(q)) for p, q in book.get("b", [])],
            "asks": [(float(p), float(q)) for p, q in book.get("a", [])],
            "timestamp": book.get("ts"),
        }

    async def get_recent_trades(self, symbol: str, limit: int = 50) -> list[Trade]:
        result = await self._run_sync(
            self._client.get_public_trade_history,
            category=self._category,
            symbol=symbol,
            limit=limit,
        )
        trades = []
        for t in result.get("result", {}).get("list", []):
            trades.append(Trade(
                id=t.get("execId", ""),
                symbol=symbol,
                timestamp=datetime.fromtimestamp(int(t.get("time", 0)) / 1000, tz=timezone.utc),
                price=float(t.get("price", 0)),
                amount=float(t.get("size", 0)),
                side=OrderSide.BUY if t.get("side") == "Buy" else OrderSide.SELL,
            ))
        return trades

    async def get_funding_rate(self, symbol: str) -> dict[str, Any]:
        result = await self._run_sync(
            self._client.get_funding_rate_history,
            category=self._category,
            symbol=symbol,
            limit=1,
        )
        rates = result.get("result", {}).get("list", [])
        if rates:
            return {
                "funding_rate": float(rates[0].get("fundingRate", 0)),
                "funding_time": rates[0].get("fundingRateTimestamp"),
            }
        return {"funding_rate": 0.0, "funding_time": None}

    async def get_open_interest(self, symbol: str) -> dict[str, Any]:
        result = await self._run_sync(
            self._client.get_open_interest,
            category=self._category,
            symbol=symbol,
            intervalTime="5min",
            limit=1,
        )
        data = result.get("result", {}).get("list", [])
        if data:
            return {
                "open_interest": float(data[0].get("openInterest", 0)),
                "timestamp": data[0].get("timestamp"),
            }
        return {"open_interest": 0.0, "timestamp": None}

    # ── Orders ────────────────────────────────────────────

    async def place_order(self, request: OrderRequest) -> Order:
        params: dict[str, Any] = {
            "category": self._category,
            "symbol": request.symbol,
            "side": "Buy" if request.side == OrderSide.BUY else "Sell",
            "orderType": _map_order_type(request.order_type),
            "qty": str(request.amount),
            "timeInForce": request.time_in_force.value if request.time_in_force else "GTC",
            "orderLinkId": request.client_order_id,
        }

        if request.price is not None:
            params["price"] = str(request.price)

        if request.stop_price is not None:
            params["stopLoss"] = str(request.stop_price)

        if request.take_profit is not None:
            params["takeProfit"] = str(request.take_profit)

        if request.reduce_only:
            params["reduceOnly"] = True

        if request.close_on_trigger:
            params["closeOnTrigger"] = True

        if request.post_only:
            params["timeInForce"] = "PO"

        if request.trailing_stop_callback is not None:
            params["trailingStop"] = str(request.trailing_stop_callback)

        result = await self._run_sync(self._client.place_order, **params)

        if result.get("retCode") != 0:
            error_msg = result.get("retMsg", "Unknown error")
            logger.error("Order failed: %s (code=%s)", error_msg, result.get("retCode"))
            raise RuntimeError(f"Bybit order error: {error_msg}")

        order_data = result.get("result", {})
        return Order(
            id=order_data.get("orderId", ""),
            client_order_id=order_data.get("orderLinkId", request.client_order_id),
            symbol=request.symbol,
            side=request.side,
            order_type=request.order_type,
            status=OrderStatus.OPEN,
            amount=request.amount,
            price=request.price,
            strategy=request.strategy,
            reason=request.reason,
            reason_code=request.reason_code,
        )

    async def cancel_order(self, symbol: str, order_id: str) -> bool:
        result = await self._run_sync(
            self._client.cancel_order,
            category=self._category,
            symbol=symbol,
            orderId=order_id,
        )
        return result.get("retCode") == 0

    async def cancel_all_orders(self, symbol: str) -> bool:
        result = await self._run_sync(
            self._client.cancel_all_orders,
            category=self._category,
            symbol=symbol,
        )
        return result.get("retCode") == 0

    async def modify_order(
        self, symbol: str, order_id: str, price: Optional[float] = None,
        amount: Optional[float] = None, stop_price: Optional[float] = None,
    ) -> Order:
        params: dict[str, Any] = {
            "category": self._category,
            "symbol": symbol,
            "orderId": order_id,
        }
        if price is not None:
            params["price"] = str(price)
        if amount is not None:
            params["qty"] = str(amount)
        if stop_price is not None:
            params["stopLoss"] = str(stop_price)

        result = await self._run_sync(self._client.amend_order, **params)
        if result.get("retCode") != 0:
            raise RuntimeError(f"Amend failed: {result.get('retMsg')}")

        order_data = result.get("result", {})
        return Order(
            id=order_data.get("orderId", order_id),
            client_order_id=order_data.get("orderLinkId", ""),
            symbol=symbol,
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            status=OrderStatus.OPEN,
            amount=amount or 0,
            price=price,
        )

    async def get_order(self, symbol: str, order_id: str) -> Order:
        result = await self._run_sync(
            self._client.get_order_history,
            category=self._category,
            symbol=symbol,
            orderId=order_id,
        )
        orders = result.get("result", {}).get("list", [])
        if not orders:
            raise ValueError(f"Order {order_id} not found")
        return self._parse_order(orders[0], symbol)

    async def get_open_orders(self, symbol: Optional[str] = None) -> list[Order]:
        params: dict[str, Any] = {"category": self._category}
        if symbol:
            params["symbol"] = symbol
        result = await self._run_sync(self._client.get_open_orders, **params)
        orders = []
        for o in result.get("result", {}).get("list", []):
            orders.append(self._parse_order(o, o.get("symbol", "")))
        return orders

    def _parse_order(self, data: dict, symbol: str) -> Order:
        side = OrderSide.BUY if data.get("side") == "Buy" else OrderSide.SELL
        return Order(
            id=data.get("orderId", ""),
            client_order_id=data.get("orderLinkId", ""),
            symbol=symbol,
            side=side,
            order_type=OrderType.LIMIT,
            status=_map_status(data.get("orderStatus", "")),
            amount=float(data.get("qty", 0)),
            filled=float(data.get("cumExecQty", 0)),
            remaining=float(data.get("qty", 0)) - float(data.get("cumExecQty", 0)),
            price=float(data.get("price", 0)) if data.get("price") else None,
            average_price=float(data.get("avgPrice", 0)) if data.get("avgPrice") else None,
            stop_price=float(data.get("stopLoss", 0)) if data.get("stopLoss") else None,
            fee=float(data.get("cumExecFee", 0)),
            created_at=datetime.fromtimestamp(
                int(data.get("createdTime", 0)) / 1000, tz=timezone.utc
            ),
        )

    # ── Positions ─────────────────────────────────────────

    async def get_positions(self, symbol: Optional[str] = None) -> list[Position]:
        params: dict[str, Any] = {"category": self._category}
        if symbol:
            params["symbol"] = symbol
        result = await self._run_sync(self._client.get_positions, **params)
        positions = []
        for p in result.get("result", {}).get("list", []):
            size = float(p.get("size", 0))
            if size == 0:
                continue
            side_str = p.get("side", "Buy")
            pos_side = PositionSide.LONG if side_str == "Buy" else PositionSide.SHORT
            positions.append(Position(
                symbol=p.get("symbol", ""),
                side=pos_side,
                size=size,
                entry_price=float(p.get("avgPrice", 0)),
                mark_price=float(p.get("markPrice", 0)),
                liquidation_price=float(p.get("liqPrice", 0)) if p.get("liqPrice") else 0,
                leverage=int(float(p.get("leverage", 1))),
                unrealized_pnl=float(p.get("unrealisedPnl", 0)),
                realized_pnl=float(p.get("cumRealisedPnl", 0)),
                margin_mode=(
                    MarginMode.ISOLATED if p.get("marginMode") == "ISOLATED"
                    else MarginMode.CROSS
                ),
            ))
        return positions

    async def set_leverage(self, symbol: str, leverage: int) -> bool:
        result = await self._run_sync(
            self._client.set_leverage,
            category=self._category,
            symbol=symbol,
            buyLeverage=str(leverage),
            sellLeverage=str(leverage),
        )
        code = result.get("retCode", -1)
        msg = result.get("retMsg", "")

        if code == 0:
            logger.info("Set leverage for %s to %dx", symbol, leverage)
            return True

        # 110043 = "leverage not modified" — already at requested value, not an error
        if code == 110043:
            logger.debug("Leverage for %s already at %dx", symbol, leverage)
            return True

        logger.warning("Set leverage failed for %s: %s (code=%d)", symbol, msg, code)
        return False

    async def set_margin_mode(self, symbol: str, mode: str) -> bool:
        trade_mode = 0 if mode == "cross" else 1
        result = await self._run_sync(
            self._client.switch_margin_mode,
            category=self._category,
            symbol=symbol,
            tradeMode=trade_mode,
        )
        code = result.get("retCode", -1)
        msg = result.get("retMsg", "")

        if code == 0:
            logger.info("Set margin mode for %s to %s", symbol, mode)
            return True

        # "already" in message means it's already set — not an error
        if "already" in msg.lower() or code == 110043:
            logger.debug("Margin mode for %s already %s", symbol, mode)
            return True

        logger.warning("Set margin mode failed for %s: %s (code=%d)", symbol, msg, code)
        return False

    async def set_position_mode(self, symbol: str, hedge: bool) -> bool:
        mode = 3 if hedge else 0
        result = await self._run_sync(
            self._client.switch_position_mode,
            category=self._category,
            symbol=symbol,
            coin="USDT",
            mode=mode,
        )
        return (
            result.get("retCode") == 0
            or "already" in str(result.get("retMsg", "")).lower()
        )

    # ── Account ───────────────────────────────────────────

    async def get_balance(self, currency: str = "USDT") -> Balance:
        result = await self._run_sync(
            self._client.get_wallet_balance,
            accountType="UNIFIED",
            coin=currency,
        )
        accounts = result.get("result", {}).get("list", [])
        if accounts:
            coins = accounts[0].get("coin", [])
            for c in coins:
                if c.get("coin") == currency:
                    return Balance(
                        currency=currency,
                        total=float(c.get("equity", 0)),
                        available=float(c.get("availableToWithdraw", 0)),
                        locked=float(c.get("locked", 0)),
                    )
        return Balance(currency=currency, total=0.0, available=0.0)

    # ── WebSocket ─────────────────────────────────────────

    async def subscribe_ticker(self, symbol: str, callback: Any) -> None:
        if self._ws_public:
            self._ws_public.ticker_stream(symbol=symbol, callback=callback)

    async def subscribe_ohlcv(self, symbol: str, timeframe: str, callback: Any) -> None:
        if self._ws_public:
            interval_map = {
                "1m": "1", "3m": "3", "5m": "5", "15m": "15",
                "30m": "30", "1h": "60", "4h": "240",
            }
            interval = interval_map.get(timeframe, "1")
            self._ws_public.kline_stream(interval=interval, symbol=symbol, callback=callback)

    async def subscribe_orderbook(self, symbol: str, callback: Any) -> None:
        if self._ws_public:
            self._ws_public.orderbook_stream(depth=25, symbol=symbol, callback=callback)

    async def subscribe_trades(self, symbol: str, callback: Any) -> None:
        if self._ws_public:
            self._ws_public.trade_stream(symbol=symbol, callback=callback)

    async def subscribe_positions(self, callback: Any) -> None:
        if self._ws_private:
            self._ws_private.position_stream(callback=callback)

    async def subscribe_orders(self, callback: Any) -> None:
        if self._ws_private:
            self._ws_private.order_stream(callback=callback)