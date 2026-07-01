"""Tests for exchange manager (mocked)."""
import pytest, pandas as pd

class TestExchange:
    def test_init(self, mocker):
        mocker.patch("ccxt.binance", return_value=mocker.MagicMock())
        from scalpx.exchange import ExchangeManager
        assert ExchangeManager("binance","k","s").exchange_id == "binance"
    def test_balance(self, mocker):
        m = mocker.MagicMock()
        m.fetch_balance.return_value = {"USDT":{"free":5000,"used":1000,"total":6000}}
        mocker.patch("ccxt.binance", return_value=m)
        from scalpx.exchange import ExchangeManager
        b = ExchangeManager("binance","k","s").fetch_balance()
        assert b["free"] == 5000 and b["total"] == 6000
    def test_ohlcv(self, mocker):
        m = mocker.MagicMock()
        m.fetch_ohlcv.return_value = [[1704067200000,100,105,99,103,1000],[1704067260000,103,106,101,104,1200]]
        mocker.patch("ccxt.binance", return_value=m)
        from scalpx.exchange import ExchangeManager
        df = ExchangeManager("binance","k","s").fetch_ohlcv("BTC/USDT")
        assert isinstance(df, pd.DataFrame) and len(df) == 2
    def test_buy(self, mocker):
        m = mocker.MagicMock(); m.create_market_buy_order.return_value = {"id":"o1"}
        mocker.patch("ccxt.binance", return_value=m)
        from scalpx.exchange import ExchangeManager
        assert ExchangeManager("binance","k","s").market_buy("BTC",0.01)["id"] == "o1"
    def test_close(self, mocker):
        m = mocker.MagicMock(); m.create_market_sell_order.return_value = {"id":"c1"}
        mocker.patch("ccxt.binance", return_value=m)
        from scalpx.exchange import ExchangeManager
        assert ExchangeManager("binance","k","s").close_position("BTC","buy",0.01)["id"] == "c1"
