from __future__ import annotations

import pytest
from scalpx.data.types import OHLCV, Ticker, OrderBookLevel, OrderBook


class TestOHLCV:
    def test_basic_fields(self):
        c = OHLCV(timestamp=1700000000000, open=100, high=110, low=95, close=105, volume=5000)
        assert c.timestamp == 1700000000000
        assert c.open == 100
        assert c.high == 110
        assert c.low == 95
        assert c.close == 105
        assert c.volume == 5000

    def test_is_bullish(self):
        c = OHLCV(timestamp=0, open=100, high=110, low=95, close=110, volume=5000)
        assert c.is_bullish is True

    def test_is_bearish(self):
        c = OHLCV(timestamp=0, open=100, high=105, low=95, close=95, volume=5000)
        assert c.is_bearish is True

    def test_not_bullish_bearish_same_price(self):
        c = OHLCV(timestamp=0, open=100, high=100, low=100, close=100, volume=0)
        assert c.is_bullish is False
        assert c.is_bearish is False

    def test_body_size(self):
        c = OHLCV(timestamp=0, open=100, high=110, low=95, close=108, volume=1000)
        assert c.body_size == pytest.approx(8.0)

    def test_body_size_bearish(self):
        c = OHLCV(timestamp=0, open=100, high=105, low=90, close=92, volume=1000)
        assert c.body_size == pytest.approx(8.0)

    def test_range_size(self):
        c = OHLCV(timestamp=0, open=100, high=115, low=90, close=105, volume=1000)
        assert c.range_size == pytest.approx(25.0)

    def test_to_dict(self):
        c = OHLCV(timestamp=1, open=2, high=3, low=1, close=2, volume=100)
        d = c.to_dict()
        assert d["timestamp"] == 1
        assert d["open"] == 2
        assert d["high"] == 3
        assert d["low"] == 1
        assert d["close"] == 2
        assert d["volume"] == 100
        assert isinstance(d, dict)


class TestTicker:
    def test_basic_fields(self):
        t = Ticker(
            symbol="BTC/USDT",
            last=50000,
            bid=49999,
            ask=50001,
            high=51000,
            low=49000,
            volume=1000,
            timestamp=1700000000000,
        )
        assert t.symbol == "BTC/USDT"
        assert t.last == 50000

    def test_spread(self):
        t = Ticker(symbol="X", last=100, bid=99, ask=101, high=105, low=95, volume=500, timestamp=0)
        assert t.spread == pytest.approx(2.0)

    def test_spread_pct(self):
        t = Ticker(symbol="X", last=100, bid=99, ask=101, high=105, low=95, volume=500, timestamp=0)
        assert t.spread_pct == pytest.approx(2.0)

    def test_mid_price(self):
        t = Ticker(symbol="X", last=100, bid=98, ask=102, high=105, low=95, volume=500, timestamp=0)
        assert t.mid_price == pytest.approx(100.0)

    def test_to_dict(self):
        t = Ticker(
            symbol="ETH",
            last=2000,
            bid=1999,
            ask=2001,
            high=2050,
            low=1950,
            volume=100,
            timestamp=123,
        )
        d = t.to_dict()
        assert d["symbol"] == "ETH"
        assert d["last"] == 2000
        assert "spread" in d
        assert "mid_price" not in d


class TestOrderBookLevel:
    def test_basic_fields(self):
        lvl = OrderBookLevel(price=100.0, size=5.0)
        assert lvl.price == 100.0
        assert lvl.size == 5.0

    def test_notional(self):
        lvl = OrderBookLevel(price=50.0, size=10.0)
        assert lvl.notional == pytest.approx(500.0)

    def test_to_dict(self):
        lvl = OrderBookLevel(price=1.5, size=2.0)
        d = lvl.to_dict()
        assert d["price"] == 1.5
        assert d["size"] == 2.0


class TestOrderBook:
    def test_basic_fields(self):
        bids = [OrderBookLevel(price=99, size=10), OrderBookLevel(price=98, size=20)]
        asks = [OrderBookLevel(price=101, size=5), OrderBookLevel(price=102, size=15)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=1700000000000)
        assert len(book.bids) == 2
        assert len(book.asks) == 2

    def test_best_bid(self):
        bids = [OrderBookLevel(price=99, size=5), OrderBookLevel(price=98, size=10)]
        asks = [OrderBookLevel(price=101, size=5)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=0)
        assert book.best_bid == pytest.approx(99.0)

    def test_best_ask(self):
        bids = [OrderBookLevel(price=99, size=5)]
        asks = [OrderBookLevel(price=100, size=10), OrderBookLevel(price=101, size=5)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=0)
        assert book.best_ask == pytest.approx(100.0)

    def test_mid_price(self):
        bids = [OrderBookLevel(price=99, size=5)]
        asks = [OrderBookLevel(price=101, size=5)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=0)
        assert book.mid_price == pytest.approx(100.0)

    def test_spread(self):
        bids = [OrderBookLevel(price=99, size=5)]
        asks = [OrderBookLevel(price=101, size=5)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=0)
        assert book.spread == pytest.approx(2.0)

    def test_bid_depth(self):
        bids = [OrderBookLevel(price=99, size=10), OrderBookLevel(price=98, size=20)]
        asks = [OrderBookLevel(price=101, size=5)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=0)
        assert book.bid_depth == pytest.approx(30.0)

    def test_ask_depth(self):
        bids = [OrderBookLevel(price=99, size=5)]
        asks = [OrderBookLevel(price=101, size=10), OrderBookLevel(price=102, size=20)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=0)
        assert book.ask_depth == pytest.approx(30.0)

    def test_imbalance(self):
        bids = [OrderBookLevel(price=99, size=30)]
        asks = [OrderBookLevel(price=101, size=10)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=0)
        assert book.imbalance == pytest.approx(0.5)

    def test_imbalance_equal(self):
        bids = [OrderBookLevel(price=99, size=10)]
        asks = [OrderBookLevel(price=101, size=10)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=0)
        assert book.imbalance == pytest.approx(0.0)

    def test_to_dict(self):
        bids = [OrderBookLevel(price=99, size=5)]
        asks = [OrderBookLevel(price=101, size=5)]
        book = OrderBook(symbol="BTC/USDT", bids=bids, asks=asks, timestamp=123)
        d = book.to_dict()
        assert d["symbol"] == "BTC/USDT"
        assert d["timestamp"] == 123
        assert "mid_price" in d
        assert "spread" in d
