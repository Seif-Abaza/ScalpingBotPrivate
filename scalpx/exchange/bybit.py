"""ByBit exchange adapter — full futures/spot support via ccxt."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import ccxt.async_support as ccxt
import pandas as pd

from scalpx.exchange.base import BaseExchange
from scalpx.core.types import (
    BalanceInfo,
    MarginMode,
    OrderRequest,
    OrderResult,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionInfo,
    PositionMode,
    PositionSide,
    TickerInfo,
)

log = logging.getLogger("scalpx.exchange.bybit")

# Retryable error types
_RETRYABLE_ERRORS = (
    ccxt.NetworkError,
    ccxt.ExchangeNotAvailable,
    ccxt.RequestTimeout,
    ccxt.DDoSProtection,
    ccxt.RateLimitExceeded,
)


class ByBitExchange(BaseExchange):
    """ByBit exchange adapter with full futures and spot support.

    Features:
    - Testnet and Mainnet
    - Market/Limit/Stop/StopLimit orders
    - TP/SL/Trailing Stop
    - Hedge and One-way mode
    - Isolated/Cross margin
    - Automatic retry with backoff
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        sandbox: bool = True,
        trading_mode: str = "futures",
        **kwargs: Any,
    ):
        log.debug(
            "ENTER ByBitExchange.__init__ | api_key=...%s sandbox=%s trading_mode=%s",
            api_key[-4:],
            sandbox,
            trading_mode,
        )
        super().__init__(api_key, api_secret, sandbox, **kwargs)
        self._trading_mode = trading_mode
        self._exchange: ccxt.bybit | None = None
        self._max_retries = kwargs.get("max_retries", 3)
        self._markets: dict[str, Any] = {}
        log.debug("EXIT ByBitExchange.__init__ | created with max_retries=%d", self._max_retries)

    @property
    def exchange_id(self) -> str:
        log.debug("ENTER ByBitExchange.exchange_id")
        log.debug("EXIT ByBitExchange.exchange_id | returned='bybit'")
        return "bybit"

    async def connect(self) -> None:
        """Initialize ccxt ByBit client and load markets."""
        log.debug(
            "ENTER ByBitExchange.connect | sandbox=%s trading_mode=%s",
            self.sandbox,
            self._trading_mode,
        )
        log.info("Connecting to ByBit (sandbox=%s, mode=%s)", self.sandbox, self._trading_mode)
        ccxt_type = "swap" if self._trading_mode == "futures" else self._trading_mode
        opts: dict[str, Any] = {
            "apiKey": self.api_key,
            "secret": self.api_secret,
            "enableRateLimit": True,
            "options": {
                "defaultType": ccxt_type,
                "recvWindow": 10000,
            },
        }
        if self.sandbox:
            opts["sandbox"] = True

        try:
            self._exchange = ccxt.bybit(opts)
            log.debug("Loading markets from ByBit...")
            self._markets = await self._exchange.load_markets()
        except ccxt.AuthenticationError as e:
            log.error("Bybit authentication failed: %s", e)
            self._exchange = None
            raise
        except _RETRYABLE_ERRORS as e:
            log.error("Bybit connection failed (retryable): %s", e)
            if self._exchange:
                await self._exchange.close()
                self._exchange = None
            raise
        except Exception as e:
            log.error("Bybit connection failed: %s", e)
            if self._exchange:
                await self._exchange.close()
                self._exchange = None
            raise

        self._connected = True
        log.debug("EXIT ByBitExchange.connect | connected=True markets=%d", len(self._markets))
        log.info(
            "ByBit connected (sandbox=%s, mode=%s, markets=%d)",
            self.sandbox,
            self._trading_mode,
            len(self._markets),
        )

    async def disconnect(self) -> None:
        log.debug("ENTER ByBitExchange.disconnect")
        if self._exchange:
            await self._exchange.close()
            self._connected = False
            log.debug("EXIT ByBitExchange.disconnect | disconnected=True")
            log.info("ByBit disconnected")

    # ─── Market Data ─────────────────────────────────────────────────────

    async def fetch_balance(self, currency: str = "USDT") -> BalanceInfo:
        log.debug("ENTER ByBitExchange.fetch_balance | currency=%s", currency)
        bal = await self._retry(self._exchange.fetch_balance)
        usdt = bal.get(currency, {})
        result = BalanceInfo(
            free=float(usdt.get("free", 0)),
            used=float(usdt.get("used", 0)),
            total=float(usdt.get("total", 0)),
            currency=currency,
            unrealized_pnl=float(bal.get("info", {}).get("totalPerpUnrealisedPnl", 0)),
        )
        log.debug("EXIT ByBitExchange.fetch_balance | returned=%s", result)
        return result

    async def fetch_ticker(self, symbol: str) -> TickerInfo:
        log.debug("ENTER ByBitExchange.fetch_ticker | symbol=%s", symbol)
        t = await self._retry(self._exchange.fetch_ticker, symbol)
        result = TickerInfo(
            symbol=symbol,
            last=float(t.get("last") or 0),
            bid=float(t.get("bid") or 0),
            ask=float(t.get("ask") or 0),
            high=float(t.get("high") or 0),
            low=float(t.get("low") or 0),
            volume=float(t.get("baseVolume") or 0),
            quote_volume=float(t.get("quoteVolume") or 0),
            change_pct=float(t.get("percentage") or 0),
            timestamp=float(t.get("timestamp") or 0),
        )
        log.debug("EXIT ByBitExchange.fetch_ticker | returned=%s", result)
        return result

    async def fetch_tickers(self, symbols: list[str] | None = None) -> dict[str, dict[str, Any]]:
        log.debug("ENTER ByBitExchange.fetch_tickers | symbols=%s", symbols)
        tickers = await self._retry(self._exchange.fetch_tickers, symbols)
        result = {}
        for sym, t in tickers.items():
            result[sym] = {
                "last": float(t.get("last") or 0),
                "bid": float(t.get("bid") or 0),
                "ask": float(t.get("ask") or 0),
                "base_volume": float(t.get("baseVolume") or 0),
                "quote_volume": float(t.get("quoteVolume") or 0),
                "change_pct": float(t.get("percentage") or 0),
            }
        log.debug("EXIT ByBitExchange.fetch_tickers | returned=%d tickers", len(result))
        return result

    async def fetch_ohlcv(
        self, symbol: str, timeframe: str = "1m", limit: int = 200
    ) -> pd.DataFrame | None:
        log.debug(
            "ENTER ByBitExchange.fetch_ohlcv | symbol=%s timeframe=%s limit=%d",
            symbol,
            timeframe,
            limit,
        )
        raw = await self._retry(self._exchange.fetch_ohlcv, symbol, timeframe, limit=limit)
        if not raw:
            log.debug("EXIT ByBitExchange.fetch_ohlcv | returned=None (no data)")
            return None
        df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        log.debug("EXIT ByBitExchange.fetch_ohlcv | returned=DataFrame rows=%d", len(df))
        return df

    async def fetch_order_book(self, symbol: str, depth: int = 20) -> dict[str, Any]:
        log.debug("ENTER ByBitExchange.fetch_order_book | symbol=%s depth=%d", symbol, depth)
        ob = await self._retry(self._exchange.fetch_order_book, symbol, depth)
        result = {
            "bids": ob.get("bids", []),
            "asks": ob.get("asks", []),
            "timestamp": ob.get("timestamp"),
        }
        log.debug(
            "EXIT ByBitExchange.fetch_order_book | returned=bids=%d asks=%d",
            len(result["bids"]),
            len(result["asks"]),
        )
        return result

    # ─── Order Management ────────────────────────────────────────────────

    async def create_order(self, request: OrderRequest) -> OrderResult:
        """Create an order with full ByBit parameter support."""
        log.debug(
            "ENTER ByBitExchange.create_order | symbol=%s side=%s type=%s amount=%s price=%s",
            request.symbol,
            request.side,
            request.order_type,
            request.amount,
            request.price,
        )
        params: dict[str, Any] = {}

        # TP/SL
        if request.take_profit:
            params["takeProfit"] = str(self.price_to_precision(request.symbol, request.take_profit))
        if request.stop_loss:
            params["stopLoss"] = str(self.price_to_precision(request.symbol, request.stop_loss))
        if request.trailing_stop:
            params["trailingStop"] = str(request.trailing_stop)

        # Order flags
        if request.reduce_only:
            params["reduceOnly"] = True
        if request.close_on_trigger:
            params["closeOnTrigger"] = True
        if request.post_only:
            params["postOnly"] = True
        if request.time_in_force and request.time_in_force != "GTC":
            params["timeInForce"] = request.time_in_force

        # Leverage
        if request.leverage:
            try:
                await self._exchange.set_leverage(request.leverage, request.symbol)
            except Exception as e:
                log.warning("Set leverage failed: %s", e)

        # Margin mode
        if request.margin_mode:
            try:
                mode = "isolated" if request.margin_mode == MarginMode.ISOLATED else "cross"
                await self._exchange.set_margin_mode(mode, request.symbol)
            except Exception as e:
                log.warning("Set margin mode failed: %s", e)

        # Create order
        amount = self.amount_to_precision(request.symbol, request.amount)

        if request.order_type == OrderType.MARKET:
            if request.side == OrderSide.BUY:
                order = await self._retry(
                    self._exchange.create_market_buy_order, request.symbol, amount, params=params
                )
            else:
                order = await self._retry(
                    self._exchange.create_market_sell_order, request.symbol, amount, params=params
                )
        elif request.order_type == OrderType.LIMIT:
            price = self.price_to_precision(request.symbol, request.price or 0)
            if request.side == OrderSide.BUY:
                order = await self._retry(
                    self._exchange.create_limit_buy_order,
                    request.symbol,
                    amount,
                    price,
                    params=params,
                )
            else:
                order = await self._retry(
                    self._exchange.create_limit_sell_order,
                    request.symbol,
                    amount,
                    price,
                    params=params,
                )
        elif request.order_type == OrderType.STOP:
            stop_price = self.price_to_precision(request.symbol, request.stop_price or 0)
            params["triggerPrice"] = str(stop_price)
            if request.side == OrderSide.BUY:
                order = await self._retry(
                    self._exchange.create_market_buy_order, request.symbol, amount, params=params
                )
            else:
                order = await self._retry(
                    self._exchange.create_market_sell_order, request.symbol, amount, params=params
                )
        elif request.order_type == OrderType.STOP_LIMIT:
            stop_price = self.price_to_precision(request.symbol, request.stop_price or 0)
            price = self.price_to_precision(request.symbol, request.price or 0)
            params["triggerPrice"] = str(stop_price)
            params["stopPrice"] = str(stop_price)
            if request.side == OrderSide.BUY:
                order = await self._retry(
                    self._exchange.create_limit_buy_order,
                    request.symbol,
                    amount,
                    price,
                    params=params,
                )
            else:
                order = await self._retry(
                    self._exchange.create_limit_sell_order,
                    request.symbol,
                    amount,
                    price,
                    params=params,
                )
        else:
            # Default to market
            if request.side == OrderSide.BUY:
                order = await self._retry(
                    self._exchange.create_market_buy_order, request.symbol, amount, params=params
                )
            else:
                order = await self._retry(
                    self._exchange.create_market_sell_order, request.symbol, amount, params=params
                )

        result = self._parse_order_result(order)
        log.debug("EXIT ByBitExchange.create_order | returned=%s", result)
        return result

    async def cancel_order(self, order_id: str, symbol: str) -> OrderResult:
        log.debug("ENTER ByBitExchange.cancel_order | order_id=%s symbol=%s", order_id, symbol)
        order = await self._retry(self._exchange.cancel_order, order_id, symbol)
        result = self._parse_order_result(order)
        log.debug("EXIT ByBitExchange.cancel_order | returned=%s", result)
        return result

    async def modify_order(
        self,
        order_id: str,
        symbol: str,
        price: float | None = None,
        amount: float | None = None,
        stop_price: float | None = None,
    ) -> OrderResult:
        print(
            f"[ENTER] ByBitExchange.modify_order | order_id={order_id} symbol={symbol} price={price} amount={amount} stop_price={stop_price}"
        )
        params: dict[str, Any] = {}
        if stop_price:
            params["triggerPrice"] = str(self.price_to_precision(symbol, stop_price))
        order = await self._retry(
            self._exchange.edit_order,
            order_id,
            symbol,
            None,  # order_type
            None,  # side
            self.amount_to_precision(symbol, amount) if amount else None,
            self.price_to_precision(symbol, price) if price else None,
            params,
        )
        result = self._parse_order_result(order)
        print(f"[EXIT] ByBitExchange.modify_order | returned={result}")
        return result

    async def fetch_open_orders(self, symbol: str | None = None) -> list[OrderResult]:
        print(f"[ENTER] ByBitExchange.fetch_open_orders | symbol={symbol}")
        orders = await self._retry(self._exchange.fetch_open_orders, symbol)
        result = [self._parse_order_result(o) for o in orders]
        print(f"[EXIT] ByBitExchange.fetch_open_orders | returned={len(result)} orders")
        return result

    async def fetch_order(self, order_id: str, symbol: str) -> OrderResult:
        print(f"[ENTER] ByBitExchange.fetch_order | order_id={order_id} symbol={symbol}")
        order = await self._retry(self._exchange.fetch_order, order_id, symbol)
        result = self._parse_order_result(order)
        print(f"[EXIT] ByBitExchange.fetch_order | returned={result}")
        return result

    # ─── Position Management ─────────────────────────────────────────────

    async def fetch_positions(self, symbols: list[str] | None = None) -> list[PositionInfo]:
        print(f"[ENTER] ByBitExchange.fetch_positions | symbols={symbols}")
        positions = await self._retry(self._exchange.fetch_positions, symbols)
        result = []
        for p in positions:
            size = abs(float(p.get("contracts", 0)))
            if size == 0:
                continue
            side_str = p.get("side", "long")
            side = PositionSide.LONG if side_str == "long" else PositionSide.SHORT
            result.append(
                PositionInfo(
                    symbol=p.get("symbol", ""),
                    side=side,
                    size=size,
                    entry_price=float(p.get("entryPrice", 0)),
                    mark_price=float(p.get("markPrice", 0)),
                    liquidation_price=float(p.get("liquidationPrice", 0) or 0),
                    unrealized_pnl=float(p.get("unrealizedPnl", 0)),
                    leverage=int(p.get("leverage", 1) or 1),
                    margin_mode=MarginMode.ISOLATED
                    if p.get("marginMode") == "isolated"
                    else MarginMode.CROSS,
                )
            )
        print(f"[EXIT] ByBitExchange.fetch_positions | returned={len(result)} positions")
        return result

    async def close_position(self, symbol: str, side: str, amount: float) -> OrderResult:
        print(f"[ENTER] ByBitExchange.close_position | symbol={symbol} side={side} amount={amount}")
        params = {"reduceOnly": True}
        amount = self.amount_to_precision(symbol, amount)
        if side == "buy":
            order = await self._retry(
                self._exchange.create_market_sell_order, symbol, amount, params=params
            )
        else:
            order = await self._retry(
                self._exchange.create_market_buy_order, symbol, amount, params=params
            )
        result = self._parse_order_result(order)
        print(f"[EXIT] ByBitExchange.close_position | returned={result}")
        return result

    # ─── Account Settings ────────────────────────────────────────────────

    async def set_leverage(self, symbol: str, leverage: int) -> None:
        print(f"[ENTER] ByBitExchange.set_leverage | symbol={symbol} leverage={leverage}")
        await self._retry(self._exchange.set_leverage, leverage, symbol)
        print(f"[EXIT] ByBitExchange.set_leverage | done")
        log.info("Leverage set to %d for %s", leverage, symbol)

    async def set_margin_mode(self, symbol: str, mode: MarginMode) -> None:
        print(f"[ENTER] ByBitExchange.set_margin_mode | symbol={symbol} mode={mode}")
        mode_str = "isolated" if mode == MarginMode.ISOLATED else "cross"
        await self._retry(self._exchange.set_margin_mode, mode_str, symbol)
        print(f"[EXIT] ByBitExchange.set_margin_mode | done")
        log.info("Margin mode set to %s for %s", mode_str, symbol)

    async def set_position_mode(self, mode: PositionMode) -> None:
        print(f"[ENTER] ByBitExchange.set_position_mode | mode={mode}")
        hedge = mode == PositionMode.HEDGE
        await self._retry(self._exchange.set_position_mode, hedge)
        print(f"[EXIT] ByBitExchange.set_position_mode | done")
        log.info("Position mode set to %s", mode.value)

    # ─── Helpers ─────────────────────────────────────────────────────────

    def amount_to_precision(self, symbol: str, amount: float) -> float:
        if self._exchange and symbol in self._markets:
            result = float(self._exchange.amount_to_precision(symbol, amount))
            print(
                f"[EXIT] ByBitExchange.amount_to_precision | symbol={symbol} input={amount} returned={result}"
            )
            return result
        print(
            f"[EXIT] ByBitExchange.amount_to_precision | symbol={symbol} no exchange, returned={amount}"
        )
        return amount

    def price_to_precision(self, symbol: str, price: float) -> float:
        if self._exchange and symbol in self._markets:
            result = float(self._exchange.price_to_precision(symbol, price))
            print(
                f"[EXIT] ByBitExchange.price_to_precision | symbol={symbol} input={price} returned={result}"
            )
            return result
        print(
            f"[EXIT] ByBitExchange.price_to_precision | symbol={symbol} no exchange, returned={price}"
        )
        return price

    async def _retry(self, fn, *args, **kwargs) -> Any:
        """Execute with retry and exponential backoff."""
        print(f"[ENTER] ByBitExchange._retry | fn={fn.__name__ if hasattr(fn, '__name__') else fn}")
        last_error: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                result = await fn(*args, **kwargs)
                print(
                    f"[EXIT] ByBitExchange._retry | fn={fn.__name__ if hasattr(fn, '__name__') else fn} attempt={attempt + 1} succeeded"
                )
                return result
            except _RETRYABLE_ERRORS as e:
                last_error = e
                wait = 2**attempt
                log.warning(
                    "Retry %d/%d after %ds: %s",
                    attempt + 1,
                    self._max_retries,
                    wait,
                    e,
                )
                await asyncio.sleep(wait)
            except ccxt.AuthenticationError:
                print(f"[EXIT] ByBitExchange._retry | AuthenticationError raised")
                raise
            except ccxt.ExchangeError as e:
                log.error("Exchange error: %s", e)
                print(f"[EXIT] ByBitExchange._retry | ExchangeError: {e}")
                raise
            except Exception as e:
                last_error = e
                try:
                    log.error("Unexpected error in _retry: %s", e)
                except Exception:
                    pass
                print(f"[EXIT] ByBitExchange._retry | UnexpectedError: {e}")
                raise
        if last_error is not None:
            print(
                f"[EXIT] ByBitExchange._retry | exhausted after {self._max_retries} attempts, raising last_error"
            )
            raise last_error
        print(f"[EXIT] ByBitExchange._retry | exhausted with no error, raising RuntimeError")
        raise RuntimeError("_retry exhausted with no recorded error")

    def _parse_order_result(self, order: dict[str, Any]) -> OrderResult:
        """Parse ccxt order dict into OrderResult."""
        print(
            f"[ENTER] ByBitExchange._parse_order_result | order_id={order.get('id', '')} status={order.get('status', '')}"
        )
        status_map = {
            "open": OrderStatus.SUBMITTED,
            "closed": OrderStatus.FILLED,
            "canceled": OrderStatus.CANCELLED,
            "expired": OrderStatus.EXPIRED,
        }
        result = OrderResult(
            order_id=str(order.get("id", "")),
            client_order_id=str(order.get("clientOrderId", "")),
            symbol=order.get("symbol", ""),
            side=order.get("side", ""),
            order_type=order.get("type", ""),
            status=status_map.get(order.get("status", ""), OrderStatus.SUBMITTED),
            price=float(order.get("price", 0) or 0),
            average=float(order.get("average", 0) or 0),
            amount=float(order.get("amount", 0) or 0),
            filled=float(order.get("filled", 0) or 0),
            remaining=float(order.get("remaining", 0) or 0),
            cost=float(order.get("cost", 0) or 0),
            fee=float(
                order.get("fee", {}).get("cost", 0) if isinstance(order.get("fee"), dict) else 0
            ),
            fee_currency=order.get("fee", {}).get("currency", "")
            if isinstance(order.get("fee"), dict)
            else "",
            timestamp=float(order.get("timestamp", 0) or 0),
            raw=order,
        )
        print(
            f"[EXIT] ByBitExchange._parse_order_result | returned=OrderResult(order_id={result.order_id} status={result.status})"
        )
        return result
