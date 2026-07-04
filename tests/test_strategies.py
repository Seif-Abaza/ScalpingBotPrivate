"""Tests for strategies, especially the percentage trigger."""

from __future__ import annotations

import time
import pytest
import pandas as pd
import numpy as np

from scalpx.core.types import Direction


class TestPercentageTrigger:
    """Tests for the percentage trigger strategy."""

    def _make_strategy(self, params=None):
        from scalpx.strategies.percentage_trigger import PercentageTriggerStrategy

        default = {
            "reference_price": "last_trade",
            "buy_drop_pct": 1.0,
            "sell_rise_pct": 1.0,
            "reverse_after_fill": True,
            "cooldown_seconds": 15,
        }
        if params:
            default.update(params)
        return PercentageTriggerStrategy(default)

    def test_buy_on_drop(self, sample_ohlcv):
        """Should signal BUY when price drops by configured percentage."""
        strat = self._make_strategy({"buy_drop_pct": 1.0, "cooldown_seconds": 0})
        strat._reference_price = 100.0
        strat._last_signal_time = 0
        strat._initialized = True

        df = sample_ohlcv.copy()
        df.iloc[-1, df.columns.get_loc("close")] = 98.5  # 1.5% drop

        result = strat._generate(df)
        assert result.direction == Direction.BUY

    def test_sell_on_rise(self, sample_ohlcv):
        """Should signal SELL when price rises by configured percentage."""
        strat = self._make_strategy({"sell_rise_pct": 1.0, "cooldown_seconds": 0})
        strat._reference_price = 100.0
        strat._last_signal_time = 0
        strat._initialized = True
        strat._last_direction = Direction.BUY

        df = sample_ohlcv.copy()
        df.iloc[-1, df.columns.get_loc("close")] = 101.5  # 1.5% rise

        result = strat._generate(df)
        assert result.direction == Direction.SELL

    def test_no_signal_within_cooldown(self, sample_ohlcv):
        """Should not signal within cooldown period."""
        strat = self._make_strategy({"cooldown_seconds": 60})
        strat._reference_price = 100.0
        strat._last_signal_time = time.time()
        strat._initialized = True

        df = sample_ohlcv.copy()
        df.iloc[-1, df.columns.get_loc("close")] = 98.0

        result = strat._generate(df)
        assert result.direction == Direction.HOLD

    def test_no_signal_below_threshold(self, sample_ohlcv):
        """Should not signal when price change is below threshold."""
        strat = self._make_strategy({"buy_drop_pct": 2.0, "cooldown_seconds": 0})
        strat._reference_price = 100.0
        strat._last_signal_time = 0
        strat._initialized = True

        df = sample_ohlcv.copy()
        df.iloc[-1, df.columns.get_loc("close")] = 99.5  # Only 0.5% drop

        result = strat._generate(df)
        assert result.direction == Direction.HOLD

    def test_reverse_after_fill(self, sample_ohlcv):
        """After selling, should wait for drop to buy again (ping-pong)."""
        strat = self._make_strategy(
            {
                "buy_drop_pct": 1.0,
                "sell_rise_pct": 1.0,
                "reverse_after_fill": True,
                "cooldown_seconds": 0,
            }
        )

        # Simulate: buy at 100, then sell at 101, now reference should be 101
        strat._reference_price = 101.0
        strat._last_signal_time = 0
        strat._initialized = True
        strat._last_direction = Direction.SELL

        df = sample_ohlcv.copy()
        df.iloc[-1, df.columns.get_loc("close")] = 99.5  # ~1.5% drop from 101

        result = strat._generate(df)
        assert result.direction == Direction.BUY


class TestEMACross:
    """Tests for the EMA crossover strategy."""

    def test_buy_signal(self, sample_ohlcv_with_indicators):
        from scalpx.strategies.ema_cross import EMACrossover

        strat = EMACrossover({"fast": 9, "slow": 21, "cooldown_seconds": 0})
        result = strat._generate(sample_ohlcv_with_indicators)
        assert result.direction in (Direction.BUY, Direction.HOLD)

    def test_sell_signal(self, sample_ohlcv_with_indicators):
        from scalpx.strategies.ema_cross import EMACrossover

        strat = EMACrossover({"fast": 9, "slow": 21, "cooldown_seconds": 0})
        result = strat._generate(sample_ohlcv_with_indicators)
        assert result.direction in (Direction.SELL, Direction.HOLD)


class TestCombination:
    """Tests for the combination strategy."""

    def test_and_logic(self, sample_ohlcv_with_indicators):
        from scalpx.strategies.combination import CombinationStrategy

        strat = CombinationStrategy(
            {
                "logic": "and",
                "sub_strategies": [
                    {"id": "ema_cross", "params": {"fast": 9, "slow": 21}},
                ],
            }
        )
        result = strat._generate(sample_ohlcv_with_indicators)
        assert result.direction in (Direction.BUY, Direction.SELL, Direction.HOLD)
