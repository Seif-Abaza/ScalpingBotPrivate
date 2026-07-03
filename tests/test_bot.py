"""Tests for the scalping bot."""

import pytest, time
from scalpx.bot import ScalpingBot


class TestBot:
    def test_init(self):
        b = ScalpingBot()
        assert not b.state["running"] and b.state["balance"] == 0

    def test_connect(self, mock_exchange, mocker):
        mocker.patch("scalpx.bot.ExchangeManager", return_value=mock_exchange)
        mocker.patch("scalpx.bot.ProfitAllocator")
        b = ScalpingBot()
        b.connect("bybit", "k", "s")
        assert b.state["connected"] and b.state["balance"] == 10000

    def test_configure(self, risk_config):
        b = ScalpingBot()
        b.configure([{"id": "ema_cross", "enabled": True, "params": {}}], risk_config)
        assert len(b.strategies) == 1 and b.rm is not None

    def test_start_stop(self, mock_exchange, mocker, risk_config):
        mocker.patch("scalpx.bot.ExchangeManager", return_value=mock_exchange)
        mocker.patch("scalpx.bot.ProfitAllocator")
        b = ScalpingBot()
        b.connect("bybit", "k", "s")
        b.configure([{"id": "ema_cross", "enabled": True, "params": {}}], risk_config)
        b.start()
        assert b.state["running"]
        time.sleep(0.1)
        b.stop()
        assert not b.state["running"]

    def test_start_raises(self):
        with pytest.raises(RuntimeError):
            ScalpingBot().start()

    def test_close_on_sl(self, mock_exchange, mocker, risk_config):
        mocker.patch("scalpx.bot.SessionLocal")
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [
            {
                "id": "p1",
                "symbol": "BTC/USDT",
                "side": "buy",
                "entry_price": 100,
                "size": 1.0,
                "stop_loss": 98,
                "take_profit": 104,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": 1,
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 97}
        mock_exchange.close_position.return_value = {"id": "x"}
        b._manage_positions()
        assert len(b.state["open_positions"]) == 0

    def test_trailing(self, mock_exchange, mocker, risk_config):
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [
            {
                "id": "p1",
                "symbol": "BTC/USDT",
                "side": "buy",
                "entry_price": 100,
                "size": 1.0,
                "stop_loss": 97,
                "take_profit": 106,
                "unrealized_pnl": 0,
                "strategy": "t",
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 105}
        b._manage_positions()
        assert b.state["open_positions"][0]["stop_loss"] > 97

    def test_emit(self):
        e = []
        ScalpingBot(emit_fn=lambda ev, d: e.append((ev, d)))._emit_state()
        assert len(e) == 1 and e[0][0] == "state_update"

    def test_higher_tf_trend_buy(self, mock_exchange, mocker, computed_df):
        b = ScalpingBot()
        b.em = mock_exchange
        b.ind = mocker.MagicMock()
        b.state["trading_timeframe"] = "1m"
        import pandas as pd

        ht_df = computed_df.copy()
        ht_df["ema_21"] = ht_df["close"] * 1.01
        ht_df["ema_55"] = ht_df["close"] * 0.99
        mock_exchange.fetch_ohlcv.return_value = ht_df
        b.ind.compute.return_value = ht_df
        assert b._get_higher_tf_trend("BTC/USDT") == "BUY"

    def test_higher_tf_trend_sell(self, mock_exchange, mocker, computed_df):
        b = ScalpingBot()
        b.em = mock_exchange
        b.ind = mocker.MagicMock()
        b.state["trading_timeframe"] = "1m"
        ht_df = computed_df.copy()
        ht_df["ema_21"] = ht_df["close"] * 0.99
        ht_df["ema_55"] = ht_df["close"] * 1.01
        mock_exchange.fetch_ohlcv.return_value = ht_df
        b.ind.compute.return_value = ht_df
        assert b._get_higher_tf_trend("BTC/USDT") == "SELL"

    def test_higher_tf_trend_hold(self, mock_exchange, mocker, computed_df):
        b = ScalpingBot()
        b.em = mock_exchange
        b.ind = mocker.MagicMock()
        b.state["trading_timeframe"] = "1m"
        ht_df = computed_df.copy()
        ht_df["ema_21"] = ht_df["close"] * 1.0
        ht_df["ema_55"] = ht_df["close"] * 1.0
        mock_exchange.fetch_ohlcv.return_value = ht_df
        b.ind.compute.return_value = ht_df
        assert b._get_higher_tf_trend("BTC/USDT") == "HOLD"

    def test_higher_tf_trend_none_on_error(self, mock_exchange, mocker):
        b = ScalpingBot()
        b.em = mock_exchange
        b.ind = mocker.MagicMock()
        b.state["trading_timeframe"] = "1m"
        mock_exchange.fetch_ohlcv.return_value = None
        assert b._get_higher_tf_trend("BTC/USDT") is None
