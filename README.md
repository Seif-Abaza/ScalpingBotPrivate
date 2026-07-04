# SCALPX Framework v2.0

Professional modular algorithmic scalping framework with event-driven architecture.

## Architecture

```
scalpx/
├── core/           # Event bus, engine, types, registry, DI container
├── exchange/       # Bybit adapter (adapter pattern)
├── strategies/     # 15 strategies + composite combiner
├── indicators/     # Trend, momentum, volatility, volume indicators
├── risk/           # Position sizing, circuit breakers, kill switch
├── orders/         # Order lifecycle with retry/recovery
├── position/       # Partial TP, trailing stop, breakeven
├── execution/      # TWAP, VWAP, iceberg algorithms
├── data/           # Market data feed aggregation
├── backtest/       # Historical replay + performance metrics
├── notifications/  # Telegram, Discord, email, webhook
├── database/       # SQLAlchemy ORM + repository pattern
├── logging/        # Structured multi-file logging
├── ml/             # ML module (extensible)
└── utils/          # Config loading, env resolution, helpers
dashboard/          # Textual TUI (replaces Flask web UI)
tests/              # Pytest test suite
config/             # YAML configuration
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

# SCALPX v3.0 — Professional Modular Algorithmic Scalping Framework

A production-grade cryptocurrency scalping framework with event-driven architecture,
modular design, and a rich Textual TUI dashboard.

## Quick Start

```bash
# Install
pip install -e ".[dev]"

# Configure
cp .env.example .env
# Edit .env with your Bybit API keys

# Launch TUI Dashboard
python run.py tui

# Run live/dry trading
python run.py trade

# Run backtest
python run.py backtest -s ema_cross -s BTCUSDT -t 5m --capital 10000

# Check config
python run.py status

TUI Dashboard

Launch with python run.py tui:


Key Screen
1 Dashboard (overview)
2 Trading (positions, orders, investment config)
3 Strategies (add, edit, remove, composite)
4 Risk Management (kill switch, circuit breaker)
5 Backtest (run and view results)
6 Fast Test (manual buy/sell verification)
7 Logs (live event log)
q Quit

Strategies

Strategy Type Description
EMA Cross Trend Fast/slow EMA crossover
MACD Momentum MACD line/signal crossover
RSI Momentum Oversold/overbought levels
Bollinger Volatility Band touch mean-reversion
VWAP Trend Price cross above/below VWAP
SuperTrend Trend Direction flip signals
Grid Grid Grid of limit orders
DCA DCA Dollar-cost averaging on drops
Breakout Momentum N-period high/low breakout
Mean Reversion Mean-rev Z-score based entry/exit
Scalping Scalp BB+RSI quick trades
Volume Spike Volume Volume anomaly detection
ATR Breakout Volatility ATR-based breakout levels
Percentage Trigger Custom Configurable % drop/rise triggers
Composite Combined AND/OR combination of strategies

Risk Management

Maximum daily loss limit
Position size limits
Leverage limits
Circuit breaker (consecutive losses)
Kill switch
Position timeout
Cooldown between orders
Spread filter
Volatility filter
Slippage protection

Configuration

All settings in config/default.yaml with ${ENV_VAR} overrides.


---

## Migration Guide (v2.1 to v3.0)

1. **Remove Flask/SocketIO dependencies**: The Vue.js dashboard is replaced by the Textual TUI
2. **Remove Binance**: Only Bybit is supported (exchange adapters can be added later)
3. **New event-driven architecture**: All components communicate via the EventBus
4. **New strategy interface**: Strategies now use `should_buy()`/`should_sell()` with Signal objects
5. **New config structure**: YAML-based with environment variable resolution
6. **New entry point**: `run.py` with Click CLI (`trade`, `tui`, `backtest`, `status`)
7. **Database**: Migrated to SQLAlchemy 2.0 with repository pattern
8. **Investment system**: Users must configure investment per coin (fixed or %) before running

---

This upgrade transforms the project from a monolithic bot into a modular, event-driven framework. Every module is decoupled and testable. The Textual TUI gives you real-time control without a browser. The strategy engine is plugin-based — you can add new strategies by inheriting `BaseStrategy` and registering with the registry. All exchange interaction goes through the `BaseExchange` adapter, making it straightforward to add Binance or other exchanges later.
