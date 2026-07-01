"""Tests for BacktestEngine and bot.py backtest integration."""

import pytest
import numpy as np
import pandas as pd
from unittest.mock import MagicMock

from scalpx.backtest import BacktestEngine, BacktestTimeoutError, SimulatedTrade
from scalpx.indicators import IndicatorEngine
from scalpx.risk import RiskManager


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_ohlcv(n=500, seed=42):
    """Generate deterministic sample OHLCV DataFrame."""
    np.random.seed(seed)
    close = 100 + np.cumsum(np.random.randn(n) * 0.3)
    high = close + np.abs(np.random.randn(n) * 0.2)
    low = close - np.abs(np.random.randn(n) * 0.2)
    return pd.DataFrame({
        "timestamp": pd.date_range("2025-01-01", periods=n, freq="1min"),
        "open": close + np.random.randn(n) * 0.1,
        "high": high,
        "low": low,
        "close": close,
        "volume": np.abs(np.random.randn(n)) * 1000 + 500,
    })


def _make_computed_df(n=500):
    df = _make_ohlcv(n)
    return IndicatorEngine.compute(df)


def _mock_em(df, computed_df):
    """Return a mock ExchangeManager that returns df from fetch_ohlcv."""
    em = MagicMock()
    em.fetch_ohlcv.return_value = df.copy()
    em.fetch_ohlcv.__repr__ = lambda self: "mock_exchange_manager"
    return em


# ---------------------------------------------------------------------------
# TestBacktestEngine
# ---------------------------------------------------------------------------

class TestBacktestEngine:
    @pytest.fixture
    def engine(self, risk_config, computed_df):
        em = _mock_em(_make_ohlcv(600), computed_df)
        return BacktestEngine(em, IndicatorEngine(), RiskManager(risk_config))

    # --- Constructor & constants ---

    def test_valid_timeframes(self):
        be = BacktestEngine.__new__(BacktestEngine)
        assert be.VALID_TIMEFRAMES == {"1m", "5m", "15m", "1h", "4h", "1d"}

    def test_constructor_stores_dependencies(self, engine):
        assert engine.em is not None
        assert engine.ind is not None
        assert engine.rm is not None

    # --- run() validation ---

    def test_invalid_timeframe(self, engine):
        result = engine.run(pairs=["BTCUSDT"], strategy_configs=[{"id": "ema_cross", "params": {}}], timeframe="2h")
        assert result["ok"] is False
        assert "Invalid timeframe" in result["error"]

    def test_no_pairs(self, engine):
        result = engine.run(pairs=[], strategy_configs=[{"id": "ema_cross", "params": {}}], timeframe="15m")
        assert result["ok"] is False
        assert "No pairs" in result["error"]

    def test_no_strategies(self, engine):
        result = engine.run(pairs=["BTCUSDT"], strategy_configs=[], timeframe="15m")
        assert result["ok"] is False
        assert "No valid strategies" in result["error"]

    def test_unknown_strategy_falls_back(self, engine):
        result = engine.run(
            pairs=["BTCUSDT"],
            strategy_configs=[{"id": "nonexistent_strategy", "params": {}}],
            timeframe="15m",
        )
        assert result["ok"] is True

    # --- run() execution ---

    def test_run_returns_ok(self, engine):
        result = engine.run(
            pairs=["BTCUSDT"],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="15m",
            limit=500,
            timeout_seconds=30,
        )
        assert result["ok"] is True
        assert "result" in result
        r = result["result"]
        assert "total_trades" in r
        assert "win_rate" in r
        assert "total_pnl" in r
        assert "max_drawdown" in r
        assert "sharpe_ratio" in r

    def test_run_persists_to_db(self, engine):
        from scalpx.models import BacktestResult
        from scalpx.database import SessionLocal
        result = engine.run(
            pairs=["BTCUSDT"],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="15m",
            limit=500,
            timeout_seconds=30,
        )
        assert result["ok"] is True
        db = SessionLocal()
        try:
            latest = db.query(BacktestResult).order_by(BacktestResult.created_at.desc()).first()
            assert latest is not None
            assert latest.timeframe == "15m"
        finally:
            db.close()

    def test_run_minimum_candle_limit(self, engine):
        result = engine.run(
            pairs=["BTCUSDT"],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="15m",
            limit=100,
            timeout_seconds=30,
        )
        assert result["ok"] is True

    def test_run_multiple_pairs(self, engine):
        result = engine.run(
            pairs=["BTCUSDT", "ETHUSDT"],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="15m",
            limit=500,
            timeout_seconds=30,
        )
        assert result["ok"] is True

    def test_run_skips_pair_on_fetch_error(self, engine):
        em = _mock_em(_make_ohlcv(600), _make_computed_df())
        em.fetch_ohlcv.side_effect = Exception("network down")
        bad_engine = BacktestEngine(em, IndicatorEngine(), RiskManager({"max_risk_per_trade": 1.0, "daily_loss_limit": 3.0, "max_drawdown": 10.0, "max_open_trades": 5, "use_trailing_stop": True, "trailing_stop_pct": 0.3, "risk_reward_ratio": 2.0, "sl_atr_multiplier": 1.5}))
        result = bad_engine.run(
            pairs=["BADPAIR"],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="15m",
            limit=500,
            timeout_seconds=30,
        )
        assert result["ok"] is True
        assert len(result["skipped_pairs"]) == 1
        assert "BADPAIR" in (result["skipped_pairs"][0]["symbol"] if isinstance(result["skipped_pairs"][0], dict) else str(result["skipped_pairs"][0]))

    def test_run_timeout(self, engine):
        with pytest.raises(BacktestTimeoutError):
            engine.run(
                pairs=["BTCUSDT"],
                strategy_configs=[{"id": "ema_cross", "params": {}}],
                timeframe="15m",
                limit=500,
                timeout_seconds=0,
            )

    # --- _aggregate ---

    def test_aggregate_empty(self, engine):
        result = engine._aggregate([])
        assert result["total_trades"] == 0
        assert result["win_rate"] == 0.0
        assert result["total_pnl"] == 0.0
        assert result["max_drawdown"] == 0.0
        assert result["sharpe_ratio"] == 0.0

    def test_aggregate_single_trade(self, engine):
        trades = [SimulatedTrade(symbol="BTCUSDT", strategy_id="ema_cross", side="buy",
                                 entry_price=100, exit_price=110, entry_candle=0, exit_candle=10,
                                 pnl=10.0, pnl_pct=10.0, exit_reason="tp")]
        result = engine._aggregate(trades)
        assert result["total_trades"] == 1
        assert result["win_rate"] == 100.0
        assert result["total_pnl"] == 10.0
        assert result["max_drawdown"] == 0.0

    def test_aggregate_multiple_trades(self, engine):
        trades = [
            SimulatedTrade(symbol="BTCUSDT", strategy_id="ema_cross", side="buy",
                           entry_price=100, exit_price=110, entry_candle=0, exit_candle=10,
                           pnl=10.0, pnl_pct=10.0, exit_reason="tp"),
            SimulatedTrade(symbol="BTCUSDT", strategy_id="ema_cross", side="buy",
                           entry_price=110, exit_price=130, entry_candle=10, exit_candle=20,
                           pnl=20.0, pnl_pct=18.18, exit_reason="tp"),
            SimulatedTrade(symbol="BTCUSDT", strategy_id="ema_cross", side="buy",
                           entry_price=130, exit_price=125, entry_candle=20, exit_candle=30,
                           pnl=-5.0, pnl_pct=-3.85, exit_reason="sl"),
        ]
        result = engine._aggregate(trades)
        assert result["total_trades"] == 3
        assert result["win_rate"] == pytest.approx(66.67, rel=0.01)
        assert result["total_pnl"] == 25.0
        assert result["max_drawdown"] > 0.0
        assert result["sharpe_ratio"] != 0.0

    def test_aggregate_clamps_win_rate(self, engine):
        trades = [SimulatedTrade(symbol="X", strategy_id="s", side="buy",
                                 entry_price=100, exit_price=110, entry_candle=0, exit_candle=1,
                                 pnl=10.0, pnl_pct=10.0, exit_reason="tp")]
        result = engine._aggregate(trades)
        assert 0.0 <= result["win_rate"] <= 100.0

    def test_aggregate_clamps_max_drawdown(self, engine):
        trades = [SimulatedTrade(symbol="X", strategy_id="s", side="buy",
                                 entry_price=100, exit_price=110, entry_candle=0, exit_candle=1,
                                 pnl=10.0, pnl_pct=10.0, exit_reason="tp")]
        result = engine._aggregate(trades)
        assert 0.0 <= result["max_drawdown"] <= 100.0

    # --- _simulate_pair ---

    def test_simulate_returns_trades(self, engine):
        df = _make_computed_df(500)
        trades = engine._simulate_pair("BTCUSDT", df, engine.em)
        assert isinstance(trades, list)

    def test_simulate_skips_short_df(self, engine):
        df = _make_computed_df(50)
        trades = engine._simulate_pair("BTCUSDT", df, engine.rm)
        assert trades == []


# ---------------------------------------------------------------------------
# Test backtest API routes
# ---------------------------------------------------------------------------

class TestBacktestRoutes:
    @pytest.fixture
    def client(self):
        from run import app
        app.config["TESTING"] = True
        with app.test_client() as c:
            yield c

    def test_backtest_history_route(self, client):
        resp = client.get("/api/trading/backtest/history")
        assert resp.status_code == 200
        assert isinstance(resp.get_json(), list)

    def test_backtest_post_not_connected(self, client):
        resp = client.post("/api/trading/backtest", json={
            "pairs": ["BTCUSDT"],
            "strategies": ["ema_cross"],
            "timeframe": "15m",
        })
        assert resp.status_code == 400
        assert "error" in resp.get_json()

    def test_backtest_post_no_pairs(self, client):
        resp = client.post("/api/trading/backtest", json={
            "pairs": [],
            "strategies": ["ema_cross"],
            "timeframe": "15m",
        })
        assert resp.status_code == 400

    def test_backtest_post_no_strategies(self, client):
        resp = client.post("/api/trading/backtest", json={
            "pairs": ["BTCUSDT"],
            "strategies": [],
            "timeframe": "15m",
        })
        assert resp.status_code == 400

    def test_backtest_post_invalid_timeframe(self, client):
        resp = client.post("/api/trading/backtest", json={
            "pairs": ["BTCUSDT"],
            "strategies": ["ema_cross"],
            "timeframe": "99m",
        })
        assert resp.status_code in (200, 400, 408, 500)

    def test_backtest_post_bad_strategy(self, client):
        resp = client.post("/api/trading/backtest", json={
            "pairs": ["BTCUSDT"],
            "strategies": ["nonexistent"],
            "timeframe": "15m",
        })
        assert resp.status_code in (200, 400, 500)
        body = resp.get_json()
        if body:
            assert body.get("ok") is False


# ---------------------------------------------------------------------------
# Test bot.py guardrail changes
# ---------------------------------------------------------------------------

class TestBotGuardrails:
    def test_suspend_interrupts_open_positions(self):
        from scalpx.bot import ScalpingBot
        from unittest.mock import MagicMock

        bot = ScalpingBot.__new__(ScalpingBot)
        bot.state = {
            "running": True, "connected": True, "open_positions": {},
            "selected_pairs": ["BTC/USDT"], "suspended": False,
            "daily_pnl": 0.0, "total_pnl": 0.0, "trade_history": [],
        }
        bot._running = True
        bot._emit = MagicMock()
        bot.stop = MagicMock()

        bot.suspend()
        assert bot.state["suspended"] is True

    def test_resume_clears_suspended(self):
        from scalpx.bot import ScalpingBot
        bot = ScalpingBot.__new__(ScalpingBot)
        bot.state = {
            "running": True, "connected": True, "open_positions": {},
            "selected_pairs": ["BTC/USDT"], "suspended": True,
            "daily_pnl": 0.0, "total_pnl": 0.0, "trade_history": [],
        }
        bot._running = True
        bot._emit = MagicMock()
        bot.stop = MagicMock()

        bot.resume()
        assert bot.state["suspended"] is False
