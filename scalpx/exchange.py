"""Exchange abstraction over ccxt for Binance and Bybit."""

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
        return self.exchange.load_markets()

    def fetch_balance(self) -> dict:
        bal = self.exchange.fetch_balance()
        usdt = bal.get("USDT", {})
        return {
            "free": float(usdt.get("free", 0)),
            "used": float(usdt.get("used", 0)),
            "total": float(usdt.get("total", 0)),
        }

    def fetch_ohlcv(self, symbol: str, tf: str = "1m", limit: int = 200):
        raw = self.exchange.fetch_ohlcv(symbol, tf, limit=limit)
        df = pd.DataFrame(
            raw, columns=["timestamp", "open", "high", "low", "close", "volume"]
        )
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        return df

    def fetch_ticker(self, symbol: str):
        return self.exchange.fetch_ticker(symbol)

    def fetch_tickers(self):
        return self.exchange.fetch_tickers()

    def market_buy(self, symbol: str, amount: float):
        return self.exchange.create_market_buy_order(symbol, amount)

    def market_sell(self, symbol: str, amount: float, reduce_only: bool = False):
        params = {"reduceOnly": True} if reduce_only else {}
        return self.exchange.create_market_sell_order(symbol, amount, params=params)

    def close_position(self, symbol: str, side: str, amount: float):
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
    try:
        em = ExchangeManager(exchange_id, api_key, api_secret, sandbox, trading_mode)
        em.load_markets()
        bal = em.fetch_balance()
        return {"ok": True, "balance": bal}
    except ccxt.AuthenticationError as e:
        return {"ok": False, "error": f"Authentication failed: {e}"}
    except ccxt.ExchangeError as e:
        return {"ok": False, "error": f"Exchange error: {e}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
