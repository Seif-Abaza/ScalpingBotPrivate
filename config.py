"""Central configuration loaded from environment."""

import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///scalpx.db")
FLASK_SECRET = os.getenv("FLASK_SECRET", os.urandom(24).hex())

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

EXCHANGES = {
    "binance": {
        "api_key": os.getenv("BINANCE_API_KEY", ""),
        "api_secret": os.getenv("BINANCE_API_SECRET", ""),
    },
    "bybit": {
        "api_key": os.getenv("BYBIT_API_KEY", ""),
        "api_secret": os.getenv("BYBIT_API_SECRET", ""),
    },
}

DEFAULT_RISK = {
    "max_risk_per_trade": 1.0,
    "daily_loss_limit": 3.0,
    "max_drawdown": 10.0,
    "max_open_trades": 5,
    "use_trailing_stop": True,
    "trailing_stop_pct": 0.3,
    "risk_reward_ratio": 2.0,
    "sl_atr_multiplier": 1.5,
}

DEFAULT_STRATEGIES = [
    {
        "id": "ema_cross",
        "name": "EMA Crossover (9/21)",
        "enabled": True,
        "params": {"fast": 9, "slow": 21},
    },
    {
        "id": "rsi_reversion",
        "name": "RSI + BB Reversion",
        "enabled": False,
        "params": {"period": 14, "oversold": 30, "overbought": 70},
    },
    {"id": "macd_momentum", "name": "MACD Momentum", "enabled": False, "params": {}},
    {"id": "vwap_pullback", "name": "VWAP Pullback", "enabled": False, "params": {}},
    {
        "id": "multi_layer",
        "name": "Multi-Layer (RSI+EMA+ATR)",
        "enabled": False,
        "params": {"rsi_low": 35, "rsi_high": 65, "ema_fast": 9, "ema_slow": 21},
    },
    {
        "id": "supertrend_momentum",
        "name": "SuperTrend Momentum",
        "enabled": False,
        "params": {"period": 10, "multiplier": 3.0},
    },
    {
        "id": "ichimoku_cloud",
        "name": "Ichimoku Cloud Break",
        "enabled": False,
        "params": {},
    },
    {
        "id": "donchian_breakout",
        "name": "Donchian Breakout",
        "enabled": False,
        "params": {"period": 20},
    },
    {
        "id": "adx_trend",
        "name": "ADX Trend Strength",
        "enabled": False,
        "params": {"threshold": 25},
    },
    {"id": "bb_squeeze", "name": "Bollinger Squeeze", "enabled": False, "params": {}},
    {
        "id": "stoch_rsi",
        "name": "Stochastic + RSI Reversal",
        "enabled": False,
        "params": {},
    },
    {
        "id": "volume_breakout",
        "name": "Volume Breakout",
        "enabled": False,
        "params": {},
    },
    {
        "id": "keltner_squeeze",
        "name": "Keltner Squeeze",
        "enabled": False,
        "params": {},
    },
]
