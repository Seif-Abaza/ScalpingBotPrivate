"""Tests for all trading strategies."""

import pytest
import pandas as pd
from scalpx.strategies import (
    EMACrossover,
    RSIBBReversion,
    MACDMomentum,
    VWAPPullback,
    MultiLayer,
    SuperTrendMomentum,
    IchimokuCloudBreak,
    DonchianBreakout,
    ADXTrend,
    CustomStrategy,
    build_strategy,
    STRATEGY_MAP,
)


def _df(cols, n=5):
    return pd.DataFrame(
        {k: v if isinstance(v, list) else [v] * n for k, v in cols.items()}
    )


class TestEMA:
    def test_buy(self):
        assert (
            EMACrossover({"fast": 9, "slow": 21}).signal(
                _df(
                    {
                        "ema_9": [10, 10, 10, 10, 12],
                        "ema_21": [11, 11, 11, 11, 11],
                        "close": [10.5] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "BUY"
        )

    def test_sell(self):
        assert (
            EMACrossover({"fast": 9, "slow": 21}).signal(
                _df(
                    {
                        "ema_9": [12, 12, 12, 12, 10],
                        "ema_21": [11, 11, 11, 11, 11],
                        "close": [11.5] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "SELL"
        )

    def test_hold(self):
        assert (
            EMACrossover({"fast": 9, "slow": 21}).signal(
                _df(
                    {
                        "ema_9": [12, 12, 12, 12, 12],
                        "ema_21": [11, 11, 11, 11, 11],
                        "close": [11.5] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "HOLD"
        )

    def test_short(self):
        assert (
            EMACrossover().signal(
                _df({"ema_9": [12], "ema_21": [11], "close": [11.5]}, 1)
            )
            == "HOLD"
        )


class TestRSIBB:
    def test_buy(self):
        assert (
            RSIBBReversion({"oversold": 30, "overbought": 70}).signal(
                _df(
                    {
                        "rsi": [25, 28, 29, 30, 32],
                        "close": [93, 93, 93, 93, 93],
                        "bb_lower": [93] * 5,
                        "bb_upper": [107] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "BUY"
        )

    def test_sell(self):
        assert (
            RSIBBReversion({"oversold": 30, "overbought": 70}).signal(
                _df(
                    {
                        "rsi": [75, 72, 71, 70, 68],
                        "close": [107, 107, 107, 107, 107],
                        "bb_lower": [93] * 5,
                        "bb_upper": [107] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "SELL"
        )


class TestMACD:
    def test_buy(self):
        assert (
            MACDMomentum().signal(
                _df(
                    {
                        "macd_hist": [-0.5, -0.3, -0.1, 0.0, 0.2],
                        "macd": [-0.3, -0.2, -0.1, 0.0, 0.1],
                        "close": [100] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "BUY"
        )

    def test_sell(self):
        assert (
            MACDMomentum().signal(
                _df(
                    {
                        "macd_hist": [0.5, 0.3, 0.1, 0.0, -0.2],
                        "macd": [0.3, 0.2, 0.1, 0.0, -0.1],
                        "close": [100] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "SELL"
        )


class TestVWAP:
    def test_buy(self):
        assert (
            VWAPPullback().signal(
                _df(
                    {
                        "close": [99, 100, 100, 100, 102],
                        "vwap": [100.5] * 5,
                        "ema_9": [101, 101, 101, 101, 102],
                        "ema_21": [100, 100, 100, 100, 100],
                        "volume": [1000] * 5,
                    }
                )
            )
            == "BUY"
        )


class TestSuperTrend:
    def test_buy(self):
        assert (
            SuperTrendMomentum({"period": 10, "multiplier": 3.0}).signal(
                _df(
                    {
                        "supertrend_dir_10_3.0": [-1, -1, -1, -1, 1],
                        "close": [100] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "BUY"
        )

    def test_sell(self):
        assert (
            SuperTrendMomentum({"period": 10, "multiplier": 3.0}).signal(
                _df(
                    {
                        "supertrend_dir_10_3.0": [1, 1, 1, 1, -1],
                        "close": [100] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "SELL"
        )


class TestIchimoku:
    def test_buy(self):
        assert (
            IchimokuCloudBreak().signal(
                _df(
                    {
                        "ichi_tenkan": [100, 101, 101, 101, 105],
                        "ichi_kijun": [101] * 5,
                        "ichi_senkou_a": [101] * 5,
                        "ichi_senkou_b": [99] * 5,
                        "close": [100, 102, 103, 104, 105],
                        "volume": [1000] * 5,
                    }
                )
            )
            == "BUY"
        )

    def test_hold(self):
        assert (
            IchimokuCloudBreak().signal(
                _df({"close": [100, 101, 102], "volume": [1000] * 3})
            )
            == "HOLD"
        )


class TestDonchian:
    def test_buy(self):
        assert (
            DonchianBreakout({"period": 20}).signal(
                _df(
                    {
                        "dc_upper": [105] * 5,
                        "dc_lower": [95] * 5,
                        "dc_middle": [100] * 5,
                        "close": [103, 103, 103, 104, 106],
                        "volume": [1000] * 5,
                    }
                )
            )
            == "BUY"
        )


class TestADX:
    def test_buy(self):
        assert (
            ADXTrend({"threshold": 25}).signal(
                _df(
                    {
                        "adx": [20, 22, 24, 24, 30],
                        "di_plus": [20, 22, 23, 24, 30],
                        "di_minus": [25, 24, 24, 25, 15],
                        "close": [100] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "BUY"
        )

    def test_sell(self):
        assert (
            ADXTrend({"threshold": 25}).signal(
                _df(
                    {
                        "adx": [20, 22, 24, 24, 30],
                        "di_plus": [25, 24, 24, 25, 15],
                        "di_minus": [20, 22, 23, 24, 30],
                        "close": [100] * 5,
                        "volume": [1000] * 5,
                    }
                )
            )
            == "SELL"
        )


class TestCustom:
    def test_buy(self):
        assert (
            CustomStrategy(
                "T", [{"indicator": "rsi", "operator": "<", "value": 50}], []
            ).signal(_df({"rsi": [40, 45, 48], "close": [100, 101, 102]}))
            == "BUY"
        )

    def test_sell(self):
        assert (
            CustomStrategy(
                "T", [], [{"indicator": "rsi", "operator": ">", "value": 70}]
            ).signal(_df({"rsi": [60, 65, 72], "close": [100, 101, 102]}))
            == "SELL"
        )

    def test_hold(self):
        assert (
            CustomStrategy(
                "T",
                [{"indicator": "rsi", "operator": "<", "value": 30}],
                [{"indicator": "rsi", "operator": ">", "value": 70}],
            ).signal(_df({"rsi": [50, 50, 50], "close": [100, 101, 102]}))
            == "HOLD"
        )

    def test_cross_above(self):
        assert (
            CustomStrategy(
                "T",
                [{"indicator": "ema_9", "operator": "cross_above", "value": 10}],
                [],
            ).signal(_df({"ema_9": [9, 10, 12], "close": [100, 101, 102]}))
            == "BUY"
        )

    def test_cross_below(self):
        assert (
            CustomStrategy(
                "T",
                [],
                [{"indicator": "ema_9", "operator": "cross_below", "value": 10}],
            ).signal(_df({"ema_9": [12, 11, 9], "close": [100, 101, 102]}))
            == "SELL"
        )

    def test_missing(self):
        assert (
            CustomStrategy(
                "T", [{"indicator": "rsi", "operator": "<", "value": 50}], []
            ).signal(_df({"close": [100, 101, 102]}))
            == "HOLD"
        )


class TestBuild:
    def test_known(self):
        assert isinstance(
            build_strategy({"id": "ema_cross", "params": {}}), EMACrossover
        )

    def test_custom(self):
        assert isinstance(
            build_strategy(
                {
                    "id": "custom_1",
                    "name": "C",
                    "buy_conditions": [],
                    "sell_conditions": [],
                }
            ),
            CustomStrategy,
        )

    def test_all_valid(self, computed_df):
        for sid, cls in STRATEGY_MAP.items():
            assert cls({}).signal(computed_df) in ("BUY", "SELL", "HOLD"), sid
