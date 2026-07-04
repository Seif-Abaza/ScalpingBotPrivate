"""YAML-based configuration loader with environment variable overrides."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


_ENV_PATTERN = re.compile(r"\$\{([^}:]+)(?::([^}]*))?\}")


def _resolve_env_vars(obj: Any) -> Any:
    """Recursively resolve ${VAR} and ${VAR:default} in config values."""
    if isinstance(obj, str):
        def _replace(m: re.Match) -> str:
            var_name = m.group(1)
            default = m.group(2) if m.group(2) is not None else ""
            return os.environ.get(var_name, default)
        return _ENV_PATTERN.sub(_replace, obj)
    if isinstance(obj, dict):
        return {k: _resolve_env_vars(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_resolve_env_vars(v) for v in obj]
    return obj


# ─── Pydantic Config Models ─────────────────────────────────────────────────

class ExchangeConfig(BaseModel):
    id: str = "bybit"
    api_key: str = ""
    api_secret: str = ""
    sandbox: bool = True
    trading_mode: str = "futures"
    rate_limit: bool = True


class TradingConfig(BaseModel):
    symbols: list[str] = Field(default_factory=list)
    timeframe: str = "1m"
    max_symbols: int = 5
    poll_interval_seconds: int = 5


class RiskConfig(BaseModel):
    investment_amount: float = 100.0
    max_risk_per_trade_pct: float = 1.0
    daily_loss_limit_pct: float = 3.0
    max_drawdown_pct: float = 10.0
    max_open_positions: int = 5
    max_leverage: int = 10
    daily_profit_target_pct: float = 2.0
    risk_reward_ratio: float = 2.0
    sl_atr_multiplier: float = 1.5
    use_trailing_stop: bool = True
    trailing_stop_pct: float = 0.3
    trailing_stop_activation_pct: float = 0.5
    breakeven_activation_pct: float = 0.3
    max_position_timeout_hours: float = 24.0
    cooldown_after_loss_seconds: int = 300
    max_slippage_pct: float = 0.5
    max_spread_pct: float = 0.3
    circuit_breaker: dict = Field(default_factory=lambda: {"enabled": True, "consecutive_losses": 5, "pause_minutes": 30})
    kill_switch: dict = Field(default_factory=lambda: {"enabled": False, "daily_loss_pct": 5.0})
    volatility_filter: dict = Field(default_factory=lambda: {"enabled": False, "min_atr_pct": 0.1, "max_atr_pct": 5.0})


class PartialTPLevel(BaseModel):
    pct: float
    target_atr: float


class PositionConfig(BaseModel):
    partial_tp: dict = Field(default_factory=lambda: {"enabled": True, "levels": [{"pct": 25, "target_atr": 1.0}, {"pct": 25, "target_atr": 2.0}, {"pct": 50, "target_atr": 3.0}]})
    dynamic_sl: dict = Field(default_factory=lambda: {"enabled": True, "method": "atr"})
    scaling: dict = Field(default_factory=lambda: {"enabled": False, "max_scale_ins": 2, "scale_in_pct": 50})


class OrdersConfig(BaseModel):
    retry: dict = Field(default_factory=lambda: {"max_attempts": 3, "backoff_base_seconds": 1.0, "backoff_multiplier": 2.0})
    default_type: str = "market"
    post_only: bool = False
    time_in_force: str = "GTC"


class NotificationChannelConfig(BaseModel):
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""
    webhook_url: str = ""
    url: str = ""
    secret: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    from_addr: str = ""
    to_addr: str = ""


class NotificationsConfig(BaseModel):
    telegram: NotificationChannelConfig = Field(default_factory=NotificationChannelConfig)
    discord: NotificationChannelConfig = Field(default_factory=NotificationChannelConfig)
    email: NotificationChannelConfig = Field(default_factory=NotificationChannelConfig)
    webhook: NotificationChannelConfig = Field(default_factory=NotificationChannelConfig)


class DatabaseConfig(BaseModel):
    url: str = "sqlite:///scalpx.db"
    echo: bool = False


class LoggingConfig(BaseModel):
    level: str = "INFO"
    console: bool = True
    files: dict = Field(default_factory=lambda: {"enabled": True, "directory": "logs", "max_size_mb": 50, "backup_count": 5})
    separate_files: dict = Field(default_factory=lambda: {
        "orders": "logs/orders.log",
        "errors": "logs/errors.log",
        "strategy": "logs/strategy.log",
        "exchange": "logs/exchange.log",
        "performance": "logs/performance.log",
    })


class DashboardConfig(BaseModel):
    enabled: bool = True
    host: str = "0.0.0.0"
    port: int = 5000
    backend: str = "textual"


class BacktestConfig(BaseModel):
    default_timeframe: str = "1m"
    default_limit: int = 1000
    timeout_seconds: int = 30
    fees_pct: float = 0.1
    slippage_pct: float = 0.05


class DataFeedConfig(BaseModel):
    orderbook: dict = Field(default_factory=lambda: {"enabled": False, "depth": 20})
    websocket: dict = Field(default_factory=lambda: {"enabled": False, "reconnect_seconds": 5})


class Config(BaseModel):
    """Root configuration."""
    exchange: ExchangeConfig = Field(default_factory=ExchangeConfig)
    trading: TradingConfig = Field(default_factory=TradingConfig)
    strategies: list[dict] = Field(default_factory=list)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    position: PositionConfig = Field(default_factory=PositionConfig)
    orders: OrdersConfig = Field(default_factory=OrdersConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    dashboard: DashboardConfig = Field(default_factory=DashboardConfig)
    backtest: BacktestConfig = Field(default_factory=BacktestConfig)
    data_feed: DataFeedConfig = Field(default_factory=DataFeedConfig)


def load_config(
    config_path: str | Path | None = None,
    overrides: dict[str, Any] | None = None,
) -> Config:
    """Load configuration from YAML file with env var resolution.

    Args:
        config_path: Path to YAML config. Defaults to config/default.yaml.
        overrides: Dict of overrides merged on top.

    Returns:
        Fully resolved Config instance.
    """
    if config_path is None:
        config_path = Path(__file__).parent / "default.yaml"
    config_path = Path(config_path)

    if config_path.exists():
        with open(config_path) as f:
            raw = yaml.safe_load(f) or {}
    else:
        raw = {}

    # Resolve environment variables
    resolved = _resolve_env_vars(raw)

    # Apply overrides
    if overrides:
        _deep_merge(resolved, overrides)

    return Config(**resolved)


def _deep_merge(base: dict, override: dict) -> dict:
    """Deep merge override into base (mutates base)."""
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
    return base
