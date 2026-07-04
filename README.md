# SCALPX Framework v2.0

Professional modular algorithmic scalping framework with event-driven architecture.

## Architecture

```
scalpx-framework/
├── config/          # YAML-based configuration with env overrides
├── scalpx/
│   ├── core/        # Event bus, engine, type definitions, registry
│   ├── exchange/    # Exchange adapters (ByBit, Binance) with factory
│   ├── strategies/  # 15+ strategies with plugin registry
│   ├── indicators/  # 60+ indicators organized by category
│   ├── risk/        # Position sizing, portfolio risk, circuit breakers
│   ├── orders/      # Order management with retry/recovery
│   ├── position/    # Position tracking, partial TP, trailing stops
│   ├── execution/   # TWAP, VWAP, iceberg algorithms
│   ├── data/        # REST + WebSocket data feeds, order book
│   ├── backtest/    # Historical replay, paper trading, optimization
│   ├── notifications/ # Telegram, Discord, Email, Webhook
│   ├── database/    # SQLAlchemy with repository pattern
│   ├── logging/     # Structured multi-file logging
│   └── utils/       # Helpers and utilities
├── tests/           # Comprehensive test suite
├── dashboard/       # Flask + SocketIO dashboard
└── migrations/      # Alembic migrations
```

## Quick Start

```bash
pip install -e ".[dev,dashboard]"
cp config/default.yaml config/local.yaml  # Edit with your settings
python -m scalpx.core.engine
```

## Configuration

All settings live in `config/default.yaml` with environment variable overrides:

```yaml
exchange:
  id: bybit
  api_key: ${BYBIT_API_KEY}
  api_secret: ${BYBIT_API_SECRET}
  sandbox: true
```

## Strategies

| Strategy | ID | Description |
|----------|-----|-------------|
| EMA Cross | `ema_cross` | EMA 9/21 crossover with spread filter |
| MACD | `macd_momentum` | MACD histogram zero-cross |
| RSI + BB | `rsi_reversion` | RSI + Bollinger mean reversion |
| Bollinger | `bollinger` | Bollinger band bounce/breakout |
| VWAP | `vwap_pullback` | VWAP pullback entries |
| SuperTrend | `supertrend_momentum` | SuperTrend direction flip |
| Grid | `grid` | Grid trading with configurable levels |
| DCA | `dca` | Dollar-cost averaging on dips |
| Breakout | `breakout` | Support/resistance breakout |
| Mean Reversion | `mean_reversion` | Statistical mean reversion |
| Scalping | `scalping` | Multi-indicator scalping |
| Volume Spike | `volume_spike` | Volume anomaly detection |
| ATR Breakout | `atr_breakout` | ATR-based breakout |
| Percentage Trigger | `percentage_trigger` | Price drop/rise trigger with ping-pong |
| Combination | `combination` | AND/OR logic combining multiple strategies |

## License

MIT
