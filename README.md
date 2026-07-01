# SCALPX v2.0 — Professional Crypto Scalping Platform

## Quick Start
```bash
pip install -r requirements.txt
alembic upgrade head
cp .env.example .env    # Add your API keys
python run.py           # Open http://localhost:5000
pytest tests/ -v        # Run 143 unit tests
```

## Features
- Binance & Bybit (Spot + Futures)
- 60+ Technical Indicators
- 9 Built-in Strategies + Custom Builder
- ATR-based SL/TP, Trailing Stops, Daily Loss Limits
- Momentum-weighted Coin Allocation
- Full Database Persistence (SQLAlchemy + Alembic)
- Real-time Vue.js Dashboard
- 143 Unit Tests, 89%+ Coverage

## Architecture
```
run.py              → Flask + SocketIO entry point
config.py           → Environment config
scalpx/database.py  → SQLAlchemy engine
scalpx/models.py    → 7 ORM models
scalpx/exchange.py  → ccxt wrapper
scalpx/indicators.py→ 60+ indicators
scalpx/strategies.py→ 9 strategies + custom
scalpx/risk.py      → Risk management
scalpx/allocator.py → Profit allocation
scalpx/bot.py       → Main bot engine
templates/          → Vue.js dashboard
tests/              → Full test suite
```
