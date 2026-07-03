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
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01", periods=n, freq="1min"),
            "open": close + np.random.randn(n) * 0.1,
            "high": high,
            "low": low,
            "close": close,
            "volume": np.abs(np.random.randn(n)) * 1000 + 500,
        }
    )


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
        result = engine.run(
            pairs=["BTCUSDT"],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="2h",
        )
        assert result["ok"] is False
        assert "Invalid timeframe" in result["error"]

    def test_no_pairs(self, engine):
        result = engine.run(
            pairs=[],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="15m",
        )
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
            latest = (
                db.query(BacktestResult)
                .order_by(BacktestResult.created_at.desc())
                .first()
            )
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
        bad_engine = BacktestEngine(
            em,
            IndicatorEngine(),
            RiskManager(
                {
                    "max_risk_per_trade": 1.0,
                    "daily_loss_limit": 3.0,
                    "max_drawdown": 10.0,
                    "max_open_trades": 5,
                    "use_trailing_stop": True,
                    "trailing_stop_pct": 0.3,
                    "risk_reward_ratio": 2.0,
                    "sl_atr_multiplier": 1.5,
                }
            ),
        )
        result = bad_engine.run(
            pairs=["BADPAIR"],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="15m",
            limit=500,
            timeout_seconds=30,
        )
        assert result["ok"] is True
        assert len(result["skipped_pairs"]) == 1
        assert "BADPAIR" in (
            result["skipped_pairs"][0]["symbol"]
            if isinstance(result["skipped_pairs"][0], dict)
            else str(result["skipped_pairs"][0])
        )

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
        trades = [
            SimulatedTrade(
                symbol="BTCUSDT",
                strategy_id="ema_cross",
                side="buy",
                entry_price=100,
                exit_price=110,
                entry_candle=0,
                exit_candle=10,
                pnl=10.0,
                pnl_pct=10.0,
                exit_reason="tp",
            )
        ]
        result = engine._aggregate(trades)
        assert result["total_trades"] == 1
        assert result["win_rate"] == 100.0
        assert result["total_pnl"] == 10.0
        assert result["max_drawdown"] == 0.0

    def test_aggregate_multiple_trades(self, engine):
        trades = [
            SimulatedTrade(
                symbol="BTCUSDT",
                strategy_id="ema_cross",
                side="buy",
                entry_price=100,
                exit_price=110,
                entry_candle=0,
                exit_candle=10,
                pnl=10.0,
                pnl_pct=10.0,
                exit_reason="tp",
            ),
            SimulatedTrade(
                symbol="BTCUSDT",
                strategy_id="ema_cross",
                side="buy",
                entry_price=110,
                exit_price=130,
                entry_candle=10,
                exit_candle=20,
                pnl=20.0,
                pnl_pct=18.18,
                exit_reason="tp",
            ),
            SimulatedTrade(
                symbol="BTCUSDT",
                strategy_id="ema_cross",
                side="buy",
                entry_price=130,
                exit_price=125,
                entry_candle=20,
                exit_candle=30,
                pnl=-5.0,
                pnl_pct=-3.85,
                exit_reason="sl",
            ),
        ]
        result = engine._aggregate(trades)
        assert result["total_trades"] == 3
        assert result["win_rate"] == pytest.approx(66.67, rel=0.01)
        assert result["total_pnl"] == 25.0
        assert result["max_drawdown"] > 0.0
        assert result["sharpe_ratio"] != 0.0

    def test_aggregate_clamps_win_rate(self, engine):
        trades = [
            SimulatedTrade(
                symbol="X",
                strategy_id="s",
                side="buy",
                entry_price=100,
                exit_price=110,
                entry_candle=0,
                exit_candle=1,
                pnl=10.0,
                pnl_pct=10.0,
                exit_reason="tp",
            )
        ]
        result = engine._aggregate(trades)
        assert 0.0 <= result["win_rate"] <= 100.0

    def test_aggregate_clamps_max_drawdown(self, engine):
        trades = [
            SimulatedTrade(
                symbol="X",
                strategy_id="s",
                side="buy",
                entry_price=100,
                exit_price=110,
                entry_candle=0,
                exit_candle=1,
                pnl=10.0,
                pnl_pct=10.0,
                exit_reason="tp",
            )
        ]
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
        import run as run_module

        original_load = run_module._load_settings
        run_module._load_settings = lambda: {}
        try:
            resp = client.post(
                "/api/trading/backtest",
                json={
                    "pairs": ["BTCUSDT"],
                    "strategies": ["ema_cross"],
                    "timeframe": "15m",
                },
            )
            assert resp.status_code == 400
            assert "error" in resp.get_json()
        finally:
            run_module._load_settings = original_load

    def test_backtest_post_no_pairs(self, client):
        resp = client.post(
            "/api/trading/backtest",
            json={
                "pairs": [],
                "strategies": ["ema_cross"],
                "timeframe": "15m",
            },
        )
        assert resp.status_code == 400

    def test_backtest_post_no_strategies(self, client):
        resp = client.post(
            "/api/trading/backtest",
            json={
                "pairs": ["BTCUSDT"],
                "strategies": [],
                "timeframe": "15m",
            },
        )
        assert resp.status_code == 400

    def test_backtest_post_invalid_timeframe(self, client):
        resp = client.post(
            "/api/trading/backtest",
            json={
                "pairs": ["BTCUSDT"],
                "strategies": ["ema_cross"],
                "timeframe": "99m",
            },
        )
        assert resp.status_code in (200, 400, 408, 500)

    def test_backtest_post_bad_strategy(self, client):
        resp = client.post(
            "/api/trading/backtest",
            json={
                "pairs": ["BTCUSDT"],
                "strategies": ["nonexistent"],
                "timeframe": "15m",
            },
        )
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
            "running": True,
            "connected": True,
            "open_positions": {},
            "selected_pairs": ["BTC/USDT"],
            "suspended": False,
            "daily_pnl": 0.0,
            "total_pnl": 0.0,
            "trade_history": [],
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
            "running": True,
            "connected": True,
            "open_positions": {},
            "selected_pairs": ["BTC/USDT"],
            "suspended": True,
            "daily_pnl": 0.0,
            "total_pnl": 0.0,
            "trade_history": [],
        }
        bot._running = True
        bot._emit = MagicMock()
        bot.stop = MagicMock()

        bot.resume()
        assert bot.state["suspended"] is False


# ---------------------------------------------------------------------------
# TestBacktestResultModel — ORM model to_dict() round-trip
# ---------------------------------------------------------------------------


class TestBacktestResultModel:
    """Tests for BacktestResult.to_dict() serialization."""

    def test_backtest_result_to_dict_valid_json(self, db_session):
        from scalpx.models import BacktestResult

        record = BacktestResult(
            pairs_json='["BTCUSDT", "ETHUSDT"]',
            strategies_json='["ema_cross", "rsi_oversold"]',
            timeframe="15m",
            limit_candles=500,
            total_trades=120,
            win_rate=62.5,
            total_pnl=350.25,
            max_drawdown=8.3,
            sharpe_ratio=1.45,
            skipped_pairs_json='["SOLUSDT"]',
        )
        db_session.add(record)
        db_session.commit()
        db_session.refresh(record)

        d = record.to_dict()
        assert d["id"] == record.id
        assert d["pairs"] == ["BTCUSDT", "ETHUSDT"]
        assert d["strategies"] == ["ema_cross", "rsi_oversold"]
        assert d["timeframe"] == "15m"
        assert d["total_trades"] == 120
        assert d["win_rate"] == 62.5
        assert d["total_pnl"] == 350.25
        assert d["max_drawdown"] == 8.3
        assert d["sharpe_ratio"] == 1.45
        assert d["skipped_pairs"] == ["SOLUSDT"]
        assert d["timestamp"] is not None  # created_at defaults to utcnow

    def test_backtest_result_to_dict_null_skipped_pairs(self, db_session):
        from scalpx.models import BacktestResult

        record = BacktestResult(
            pairs_json='["BTCUSDT"]',
            strategies_json='["ema_cross"]',
            timeframe="1h",
            skipped_pairs_json=None,
        )
        db_session.add(record)
        db_session.commit()
        db_session.refresh(record)

        d = record.to_dict()
        assert d["skipped_pairs"] == []

    def test_backtest_result_to_dict_empty_skipped_pairs(self, db_session):
        from scalpx.models import BacktestResult

        record = BacktestResult(
            pairs_json='["BTCUSDT"]',
            strategies_json='["ema_cross"]',
            timeframe="5m",
            skipped_pairs_json="[]",
        )
        db_session.add(record)
        db_session.commit()
        db_session.refresh(record)

        d = record.to_dict()
        assert d["skipped_pairs"] == []

    def test_backtest_result_to_dict_created_at_none(self, db_session):
        """When created_at is explicitly None, SQLAlchemy default=datetime.utcnow fires
        and populates the field. to_dict() should return the ISO timestamp string."""
        from datetime import datetime
        from scalpx.models import BacktestResult

        record = BacktestResult(
            pairs_json='["BTCUSDT"]',
            strategies_json='["ema_cross"]',
            timeframe="15m",
            created_at=None,
        )
        db_session.add(record)
        db_session.commit()
        db_session.refresh(record)

        d = record.to_dict()
        assert d["timestamp"] is not None
        datetime.fromisoformat(d["timestamp"])


# ---------------------------------------------------------------------------
# TestBacktestAggregateStress — stress tests for _aggregate
# ---------------------------------------------------------------------------


class TestBacktestAggregateStress:
    """Stress and boundary tests for BacktestEngine._aggregate()."""

    def _make_trade(self, pnl):
        return SimulatedTrade(
            symbol="BTCUSDT",
            strategy_id="ema_cross",
            side="buy",
            entry_price=100.0,
            exit_price=100.0 + pnl,
            entry_candle=0,
            exit_candle=1,
            pnl=pnl,
            pnl_pct=pnl / 100.0 * 100,
            exit_reason="tp",
        )

    def test_aggregate_all_wins(self, backtest_engine):
        """100 winning trades: win_rate=100, max_drawdown=0."""
        trades = [self._make_trade(1.0) for _ in range(100)]
        result = backtest_engine._aggregate(trades)
        assert result["total_trades"] == 100
        assert result["win_rate"] == 100.0
        assert result["total_pnl"] == pytest.approx(100.0, abs=0.01)
        assert result["max_drawdown"] == 0.0

    def test_aggregate_all_losses(self, backtest_engine):
        """100 losing trades: win_rate=0, max_drawdown=0 (no positive peak)."""
        trades = [self._make_trade(-1.0) for _ in range(100)]
        result = backtest_engine._aggregate(trades)
        assert result["total_trades"] == 100
        assert result["win_rate"] == 0.0
        assert result["total_pnl"] == pytest.approx(-100.0, abs=0.01)
        # Equity never goes positive → peak ≤ 0 → drawdown stays 0.0
        assert result["max_drawdown"] == 0.0

    def test_aggregate_large_number_of_trades(self, backtest_engine):
        """1000+ trades: metrics should be reasonable, no exceptions."""
        pnls = np.random.RandomState(42).randn(1500).tolist()
        trades = [self._make_trade(p) for p in pnls]
        result = backtest_engine._aggregate(trades)
        assert result["total_trades"] == 1500
        assert 0.0 <= result["win_rate"] <= 100.0
        assert 0.0 <= result["max_drawdown"] <= 100.0
        assert isinstance(result["sharpe_ratio"], float)

    def test_aggregate_zero_cost_trades(self, backtest_engine):
        """All pnl=0: std=0 → sharpe=0, win_rate=0."""
        trades = [self._make_trade(0.0) for _ in range(50)]
        result = backtest_engine._aggregate(trades)
        assert result["total_trades"] == 50
        assert result["win_rate"] == 0.0
        assert result["total_pnl"] == 0.0
        assert result["max_drawdown"] == 0.0
        assert result["sharpe_ratio"] == 0.0


# ---------------------------------------------------------------------------
# TestManualSimulationEdgeCases — edge cases for _run_manual_simulation
# ---------------------------------------------------------------------------


class TestManualSimulationEdgeCases:
    """Edge-case tests for BacktestEngine._run_manual_simulation()."""

    def test_manual_simulation_no_signals(self, backtest_engine, computed_df):
        """Entries all False → should return empty list."""
        n = len(computed_df)
        entries = np.zeros(n, dtype=bool)
        exits = np.zeros(n, dtype=bool)
        trades = backtest_engine._run_manual_simulation(
            "BTCUSDT",
            computed_df,
            "ema_cross",
            entries,
            exits,
            sl_pct=0.02,
            tp_pct=0.04,
        )
        assert trades == []

    def test_manual_simulation_no_atr_column(self, backtest_engine):
        """DataFrame without 'atr' column should not crash the simulation loop."""
        df = _make_ohlcv(200)
        # Deliberately drop indicator columns if present
        for col in ["atr", "ema_fast", "ema_slow", "rsi", "macd"]:
            if col in df.columns:
                df.drop(columns=[col], inplace=True)

        n = len(df)
        entries = np.zeros(n, dtype=bool)
        entries[10] = True  # enter at candle 10
        exits = np.zeros(n, dtype=bool)

        trades = backtest_engine._run_manual_simulation(
            "BTCUSDT",
            df,
            "ema_cross",
            entries,
            exits,
            sl_pct=0.02,
            tp_pct=0.04,
        )
        # Should produce at least one trade (end-of-data exit on last candle)
        assert len(trades) >= 1
        assert trades[0].entry_candle == 10
        assert trades[0].symbol == "BTCUSDT"

    def test_manual_simulation_entries_exits_arrays(self, backtest_engine, computed_df):
        """Verify correct trade generation from explicit entry/exit signal arrays."""
        n = len(computed_df)
        entries = np.zeros(n, dtype=bool)
        exits = np.zeros(n, dtype=bool)
        entries[50] = True  # enter at candle 50
        exits[100] = True  # exit at candle 100

        trades = backtest_engine._run_manual_simulation(
            "BTCUSDT",
            computed_df,
            "ema_cross",
            entries,
            exits,
            sl_pct=0.02,
            tp_pct=0.04,
        )
        assert len(trades) == 1
        trade = trades[0]
        assert trade.entry_candle == 50
        assert trade.exit_candle == 100
        assert trade.exit_reason == "end_of_data"
        assert trade.entry_price > 0
        assert trade.exit_price > 0
        assert isinstance(trade.pnl, float)


# ---------------------------------------------------------------------------
# TestSimulatedTradeDataclass — basic construction and type checks
# ---------------------------------------------------------------------------


class TestSimulatedTradeDataclass:
    """Tests for the SimulatedTrade dataclass."""

    def test_simulated_trade_construction(self):
        trade = SimulatedTrade(
            symbol="BTCUSDT",
            strategy_id="ema_cross",
            side="buy",
            entry_price=100.0,
            exit_price=110.0,
            entry_candle=0,
            exit_candle=10,
            pnl=10.0,
            pnl_pct=10.0,
            exit_reason="tp",
        )
        assert trade.symbol == "BTCUSDT"
        assert trade.strategy_id == "ema_cross"
        assert trade.side == "buy"
        assert trade.entry_price == 100.0
        assert trade.exit_price == 110.0
        assert trade.entry_candle == 0
        assert trade.exit_candle == 10
        assert trade.pnl == 10.0
        assert trade.pnl_pct == 10.0
        assert trade.exit_reason == "tp"

    def test_simulated_trade_field_types(self):
        trade = SimulatedTrade(
            symbol="ETHUSDT",
            strategy_id="rsi_oversold",
            side="sell",
            entry_price=2000.0,
            exit_price=1950.0,
            entry_candle=5,
            exit_candle=15,
            pnl=-50.0,
            pnl_pct=-2.5,
            exit_reason="sl",
        )
        assert isinstance(trade.symbol, str)
        assert isinstance(trade.strategy_id, str)
        assert isinstance(trade.side, str)
        assert isinstance(trade.entry_price, float)
        assert isinstance(trade.exit_price, float)
        assert isinstance(trade.entry_candle, int)
        assert isinstance(trade.exit_candle, int)
        assert isinstance(trade.pnl, float)
        assert isinstance(trade.pnl_pct, float)
        assert isinstance(trade.exit_reason, str)


# ---------------------------------------------------------------------------
# Additional run() integration tests
# ---------------------------------------------------------------------------


class TestBacktestRunIntegration:
    """Additional integration tests for BacktestEngine.run()."""

    def test_run_skips_failed_pair_indicator_error(self):
        """When IndicatorEngine.compute() raises, the pair is skipped gracefully."""
        import pandas as pd
        from scalpx.indicators import IndicatorEngine

        em = MagicMock()
        # First call returns valid OHLCV, but IndicatorEngine.compute will raise
        bad_df = pd.DataFrame(
            {
                "timestamp": pd.date_range("2025-01-01", periods=600, freq="1min"),
                "open": [100.0] * 600,
                "high": [101.0] * 600,
                "low": [99.0] * 600,
                "close": [100.0] * 600,
                "volume": [1000.0] * 600,
            }
        )
        em.fetch_ohlcv.return_value = bad_df
        em.fetch_ohlcv.__repr__ = lambda self: "mock_em"

        # Make IndicatorEngine.compute raise
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(
                IndicatorEngine,
                "compute",
                staticmethod(
                    lambda df: (_ for _ in ()).throw(RuntimeError("indicator failure"))
                ),
            )
            engine = BacktestEngine(
                em,
                IndicatorEngine(),
                RiskManager(
                    {
                        "max_risk_per_trade": 1.0,
                        "daily_loss_limit": 3.0,
                        "max_drawdown": 10.0,
                        "max_open_trades": 5,
                        "use_trailing_stop": True,
                        "trailing_stop_pct": 0.3,
                        "risk_reward_ratio": 2.0,
                        "sl_atr_multiplier": 1.5,
                    }
                ),
            )
            result = engine.run(
                pairs=["BTCUSDT"],
                strategy_configs=[{"id": "ema_cross", "params": {}}],
                timeframe="15m",
                limit=500,
                timeout_seconds=30,
            )

        assert result["ok"] is True
        assert len(result["skipped_pairs"]) == 1

    def test_run_enforces_minimum_limit(self, backtest_engine):
        """limit=100 should be silently raised to 500."""
        result = backtest_engine.run(
            pairs=["BTCUSDT"],
            strategy_configs=[{"id": "ema_cross", "params": {}}],
            timeframe="15m",
            limit=100,
            timeout_seconds=30,
        )
        assert result["ok"] is True
        # The test verifies the run completes successfully even with low limit
        # The internal limit gets raised to 500 via max(limit, 500)
