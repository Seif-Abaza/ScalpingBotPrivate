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

    # ------------------------------------------------------------------
    # Position Testing: highest_price / lowest_price tracking
    # ------------------------------------------------------------------
    def test_highest_buy_price_tracking(self, mock_exchange, mocker, risk_config):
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
                "take_profit": 106,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": 1,
                "highest_price": 100,
                "lowest_price": 100,
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 105}
        mock_exchange.close_position.return_value = {"id": "x"}
        b._manage_positions()
        assert b.state["open_positions"][0]["highest_price"] == 105
        assert b.state["open_positions"][0]["lowest_price"] == 100

    def test_lowest_sell_price_tracking(self, mock_exchange, mocker, risk_config):
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [
            {
                "id": "p2",
                "symbol": "ETH/USDT",
                "side": "sell",
                "entry_price": 3000,
                "size": 0.1,
                "stop_loss": 3050,
                "take_profit": 2900,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": 2,
                "highest_price": 3000,
                "lowest_price": 3000,
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 2980}
        mock_exchange.close_position.return_value = {"id": "x"}
        b._manage_positions()
        assert b.state["open_positions"][0]["lowest_price"] == 2980
        assert b.state["open_positions"][0]["highest_price"] == 3000

    def test_price_extremes_across_multiple_ticks(self, mock_exchange, mocker):
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        no_trailing = {
            "investment_amount": 10000.0,
            "max_risk_per_trade": 1.0,
            "daily_loss_limit": 3.0,
            "max_drawdown": 10.0,
            "max_open_trades": 5,
            "use_trailing_stop": False,
            "trailing_stop_pct": 0.3,
            "risk_reward_ratio": 2.0,
            "sl_atr_multiplier": 1.5,
        }
        b.rm = RiskManager(no_trailing)
        b.state["open_positions"] = [
            {
                "id": "p3",
                "symbol": "BTC/USDT",
                "side": "buy",
                "entry_price": 100,
                "size": 1.0,
                "stop_loss": 98,
                "take_profit": 110,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": 3,
                "highest_price": 100,
                "lowest_price": 100,
            }
        ]
        # Tick 1: price rises
        mock_exchange.fetch_ticker.return_value = {"last": 103}
        b._manage_positions()
        assert b.state["open_positions"][0]["highest_price"] == 103
        assert b.state["open_positions"][0]["lowest_price"] == 100
        # Tick 2: price dips
        mock_exchange.fetch_ticker.return_value = {"last": 99}
        b._manage_positions()
        assert b.state["open_positions"][0]["highest_price"] == 103
        assert b.state["open_positions"][0]["lowest_price"] == 99
        # Tick 3: new high
        mock_exchange.fetch_ticker.return_value = {"last": 106}
        b._manage_positions()
        assert b.state["open_positions"][0]["highest_price"] == 106
        assert b.state["open_positions"][0]["lowest_price"] == 99

    def test_unrealized_pnl_buy(self, mock_exchange, mocker, risk_config):
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [
            {
                "id": "p4",
                "symbol": "BTC/USDT",
                "side": "buy",
                "entry_price": 100,
                "size": 2.0,
                "stop_loss": 98,
                "take_profit": 106,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": 4,
                "highest_price": 100,
                "lowest_price": 100,
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 103}
        b._manage_positions()
        assert b.state["open_positions"][0]["unrealized_pnl"] == 6.0

    def test_unrealized_pnl_sell(self, mock_exchange, mocker, risk_config):
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [
            {
                "id": "p5",
                "symbol": "ETH/USDT",
                "side": "sell",
                "entry_price": 3000,
                "size": 0.1,
                "stop_loss": 3050,
                "take_profit": 2900,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": 5,
                "highest_price": 3000,
                "lowest_price": 3000,
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 2950}
        b._manage_positions()
        assert b.state["open_positions"][0]["unrealized_pnl"] == 5.0

    def test_close_on_take_profit(self, mock_exchange, mocker, risk_config):
        mocker.patch("scalpx.bot.SessionLocal")
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [
            {
                "id": "p6",
                "symbol": "BTC/USDT",
                "side": "buy",
                "entry_price": 100,
                "size": 1.0,
                "stop_loss": 98,
                "take_profit": 105,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": 6,
                "highest_price": 100,
                "lowest_price": 100,
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 106}
        mock_exchange.close_position.return_value = {"id": "x"}
        b._manage_positions()
        assert len(b.state["open_positions"]) == 0

    def test_no_close_within_sl_tp(self, mock_exchange, mocker, risk_config):
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        b.rm = RiskManager(risk_config)
        b.state["open_positions"] = [
            {
                "id": "p7",
                "symbol": "BTC/USDT",
                "side": "buy",
                "entry_price": 100,
                "size": 1.0,
                "stop_loss": 98,
                "take_profit": 106,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": 7,
                "highest_price": 100,
                "lowest_price": 100,
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 102}
        b._manage_positions()
        assert len(b.state["open_positions"]) == 1

    def test_price_extremes_persisted_to_db(
        self, mock_exchange, mocker, risk_config, db_session
    ):
        from scalpx.models import Position, Trade

        trade = Trade(
            symbol="BTC/USDT",
            side="buy",
            exchange="bybit",
            strategy="t",
            entry_price=100,
            size=1.0,
        )
        db_session.add(trade)
        db_session.flush()
        trade_id = trade.id
        pos = Position(
            trade_id=trade_id,
            exchange="bybit",
            symbol="BTC/USDT",
            side="buy",
            entry_price=100,
            size=1.0,
            stop_loss=98,
            take_profit=110,
            strategy="t",
            highest_price=100,
            lowest_price=100,
        )
        db_session.add(pos)
        db_session.commit()

        mocker.patch("scalpx.bot.SessionLocal", return_value=db_session)
        b = ScalpingBot()
        b.em = mock_exchange
        from scalpx.risk import RiskManager

        no_trailing = {
            "investment_amount": 10000.0,
            "max_risk_per_trade": 1.0,
            "daily_loss_limit": 3.0,
            "max_drawdown": 10.0,
            "max_open_trades": 5,
            "use_trailing_stop": False,
            "trailing_stop_pct": 0.3,
            "risk_reward_ratio": 2.0,
            "sl_atr_multiplier": 1.5,
        }
        b.rm = RiskManager(no_trailing)
        b.state["open_positions"] = [
            {
                "id": "p8",
                "symbol": "BTC/USDT",
                "side": "buy",
                "entry_price": 100,
                "size": 1.0,
                "stop_loss": 98,
                "take_profit": 110,
                "unrealized_pnl": 0,
                "strategy": "t",
                "db_trade_id": trade_id,
                "highest_price": 100,
                "lowest_price": 100,
            }
        ]
        mock_exchange.fetch_ticker.return_value = {"last": 105}
        b._manage_positions()

        db_session.expire_all()
        db_pos = db_session.query(Position).filter_by(trade_id=trade_id).first()
        assert db_pos.highest_price == 105
        assert db_pos.lowest_price == 100
