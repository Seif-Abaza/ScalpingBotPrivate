# Design Document — Dashboard Trading Control Panel

## Overview

This feature adds a **Trading Control Panel** as the primary section of the SCALPX Dashboard tab.
It guides the user through a structured workflow: select parameters → run backtest → review plan →
confirm → start live trading, and provides full bot lifecycle control (Start / Suspend / Resume / Stop).

The implementation extends the existing Flask/SocketIO backend (`run.py`), the `ScalpingBot` engine
(`scalpx/bot.py`), the `RiskManager` (`scalpx/risk.py`), and the Vue.js SPA (`templates/dashboard.html`).
A new `BacktestEngine` module is introduced (`scalpx/backtest.py`) and a new ORM model
(`BacktestResult`) is added with a corresponding Alembic migration.

**Backtest library: [vectorbt](https://vectorbt.dev/)** (`pip install -U vectorbt`).
vectorbt replaces the custom candle-by-candle simulation loop with vectorised portfolio backtesting,
providing accurate `total_trades`, `win_rate`, `total_pnl`, `max_drawdown`, and `sharpe_ratio`
metrics via `vbt.Portfolio.from_signals()`. All other logic (OHLCV fetching via `ExchangeManager`,
indicator computation via `IndicatorEngine`, SL/TP calculation via `RiskManager`) is unchanged.


---

## Architecture

The feature introduces changes across three layers:

```
┌─────────────────────────────────────────────────────────┐
│  Frontend  (templates/dashboard.html — Vue.js SPA)       │
│                                                           │
│  TradingControlPanel (new Vue component-like block)       │
│  ├── Section A: Parameter Selection                       │
│  ├── Section B: Backtest & Results                        │
│  ├── Section C: Trading Plan & Confirmation Dialog        │
│  └── Section D: Bot Lifecycle Controls                    │
└──────────────────────────┬────────────────────────────────┘
                           │  HTTP + SocketIO
┌──────────────────────────▼────────────────────────────────┐
│  Backend  (run.py — Flask + SocketIO)                      │
│                                                            │
│  New routes:                                               │
│    POST /api/trading/backtest                              │
│    GET  /api/trading/backtest/history                      │
│    POST /api/bot/suspend                                   │
│    POST /api/bot/resume                                    │
│                                                            │
│  Modified routes:                                          │
│    POST /api/bot/start  (accepts timeframe, pairs param)   │
└──────────────────────────┬─────────────────────────────────┘
                           │
┌──────────────────────────▼─────────────────────────────────┐
│  Core Modules                                               │
│                                                             │
│  scalpx/backtest.py  (NEW)  — BacktestEngine class          │
│  scalpx/bot.py       (MOD)  — suspend/resume, timeframe     │
│  scalpx/models.py    (MOD)  — BacktestResult ORM model      │
│  migrations/004_add_backtest_results.py  (NEW)              │
└─────────────────────────────────────────────────────────────┘
```

### Data Flow — Backtest Path

```
User clicks "Run Backtest"
       │
       ▼
POST /api/trading/backtest
  {pairs, strategies, timeframe, limit}
       │
       ▼
BacktestEngine.run(pairs, strategies, timeframe, limit, risk_cfg)
  ├── for each pair:
  │     ExchangeManager.fetch_ohlcv(symbol, timeframe, limit=500)
  │     IndicatorEngine.compute(df)
  │     for each strategy:
  │       strategy.signal(df) → "BUY" | "SELL" | "HOLD"
  │       if actionable: simulate entry + RiskManager SL/TP
  │     accumulate SimulatedTrade list
  ├── aggregate → BacktestResult
  └── persist to backtest_results table
       │
       ▼
Response: {ok, result: BacktestResult, skipped_pairs}
       │
       ▼
Frontend renders results card + Trading_Plan card
```

### Data Flow — Live Trading Path

```
User clicks "Approve & Start Trading"
       │
       ▼
Confirmation_Dialog shown
       │
User clicks "Confirm — Start Trading"
       │
       ▼
POST /api/bot/start
  {pairs, strategies, timeframe}
       │
       ▼
bot.configure(strategies_cfg, risk_cfg)
bot.state["selected_pairs"] = pairs
bot.state["trading_timeframe"] = timeframe
bot.start()
       │
       ▼
ScalpingBot._loop() → _tick() every 5 s
  _scan_pair(symbol) → fetch_ohlcv(symbol, timeframe, 200)
       │
SocketIO "state_update" events → Frontend real-time update
```


---

## Components and Interfaces

### 1. BacktestEngine (`scalpx/backtest.py`)

New class responsible for all simulation logic, keeping `run.py` and `bot.py` free of backtest concerns.

```python
class BacktestEngine:
    def __init__(self, exchange_manager: ExchangeManager,
                 indicator_engine: IndicatorEngine,
                 risk_manager: RiskManager):
        ...

    def run(
        self,
        pairs: list[str],
        strategy_configs: list[dict],
        timeframe: str,
        limit: int = 500,
        timeout_seconds: int = 30,
    ) -> dict:
        """
        Returns:
          {
            "ok": bool,
            "result": BacktestResultDict | None,
            "skipped_pairs": list[str],
            "error": str | None,
          }
        """
        ...

    def _simulate_pair(
        self, symbol: str, df: pd.DataFrame, strategy: StrategyBase
    ) -> list[SimulatedTrade]:
        """Iterate df candle-by-candle, generate signals, apply SL/TP rules."""
        ...

    def _aggregate(self, trades: list[SimulatedTrade]) -> BacktestResultDict:
        """Compute win_rate, total_pnl, max_drawdown, sharpe_ratio."""
        ...
```

Key design decisions:
- `timeout_seconds=30` enforced via `signal` (Unix) or `threading.Timer` fallback, raising a
  `BacktestTimeoutError` caught by the route handler which returns HTTP 408.
- Candle-by-candle simulation: for each candle index `i`, the strategy sees `df.iloc[:i+1]` — this
  avoids look-ahead bias.
- SL/TP simulation: once a signal fires at close of candle `i`, the entry is at `df.iloc[i]["close"]`.
  Subsequent candles are scanned for SL or TP hits using high/low values.

### 2. Backend Routes (`run.py`)

#### New: `POST /api/trading/backtest`

```
Request:
  {
    "pairs":      ["BTC/USDT", "ETH/USDT"],
    "strategies": ["ema_cross", "rsi_reversion"],
    "timeframe":  "15m",
    "limit":      500            // optional, default 500
  }

Response 200:
  {
    "ok": true,
    "result": {
      "total_trades": 42,
      "win_rate": 58.3,
      "total_pnl": 12.45,
      "max_drawdown": 7.2,
      "sharpe_ratio": 1.35,
      "pairs": ["BTC/USDT", "ETH/USDT"],
      "strategies": ["ema_cross"],
      "timeframe": "15m",
      "timestamp": "2025-07-10T12:00:00"
    },
    "skipped_pairs": []
  }

Response 408: { "ok": false, "error": "Backtest timed out — try fewer pairs or a higher timeframe" }
Response 400: { "ok": false, "error": "<validation message>" }
```

#### New: `GET /api/trading/backtest/history`

```
Response 200: [ { ...BacktestResultDict }, ... ]   // last 20, newest first
```

#### New: `POST /api/bot/suspend`

```
Response 200: { "ok": true }
```

Sets `bot.state["suspended"] = True` while keeping `_running = True`. The `_scan_pair` loop skips
entry scanning when `suspended` is `True`, but `_manage_positions` continues normally.

#### New: `POST /api/bot/resume`

```
Response 200: { "ok": true }
```

Clears `bot.state["suspended"] = False`.

#### Modified: `POST /api/bot/start`

Extended to accept `timeframe`, `pairs`, and `strategies`:

```
Request (extended):
  {
    "timeframe":  "15m",          // optional, default "1m"
    "pairs":      ["BTC/USDT"],   // optional, overrides bot.state["selected_pairs"]
    "strategies": ["ema_cross"]   // optional, overrides DB strategies
  }
```

### 3. ScalpingBot Extensions (`scalpx/bot.py`)

- `bot.state` gains two new keys:
  - `"suspended": bool` — controls whether new entry scanning runs
  - `"trading_timeframe": str` — the timeframe passed to `fetch_ohlcv` (default `"1m"`)
- `_scan_pair` is updated to use `self.state["trading_timeframe"]` instead of the hardcoded `"1m"`.
- New `suspend()` and `resume()` methods that set/clear `state["suspended"]` and emit
  `"state_update"` with the new state.
- `_emit_state()` is extended to include `"suspended"` in the broadcast payload.

### 4. Frontend Component (`templates/dashboard.html`)

The Trading Control Panel is inserted as the first child of the `v-if="tab==='dashboard'"` section,
above the existing `.metrics` grid.

New Vue data properties (added to the `setup()` return):

```javascript
// Panel state machine
tcpStep: 'params',          // 'params' | 'running_backtest' | 'results' | 'plan' | 'confirming'
suspended: false,

// Section A — Parameter Selection
tcpTimeframe: '15m',
tcpPairs: [],               // subset of selectedPairs
tcpStrategies: [],          // list of strategy IDs

// Section B — Backtest
backtestLoading: false,
backtestResult: null,       // BacktestResultDict | null
backtestSkipped: [],

// Section C — Plan
showConfirmDialog: false,

// Section D — computed from running / suspended / connected
```

State transitions:

```
params ──[Run Backtest]──▶ running_backtest
running_backtest ──[API returns]──▶ results  (or back to params on error)
results ──[≥1 trade]──▶ plan (plan card appears below results)
results ──[0 trades]──▶ params (no plan shown)
plan ──[Approve]──▶ confirming (dialog opens)
plan ──[Cancel]──▶ params
confirming ──[Confirm]──▶ params (bot starts, panel resets to show Running controls)
confirming ──[Dismiss]──▶ plan
```


---

## Data Models

### New ORM Model: `BacktestResult` (`scalpx/models.py`)

```python
class BacktestResult(Base):
    __tablename__ = "backtest_results"
    id             = Column(Integer, primary_key=True, autoincrement=True)
    pairs_json     = Column(Text, nullable=False)         # JSON list of pair strings
    strategies_json= Column(Text, nullable=False)         # JSON list of strategy IDs
    timeframe      = Column(String(10), nullable=False)
    limit_candles  = Column(Integer, default=500)
    total_trades   = Column(Integer, default=0)
    win_rate       = Column(Float, default=0.0)           # 0.0 – 100.0
    total_pnl      = Column(Float, default=0.0)
    max_drawdown   = Column(Float, default=0.0)           # 0.0 – 100.0
    sharpe_ratio   = Column(Float, default=0.0)
    skipped_pairs_json = Column(Text, default="[]")
    created_at     = Column(DateTime, default=datetime.utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id":            self.id,
            "pairs":         json.loads(self.pairs_json),
            "strategies":    json.loads(self.strategies_json),
            "timeframe":     self.timeframe,
            "total_trades":  self.total_trades,
            "win_rate":      self.win_rate,
            "total_pnl":     self.total_pnl,
            "max_drawdown":  self.max_drawdown,
            "sharpe_ratio":  self.sharpe_ratio,
            "skipped_pairs": json.loads(self.skipped_pairs_json),
            "timestamp":     self.created_at.isoformat() if self.created_at else None,
        }
```

### Migration: `migrations/versions/004_add_backtest_results.py`

```python
# Revision ID: 004  Revises: 003
def upgrade():
    op.create_table(
        "backtest_results",
        sa.Column("id",                 sa.Integer,  primary_key=True, autoincrement=True),
        sa.Column("pairs_json",         sa.Text,     nullable=False),
        sa.Column("strategies_json",    sa.Text,     nullable=False),
        sa.Column("timeframe",          sa.String(10), nullable=False),
        sa.Column("limit_candles",      sa.Integer,  default=500),
        sa.Column("total_trades",       sa.Integer,  default=0),
        sa.Column("win_rate",           sa.Float,    default=0.0),
        sa.Column("total_pnl",          sa.Float,    default=0.0),
        sa.Column("max_drawdown",       sa.Float,    default=0.0),
        sa.Column("sharpe_ratio",       sa.Float,    default=0.0),
        sa.Column("skipped_pairs_json", sa.Text,     default="[]"),
        sa.Column("created_at",         sa.DateTime),
    )
    op.create_index("ix_backtest_results_created_at", "backtest_results", ["created_at"])

def downgrade():
    op.drop_table("backtest_results")
```

### Internal Data Structures

```python
@dataclass
class SimulatedTrade:
    symbol:      str
    strategy_id: str
    side:        str          # "buy" | "sell"
    entry_price: float
    exit_price:  float
    entry_candle: int         # index into the df
    exit_candle:  int
    pnl:         float        # USDT
    pnl_pct:     float
    exit_reason: str          # "tp" | "sl" | "end_of_data"

@dataclass
class BacktestResultDict(TypedDict):
    total_trades:  int
    win_rate:      float      # 0–100
    total_pnl:     float
    max_drawdown:  float      # 0–100
    sharpe_ratio:  float
    pairs:         list[str]
    strategies:    list[str]
    timeframe:     str
    timestamp:     str
```

### `BotState` Key Update

The `BotState` record for key `"settings"` already exists. The `value_json` blob is extended to
persist the Trading Control Panel's parameter selections:

```json
{
  "...existing fields...",
  "trading_timeframe": "15m",
  "tcp_pairs":         ["BTC/USDT", "ETH/USDT"],
  "tcp_strategies":    ["ema_cross"]
}
```

This ensures Requirement 1.6 — panel parameter selections survive a page reload.


---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a
system — essentially, a formal statement about what the system should do. Properties serve as the
bridge between human-readable specifications and machine-verifiable correctness guarantees.*

---

### Property 1: Empty selection disables backtest

*For any* configuration state where either the selected pairs list is empty or the selected
strategies list is empty, the "Run Backtest" button must be in a disabled state and an inline
validation message must be present.

**Validates: Requirements 1.5**

---

### Property 2: Parameter persistence round-trip

*For any* valid combination of timeframe string, list of pair symbols, and list of strategy IDs,
posting those parameters to `/api/settings` and then fetching `/api/status` must return
the same timeframe, pairs, and strategies that were saved.

**Validates: Requirements 1.6**

---

### Property 3: Backtest fetches sufficient candles

*For any* list of pairs and any valid timeframe, the BacktestEngine must call
`ExchangeManager.fetch_ohlcv` with a limit of at least 500 for each pair in the list.

**Validates: Requirements 2.1**

---

### Property 4: Indicators computed before strategy signals

*For any* OHLCV DataFrame provided to the BacktestEngine, when strategy signal generation runs, the
DataFrame passed to `strategy.signal()` must contain the indicator columns produced by
`IndicatorEngine.compute()` (e.g., `ema_9`, `rsi`, `macd_hist`).

**Validates: Requirements 2.2**

---

### Property 5: Simulated SL/TP matches RiskManager formulas

*For any* simulated entry signal in a backtest, the stop-loss price and take-profit price assigned
to that trade must equal the values returned by `RiskManager.calc_stop_loss()` and
`RiskManager.calc_take_profit()` for the same entry price, ATR, and side.

**Validates: Requirements 2.3**

---

### Property 6: BacktestResult has all required fields with valid ranges

*For any* valid backtest execution (any pairs, strategies, timeframe), the returned `BacktestResult`
must contain all five required fields (`total_trades`, `win_rate`, `total_pnl`, `max_drawdown`,
`sharpe_ratio`) with `total_trades >= 0`, `0.0 <= win_rate <= 100.0`, and `0.0 <= max_drawdown <= 100.0`.

**Validates: Requirements 2.4**

---

### Property 7: Pairs with insufficient data are excluded and reported

*For any* backtest request where one or more pairs' OHLCV responses contain fewer than 100 candles,
those pairs must not appear in any simulated trade, and each such pair must appear in the
`skipped_pairs` list of the response.

**Validates: Requirements 2.5**

---

### Property 8: P&L colour-coding correctness

*For any* `total_pnl` value returned in a BacktestResult, the rendered P&L element in the UI must
apply the green CSS class (`p-pos`) when the value is strictly positive, and the red CSS class
(`p-neg`) when the value is zero or negative.

**Validates: Requirements 3.2**

---

### Property 9: Max drawdown colour-coding correctness

*For any* `max_drawdown` value in [0, 100], the rendered max drawdown element must apply:
green styling when the value is below 10, amber/yellow styling when the value is in [10, 25], and
red styling when the value exceeds 25.

**Validates: Requirements 3.3**

---

### Property 10: Skipped pairs warning visibility

*For any* backtest response where the `skipped_pairs` list is non-empty, a warning element listing
each skipped pair must be visible in the results section.

**Validates: Requirements 3.4**

---

### Property 11: Trading Plan shown only when backtest has trades

*For any* BacktestResult with `total_trades >= 1`, the Trading Plan card must be rendered. For any
BacktestResult with `total_trades == 0`, the Trading Plan card must not be rendered.

**Validates: Requirements 4.1**

---

### Property 12: Trading Plan card contains all required fields

*For any* combination of selected pairs, selected strategies, timeframe, and active RiskConfig, the
Trading Plan card must display: the pair names, strategy names, timeframe, max risk per trade,
risk/reward ratio, SL ATR multiplier, trailing stop enabled state and percentage, max open trades,
and daily loss limit.

**Validates: Requirements 4.2**

---

### Property 13: Approve button hidden when bot is Running

*For any* state where `running == true`, the "Approve & Start Trading" button must not be present
in the DOM.

**Validates: Requirements 4.5**

---

### Property 14: Live mode warning in Confirmation Dialog

*For any* state where `sandbox == false`, the Confirmation Dialog must display the text
"LIVE MODE — Real funds will be used."

**Validates: Requirements 5.3**

---

### Property 15: Confirmation dialog sends correct payload to /api/bot/start

*For any* combination of selected pairs, strategies, and timeframe, when the user confirms the
Trading Plan, the POST body sent to `/api/bot/start` must contain exactly those pairs, strategies,
and timeframe values.

**Validates: Requirements 5.4**

---

### Property 16: Bot lifecycle button states are consistent with bot state

*For any* combination of bot state (Running / Suspended / Stopped) and connection state (connected /
disconnected):
- "Start Trading" is enabled only when the bot is Stopped AND the exchange is connected.
- "Suspend" is enabled only when the bot is Running.
- "Stop" is enabled only when the bot is Running or Suspended.
- "Resume" is visible only when the bot is Suspended.

**Validates: Requirements 6.1, 6.2, 6.3, 6.5**

---

### Property 17: Status badge reflects SocketIO state updates

*For any* `state_update` SocketIO event carrying a bot state value (running/suspended/stopped), the
status badge on the Trading Control Panel must update to reflect that state, using the appropriate
text and colour.

**Validates: Requirements 6.7**

---

### Property 18: Toast notification on every state transition

*For any* bot state transition (Stopped→Running, Running→Suspended, Suspended→Running, Running/Suspended→Stopped),
a toast notification describing the new state must appear in the UI.

**Validates: Requirements 6.8**

---

### Property 19: User-selected timeframe propagated to scanning loop

*For any* timeframe value accepted by `/api/bot/start`, the `ScalpingBot._scan_pair()` method must
pass that timeframe string to `ExchangeManager.fetch_ohlcv()` instead of any hardcoded value.

**Validates: Requirements 7.2**

---

### Property 20: Exchange exceptions trigger bot_error event without stopping the loop

*For any* exception raised by `ExchangeManager` during order placement in `_open_position()`, the
bot must: log the error, emit a `bot_error` SocketIO event containing the error message, and
continue execution of the scanning loop for remaining pairs and future ticks.

**Validates: Requirements 7.4**

---

### Property 21: RiskManager.can_open() gates every new position

*For any* call to `ScalpingBot._scan_pair()`, if `RiskManager.can_open(state)` returns `False`
(due to daily loss limit reached, max drawdown exceeded, or max open trades reached), no call to
`_open_position()` must occur.

**Validates: Requirements 7.5**

---

### Property 22: BacktestResult persistence round-trip

*For any* completed backtest, after the result is persisted, querying the `backtest_results` table
for the most recently created record must return a row containing the same `pairs`, `strategies`,
`timeframe`, `total_trades`, `win_rate`, `total_pnl`, `max_drawdown`, and `sharpe_ratio` values
that were returned in the API response.

**Validates: Requirements 8.1**

---

### Property 23: History endpoint ordering and cardinality

*For any* set of N backtest records in the database where N ≥ 1, `GET /api/trading/backtest/history`
must return `min(N, 20)` records, and for any two adjacent records in the response, the first
record's `timestamp` must be greater than or equal to the second record's `timestamp`.

**Validates: Requirements 8.4**

---

### Property 24: Loading state prevents duplicate API submissions

*For any* API call in progress that was triggered by a panel button, that button must be in a
disabled state and must display a loading label (spinner or "..." suffix) until the response is
received, preventing duplicate submissions.

**Validates: Requirements 9.4**

---

### Property 25: API errors surface via toast notification

*For any* API call from the Trading Control Panel that returns a response with `ok == false` or an
HTTP error status, a toast notification with error styling must be displayed using the existing
`showToast(msg, 'error')` mechanism.

**Validates: Requirements 9.5**


---

## Error Handling

### Backend

| Scenario | Behaviour |
|---|---|
| `fetch_ohlcv` returns `None` or `< 100` candles for a pair | Pair added to `skipped_pairs`; backtest continues with remaining pairs |
| `fetch_ohlcv` raises an exception for a pair | Exception is caught, pair is added to `skipped_pairs` with error reason; backtest continues |
| All pairs are skipped (no usable data) | Returns `{ "ok": false, "error": "No usable data for any pair" }` with HTTP 400 |
| Backtest duration exceeds `timeout_seconds` (30 s) | `BacktestTimeoutError` raised; route handler returns HTTP 408 with timeout message |
| Unknown `strategy_id` in request | `build_strategy()` raises `ValueError`; caught and returned as HTTP 400 |
| Invalid `timeframe` string | Validated against known ccxt intervals before calling `fetch_ohlcv`; returns HTTP 400 |
| DB write failure for `BacktestResult` | Exception logged; response still returns the result (persistence is best-effort) |
| `/api/bot/suspend` called when bot is already Suspended | No-op; returns `{ "ok": true }` |
| `/api/bot/resume` called when bot is not Suspended | No-op; returns `{ "ok": true }` |
| `/api/bot/start` with `not connected` | Returns HTTP 400 `{ "ok": false, "error": "Not connected" }` |

### Frontend

| Scenario | Behaviour |
|---|---|
| Any API call fails (network, HTTP error) | `showToast(error, 'error')` called; loading state cleared |
| Backtest returns HTTP 408 | Toast with "Backtest timed out" message; panel returns to `params` step |
| `POST /api/bot/start` returns error during confirmation | Error displayed inside Confirmation Dialog; dialog stays open |
| `POST /api/bot/start` returns success | Dialog closes; toast "Bot started"; panel resets to Running state display |
| SocketIO `bot_error` event received | Toast with error type and message; does not interrupt UI state |
| `backtest_result.total_trades == 0` | "No signals generated" notice replaces results card; plan card not shown |
| `skipped_pairs` non-empty | Warning card rendered above/below results card listing each skipped pair |

### Thread Safety

- `bot.state["suspended"]` is a plain `bool` written from the Flask request thread and read from
  the bot daemon thread. Python's GIL makes single boolean assignment atomic, so no additional lock
  is needed for this flag.
- `BacktestEngine.run()` creates its own `ExchangeManager` operations within the request thread,
  not the bot's daemon thread, so there is no shared state with `ScalpingBot._loop()`.


---

## Testing Strategy

### Dual Testing Approach

Unit tests cover specific examples, edge cases, and error conditions. Property-based tests verify
universal correctness properties across generated inputs. Both are complementary.

### Property-Based Testing Library

**[Hypothesis](https://hypothesis.readthedocs.io/)** is chosen for Python property-based testing.
It integrates natively with `pytest` (the project's existing test runner) and produces minimal
failing examples.

Install: `pip install hypothesis` (add to `requirements.txt`).

Each property test runs a minimum of **100 iterations** (Hypothesis default is `max_examples=100`).

Tag format comment on each property test:
```python
# Feature: dashboard-trading-control, Property N: <property_text>
```

### Property-Based Tests (`tests/test_backtest.py` and `tests/test_tcp.py`)

The following correctness properties map directly to Hypothesis tests:

| Property | Test file | What varies |
|---|---|---|
| P1: Empty selection disables backtest | `test_tcp.py` | Empty pairs list, empty strategies list, both empty |
| P2: Parameter persistence round-trip | `test_tcp.py` | Timeframe strings, pair symbol lists, strategy ID lists |
| P3: Backtest fetches ≥500 candles | `test_backtest.py` | Pairs lists (1–5 pairs), timeframes |
| P4: Indicators computed before signals | `test_backtest.py` | Random OHLCV DataFrames |
| P5: SL/TP matches RiskManager | `test_backtest.py` | Entry prices, ATR values, side (buy/sell) |
| P6: BacktestResult field ranges | `test_backtest.py` | Full backtest execution with random OHLCV data |
| P7: Insufficient-data pairs excluded | `test_backtest.py` | Pairs where mocked fetch returns < 100 rows |
| P8: P&L colour-coding | `test_tcp.py` | Float values across positive/negative/zero range |
| P9: Max drawdown colour-coding | `test_tcp.py` | Float values in [0, 100] |
| P10: Skipped pairs warning | `test_tcp.py` | Non-empty skipped_pairs lists |
| P11: Plan card conditioned on trade count | `test_tcp.py` | total_trades values (0, 1, N) |
| P12: Plan card completeness | `test_tcp.py` | Varied pairs, strategies, risk configs |
| P13: Approve hidden when Running | `test_tcp.py` | running=True with any other state |
| P14: Live mode warning | `test_tcp.py` | sandbox=False |
| P15: Correct payload to /api/bot/start | `test_tcp.py` | Arbitrary pairs, strategies, timeframes |
| P16: Button state machine | `test_tcp.py` | All (running, suspended, connected) combinations |
| P17: Status badge from SocketIO | `test_tcp.py` | Emitted state values |
| P18: Toast on state transition | `test_tcp.py` | All four transitions |
| P19: Timeframe propagated to fetch_ohlcv | `test_backtest.py` | Any valid timeframe string |
| P20: Exchange exception → bot_error, loop continues | `test_backtest.py` | Exception types |
| P21: can_open() gates positions | `test_backtest.py` | States exceeding each limit |
| P22: BacktestResult persistence round-trip | `test_backtest.py` | Random BacktestResult fields |
| P23: History endpoint ordering/cardinality | `test_backtest.py` | N records (N = 1 to 50) |
| P24: Loading state prevents duplicate submissions | `test_tcp.py` | Any API call in progress |
| P25: API errors trigger toast | `test_tcp.py` | Any error response structure |

### Example-Based and Integration Tests (`tests/test_api.py`, `tests/test_bot.py`)

- `POST /api/trading/backtest` returns HTTP 408 on timeout (mocked slow fetch)
- `POST /api/trading/backtest` returns HTTP 400 for unknown strategy ID
- `POST /api/bot/start` with `not connected` returns HTTP 400
- Confirmation Dialog shows all required fields
- Cancel button resets UI state
- `POST /api/bot/stop` sets `running=False`
- `trade_opened` SocketIO event adds position to the Open Positions table
- `POST /api/bot/suspend` / `POST /api/bot/resume` toggle `suspended` state
- "No signals generated" notice appears for zero-trade backtest result
- Alembic migration 004 creates `backtest_results` table with correct schema

### Mocking Approach

All tests that involve `ExchangeManager` use `pytest-mock` (`mocker.patch`) or the existing
`mock_exchange` fixture in `conftest.py`. The `conftest.py` `db_session` fixture (in-memory SQLite)
is used for all ORM tests. The `BacktestEngine` receives `ExchangeManager`, `IndicatorEngine`, and
`RiskManager` via constructor injection, making mock substitution straightforward.

### Validation Boundaries

- `timeframe` must be one of: `"1m"`, `"5m"`, `"15m"`, `"1h"`, `"4h"`, `"1d"`.
- `pairs` must be a non-empty list of non-empty strings.
- `strategies` must be a non-empty list of known `strategy_id` values.
- `limit` must be an integer ≥ 1; values < 500 are silently clamped to 500.
- `win_rate`, `max_drawdown` stored and returned as floats in [0.0, 100.0].
