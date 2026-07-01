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
        b = ScalpingBot(); b.connect("binance","k","s")
        assert b.state["connected"] and b.state["balance"] == 10000
    def test_configure(self, risk_config):
        b = ScalpingBot()
        b.configure([{"id":"ema_cross","enabled":True,"params":{}}], risk_config)
        assert len(b.strategies) == 1 and b.rm is not None
    def test_start_stop(self, mock_exchange, mocker, risk_config):
        mocker.patch("scalpx.bot.ExchangeManager", return_value=mock_exchange)
        mocker.patch("scalpx.bot.ProfitAllocator")
        b = ScalpingBot(); b.connect("binance","k","s")
        b.configure([{"id":"ema_cross","enabled":True,"params":{}}], risk_config)
        b.start(); assert b.state["running"]
        time.sleep(0.1); b.stop(); assert not b.state["running"]
    def test_start_raises(self):
        with pytest.raises(RuntimeError): ScalpingBot().start()
    def test_close_on_sl(self, mock_exchange, mocker, risk_config):
        mocker.patch("scalpx.bot.SessionLocal")
        b = ScalpingBot(); b.em = mock_exchange
        from scalpx.risk import RiskManager; b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [{"id":"p1","symbol":"BTC/USDT","side":"buy",
            "entry_price":100,"size":1.0,"stop_loss":98,"take_profit":104,
            "unrealized_pnl":0,"strategy":"t","db_trade_id":1}]
        mock_exchange.fetch_ticker.return_value = {"last":97}
        mock_exchange.close_position.return_value = {"id":"x"}
        b._manage_positions()
        assert len(b.state["open_positions"]) == 0
    def test_trailing(self, mock_exchange, mocker, risk_config):
        b = ScalpingBot(); b.em = mock_exchange
        from scalpx.risk import RiskManager; b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [{"id":"p1","symbol":"BTC/USDT","side":"buy",
            "entry_price":100,"size":1.0,"stop_loss":97,"take_profit":106,
            "unrealized_pnl":0,"strategy":"t"}]
        mock_exchange.fetch_ticker.return_value = {"last":105}
        b._manage_positions()
        assert b.state["open_positions"][0]["stop_loss"] > 97
    def test_emit(self):
        e = []
        ScalpingBot(emit_fn=lambda ev,d: e.append((ev,d)))._emit_state()
        assert len(e) == 1 and e[0][0] == "state_update"
