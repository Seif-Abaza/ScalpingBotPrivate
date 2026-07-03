"""Exchange abstraction over ccxt for Bybit (sole supported exchange)."""

import ccxt
import pandas as pd
import logging

log = logging.getLogger("scalpx.exchange")


class ExchangeManager:
    def __init__(
        self,
        exchange_id: str,
        api_key: str,
        api_secret: str,
        sandbox: bool = False,
        trading_mode: str = "spot",
    ):
        self.exchange_id = exchange_id
        self.trading_mode = trading_mode
        cls = getattr(ccxt, exchange_id)
        # ccxt expects "swap" for perpetual futures, not "futures"
        ccxt_type = "swap" if trading_mode == "futures" else trading_mode
        opts = {
            "apiKey": api_key,
            "secret": api_secret,
            "enableRateLimit": True,
            "options": {"defaultType": ccxt_type},
        }
        if sandbox:
            opts["sandbox"] = True
        self.exchange: ccxt.Exchange = cls(opts)
        log.info(
            "Exchange %s init (sandbox=%s, mode=%s)", exchange_id, sandbox, trading_mode
        )

    def load_markets(self):
        log.info("Loading markets for %s", self.exchange_id)
        markets = self.exchange.load_markets()
        log.info("Loaded %d markets for %s", len(markets), self.exchange_id)
        return markets

    def fetch_balance(self) -> dict:
        log.debug("Fetching balance for %s", self.exchange_id)
        bal = self.exchange.fetch_balance()
        usdt = bal.get("USDT", {})
        result = {
            "free": float(usdt.get("free", 0)),
            "used": float(usdt.get("used", 0)),
            "total": float(usdt.get("total", 0)),
        }
        log.info(
            "Balance fetched — free=%.4f used=%.4f total=%.4f USDT",
            result["free"],
            result["used"],
            result["total"],
        )
        return result

    def fetch_ohlcv(self, symbol: str, tf: str = "1m", limit: int = 200):
        log.debug("Fetching OHLCV %s %s limit=%d", symbol, tf, limit)
        raw = self.exchange.fetch_ohlcv(symbol, tf, limit=limit)
        df = pd.DataFrame(
            raw, columns=["timestamp", "open", "high", "low", "close", "volume"]
        )
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        log.info("OHLCV %s %s: %d candles fetched", symbol, tf, len(df))
        return df

    def fetch_ticker(self, symbol: str):
        log.debug("Fetching ticker %s", symbol)
        ticker = self.exchange.fetch_ticker(symbol)
        log.info(
            "Ticker %s: last=%.6f bid=%.6f ask=%.6f",
            symbol,
            ticker.get("last", 0),
            ticker.get("bid", 0),
            ticker.get("ask", 0),
        )
        return ticker

    def fetch_tickers(self):
        log.debug("Fetching all tickers for %s", self.exchange_id)
        tickers = self.exchange.fetch_tickers()
        log.info("Fetched %d tickers for %s", len(tickers), self.exchange_id)
        return tickers

    def market_buy(self, symbol: str, amount: float):
        log.info("MARKET BUY %s amount=%.6f", symbol, amount)
        order = self.exchange.create_market_buy_order(symbol, amount)
        log.info(
            "BUY order filled — id=%s price=%.6f filled=%.6f",
            order.get("id"),
            order.get("average", 0),
            order.get("filled", 0),
        )
        return order

    def market_sell(self, symbol: str, amount: float, reduce_only: bool = False):
        params = {"reduceOnly": True} if reduce_only else {}
        log.info(
            "MARKET SELL %s amount=%.6f reduce_only=%s", symbol, amount, reduce_only
        )
        order = self.exchange.create_market_sell_order(symbol, amount, params=params)
        log.info(
            "SELL order filled — id=%s price=%.6f filled=%.6f",
            order.get("id"),
            order.get("average", 0),
            order.get("filled", 0),
        )
        return order

    def close_position(self, symbol: str, side: str, amount: float):
        log.info("Closing position %s side=%s amount=%.6f", symbol, side, amount)
        if side == "buy":
            return self.market_sell(
                symbol, amount, reduce_only=self.trading_mode == "futures"
            )
        return self.market_buy(symbol, amount)


def validate_exchange_keys(
    exchange_id: str,
    api_key: str,
    api_secret: str,
    sandbox: bool = False,
    trading_mode: str = "spot",
) -> dict:
    """Test API keys by creating a temporary exchange and fetching balance."""
    log.info(
        "Validating exchange keys for %s (sandbox=%s, mode=%s)",
        exchange_id,
        sandbox,
        trading_mode,
    )
    try:
        em = ExchangeManager(exchange_id, api_key, api_secret, sandbox, trading_mode)
        em.load_markets()
        bal = em.fetch_balance()
        log.info("Key validation successful — balance: %s", bal)
        return {"ok": True, "balance": bal}
    except ccxt.AuthenticationError as e:
        log.error("Key validation failed (auth): %s", e)
        return {"ok": False, "error": f"Authentication failed: {e}"}
    except ccxt.ExchangeError as e:
        log.error("Key validation failed (exchange): %s", e)
        return {"ok": False, "error": f"Exchange error: {e}"}
    except Exception as e:
        log.error("Key validation failed: %s", e)
        return {"ok": False, "error": str(e)}
