# AGENTS.md — SCALPX v2.0

Professional Crypto Scalping Platform. Flask + SocketIO backend, Vue.js single-page dashboard frontend, SQLite via SQLAlchemy + Alembic.

## Architecture

```
scalpx_project/
├── run.py                 # Flask + SocketIO entry point (port 5000)
├── config.py              # Env-based config (DATABASE_URL, EXCHANGES, risk/strategy defaults)
├── scalpx/                # Core package
│   ├── models.py          # 7 ORM models: Trade, Position, Strategy, RiskConfig, DailyPnl, BotState, CoinAllocation
│   ├── database.py        # SQLAlchemy 2.0 DeclarativeBase, SessionLocal, init_db()
│   ├── exchange.py        # ExchangeManager — ccxt wrapper for Binance/Bybit (spot+futures)
│   ├── indicators.py      # IndicatorEngine.compute() — 60+ indicators via pandas_ta (static method)
│   ├── strategies.py      # 9 built-in strategies + CustomStrategy builder; StrategyBase ABC with signal(df)->"BUY"|"SELL"|"HOLD"
│   ├── risk.py            # RiskManager — position sizing, SL/TP, trailing stops, drawdown limits
│   ├── allocator.py       # ProfitAllocator — momentum-weighted coin allocation (scan+allocate)
│   └── bot.py             # ScalpingBot — main engine: daemon thread, 5s tick loop, position management
├── templates/dashboard.html  # Vue.js SPA frontend
├── migrations/            # Alembic migrations
└── tests/                 # pytest suite (110 tests)
```

## Tech Stack

- **Backend**: Python 3.12+, Flask, Flask-SocketIO
- **Database**: SQLite (default `sqlite:///scalpx.db`), SQLAlchemy 2.0, Alembic
- **Exchange**: ccxt (Binance, Bybit)
- **Indicators**: pandas_ta
- **Data**: pandas, numpy
- **Frontend**: Vue.js (single dashboard.html)
- **Testing**: pytest

## Key Patterns

### Database
SQLAlchemy 2.0 `DeclarativeBase` pattern. Models in `scalpx/models.py`. Session via `database.SessionLocal`. Migrations via Alembic (`alembic.ini` + `migrations/`).

### Strategies
All strategies inherit from `StrategyBase` ABC. Must implement `signal(df) -> str` returning `"BUY"`, `"SELL"`, or `"HOLD"`. Factory function `build_strategy(cfg)` instantiates by strategy ID. Custom strategies built via `CustomStrategy.build(name, signal_fn)`.

### Risk Management
`RiskManager` initialized with config dict (from `config.DEFAULT_RISK`). Position size = `risk_per_trade * balance / SL_distance`. SL/TP calculated via ATR multiplier or fixed percentages.

### Bot Engine
`ScalpingBot` runs in daemon thread. Connects to exchange, starts configured strategies, loops every 5 seconds calling `_tick()`. Positions tracked in-memory + persisted to DB.

### Allocation
`ProfitAllocator` scans USDT pairs, scores by volatility * volume * spread, allocates target USDT amounts proportionally across coins.

## Running

```bash
# Install deps
pip install -r requirements.txt

# Set up environment
cp .env.example .env   # Fill in API keys

# Run migrations
alembic upgrade head

# Start server
python run.py

# Run tests
pytest tests/ -v
```

## Testing

Tests use `conftest.py` fixtures: `sample_ohlcv`, `computed_df`, `db_session` (in-memory SQLite), `sample_trade`, `sample_position`, `risk_config`, `mock_exchange`.

```bash
pytest tests/ -v                    # All tests
pytest tests/test_models.py -v      # Models only
pytest tests/test_risk.py -v        # Risk manager only
pytest tests/test_strategies.py -v  # Strategies only
```

## Environment Notes

- pandas-ta==0.3.14b1 may have compatibility issues with newer numpy/pandas versions
- flask_socketio must be installed (`pip install flask-socketio`) for the full application
- Default SQLite DB is gitignored (`.gitignore` excludes `*.db`)

## Conventions

- **Logging**: `logging.getLogger("scalpx.<module>")` per module
- **Config**: All env-based via `config.py`, never hardcoded secrets
- **API keys**: In `.env` only, never committed
- **Error handling**: Exchange errors caught in `ExchangeManager`, logged and propagated
- **Thread safety**: Bot runs in daemon thread; DB sessions created per-request via `SessionLocal()`
