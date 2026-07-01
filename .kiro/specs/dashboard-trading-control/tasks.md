# Implementation Plan: Dashboard Trading Control Panel

## Overview

Implement the Trading Control Panel on the SCALPX Dashboard tab, guiding users through:
select parameters → run backtest → review plan → confirm → start live trading,
plus full bot lifecycle control (Start / Suspend / Resume / Stop).

Changes span: a new `BacktestEngine` module, a new `BacktestResult` ORM model + Alembic migration,
extensions to `ScalpingBot` and `run.py`, and a new Trading Control Panel section in the Vue.js SPA.
No new Python packages beyond `hypothesis` (for property-based tests).

---

## Tasks

- [x] 1. Add `BacktestResult` ORM model and Alembic migration
  - [x] 1.1 Add `BacktestResult` class to `scalpx/models.py`
    - Add `class BacktestResult(Base)` with columns: `id`, `pairs_json`, `strategies_json`, `timeframe`, `limit_candles`, `total_trades`, `win_rate`, `total_pnl`, `max_drawdown`, `sharpe_ratio`, `skipped_pairs_json`, `created_at`
    - Implement `to_dict()` using `json.loads()` for JSON columns and `.isoformat()` for `created_at`
    - Follow the same `Base` import from `scalpx.database` pattern as existing models
    - _Requirements: 8.1, 8.2_

  - [x] 1.2 Create Alembic migration `migrations/versions/004_add_backtest_results.py`
    - Revision ID `004`, revises `003`
    - `upgrade()`: `op.create_table("backtest_results", ...)` with all columns from the model; add index on `created_at`
    - `downgrade()`: `op.drop_table("backtest_results")`
    - Follow the defensive column-checking pattern used in migration `003`
    - _Requirements: 8.2_


- [x] 2. Implement `BacktestEngine` (`scalpx/backtest.py`)
  - [x] 2.1 Create `scalpx/backtest.py` with `BacktestEngine` class and `SimulatedTrade` dataclass
    - Define `@dataclass SimulatedTrade` with fields: `symbol`, `strategy_id`, `side`, `entry_price`, `exit_price`, `entry_candle`, `exit_candle`, `pnl`, `pnl_pct`, `exit_reason`
    - Define `BacktestTimeoutError(Exception)`
    - `BacktestEngine.__init__(exchange_manager, indicator_engine, risk_manager)` — store references
    - _Requirements: 2.1, 2.2, 2.3_

  - [x] 2.2 Implement `BacktestEngine._simulate_pair(symbol, df, strategy)` → `list[SimulatedTrade]`
    - Iterate `df` candle-by-candle using `df.iloc[:i+1]` to avoid look-ahead bias
    - Call `strategy.signal(df_slice)` — treat `.direction.value` as `"BUY"/"SELL"/"HOLD"`
    - On actionable signal: record entry at `df.iloc[i]["close"]`; scan subsequent candles for SL/TP hits using high/low; set `exit_reason` to `"tp"`, `"sl"`, or `"end_of_data"`
    - Use `self.rm.calc_stop_loss()` and `self.rm.calc_take_profit()` for entry SL/TP
    - _Requirements: 2.2, 2.3_

  - [x] 2.3 Implement `BacktestEngine._aggregate(trades)` → `dict`
    - Compute: `total_trades`, `win_rate` (wins/total × 100), `total_pnl` (sum of pnl), `max_drawdown` (peak-to-trough of running equity as %), `sharpe_ratio` (mean(pnl)/std(pnl)*sqrt(252) if std > 0 else 0.0)
    - Clamp `win_rate` and `max_drawdown` to [0.0, 100.0]
    - _Requirements: 2.4_

  - [ ]* 2.4 Write property test for `_aggregate` field ranges (Property 6)
    - **Property 6: BacktestResult has all required fields with valid ranges**
    - **Validates: Requirements 2.4**
    - Use `hypothesis` `@given` with lists of random `SimulatedTrade`-like dicts
    - Assert `total_trades >= 0`, `0.0 <= win_rate <= 100.0`, `0.0 <= max_drawdown <= 100.0`


  - [x] 2.5 Implement `BacktestEngine.run(pairs, strategy_configs, timeframe, limit, timeout_seconds)` → `dict`
    - Validate `timeframe` against `{"1m","5m","15m","1h","4h","1d"}`; return HTTP-400-ready error if invalid
    - Validate each `strategy_id` via `build_strategy()`; return HTTP-400-ready error on unknown ID
    - Clamp `limit` to `max(limit, 500)`
    - For each pair: call `self.em.fetch_ohlcv(symbol, timeframe, limit)` → if `None` or `< 100` rows, add to `skipped_pairs` and continue; apply `IndicatorEngine.compute(df)`; call `_simulate_pair` for each strategy
    - Enforce timeout via `threading.Timer` cancellation: raise `BacktestTimeoutError` if exceeded
    - If all pairs skipped: return `{"ok": False, "error": "No usable data for any pair"}`
    - Aggregate all `SimulatedTrade`s via `_aggregate()`; persist to DB via `SessionLocal`; return full response dict
    - _Requirements: 2.1, 2.2, 2.5, 2.6, 2.7, 8.1_

  - [ ]* 2.6 Write property test for `run()` fetching ≥500 candles per pair (Property 3)
    - **Property 3: Backtest fetches sufficient candles**
    - **Validates: Requirements 2.1**
    - Mock `ExchangeManager.fetch_ohlcv`; use `@given` with lists of 1–5 pair strings and valid timeframes
    - Assert `fetch_ohlcv` was called with `limit >= 500` for each pair

  - [ ]* 2.7 Write property test for indicators computed before strategy signals (Property 4)
    - **Property 4: Indicators computed before strategy signals**
    - **Validates: Requirements 2.2**
    - Use `@given` with random OHLCV DataFrames (min 55 rows)
    - Assert the DataFrame passed to `strategy.signal()` contains `ema_9`, `rsi`, `macd_hist` columns

  - [ ]* 2.8 Write property test for simulated SL/TP matching RiskManager (Property 5)
    - **Property 5: Simulated SL/TP matches RiskManager formulas**
    - **Validates: Requirements 2.3**
    - Use `@given` with entry prices, ATR values, and side strings (`"buy"`/`"sell"`)
    - Assert simulated SL == `rm.calc_stop_loss(entry, atr, side)` and TP == `rm.calc_take_profit(entry, sl, side)`


  - [ ]* 2.9 Write property test for insufficient-data pairs exclusion (Property 7)
    - **Property 7: Pairs with insufficient data are excluded and reported**
    - **Validates: Requirements 2.5**
    - Mock `fetch_ohlcv` to return < 100 rows for targeted pairs; use `@given` with mixed lists
    - Assert those pairs do NOT appear in any `SimulatedTrade` and DO appear in `skipped_pairs`

  - [ ]* 2.10 Write property test for BacktestResult persistence round-trip (Property 22)
    - **Property 22: BacktestResult persistence round-trip**
    - **Validates: Requirements 8.1**
    - Use `@given` with random backtest field values; persist via ORM; query last record
    - Assert all returned fields match what was persisted

  - [ ]* 2.11 Write property test for history endpoint ordering and cardinality (Property 23)
    - **Property 23: History endpoint ordering and cardinality**
    - **Validates: Requirements 8.4**
    - Use `@given` with N records (1–50); insert into in-memory DB; call history query
    - Assert `len(result) == min(N, 20)` and each adjacent pair satisfies `result[i].created_at >= result[i+1].created_at`

- [x] 3. Checkpoint — core backtest engine
  - Ensure all tests in `tests/test_backtest.py` pass. Ask the user if questions arise.


- [x] 4. Extend `ScalpingBot` with suspend/resume and configurable timeframe
  - [x] 4.1 Add `suspended` and `trading_timeframe` to `bot.state` in `scalpx/bot.py`
    - In `__init__`, add `"suspended": False` and `"trading_timeframe": "1m"` to `self.state`
    - Implement `suspend()`: set `self.state["suspended"] = True`, emit `"state_update"` via `self._emit`
    - Implement `resume()`: set `self.state["suspended"] = False`, emit `"state_update"` via `self._emit`
    - Update `_emit_state()` to include `"suspended"` and `"trading_timeframe"` in the broadcast payload
    - _Requirements: 6.4, 6.5, 6.7_

  - [x] 4.2 Update `_scan_pair` and `_tick` to respect `suspended` and `trading_timeframe`
    - In `_scan_pair`: replace hardcoded `"1m"` with `self.state.get("trading_timeframe", "1m")`
    - In `_tick`: wrap the entry-scanning block with `if not self.state.get("suspended", False):` so `_manage_positions()` still runs when suspended
    - _Requirements: 6.4, 7.2_

  - [ ]* 4.3 Write property test for timeframe propagated to fetch_ohlcv (Property 19)
    - **Property 19: User-selected timeframe propagated to scanning loop**
    - **Validates: Requirements 7.2**
    - Use `@given` with valid timeframe strings; mock `em.fetch_ohlcv`; call `_scan_pair`
    - Assert `fetch_ohlcv` was called with the exact timeframe string, not any hardcoded value

  - [ ]* 4.4 Write property test for exchange exceptions triggering bot_error (Property 20)
    - **Property 20: Exchange exceptions trigger bot_error event without stopping the loop**
    - **Validates: Requirements 7.4**
    - Use `@given` with exception types (ValueError, RuntimeError, ConnectionError)
    - Mock `em.market_buy` to raise the exception; assert `_emit("bot_error", ...)` is called and the loop continues to the next pair

  - [ ]* 4.5 Write property test for RiskManager.can_open() gating positions (Property 21)
    - **Property 21: RiskManager.can_open() gates every new position**
    - **Validates: Requirements 7.5**
    - Use `@given` with bot states that exceed each limit (daily loss, max drawdown, max open trades)
    - Assert `_open_position()` is never called when `can_open()` returns `False`


- [x] 5. Add new and modified backend routes to `run.py`
  - [x] 5.1 Add `POST /api/trading/backtest` route
    - Import `BacktestEngine` from `scalpx.backtest`; instantiate with `bot.em`, `bot.ind`, `RiskManager(_get_risk())`
    - Parse and validate JSON body: `pairs`, `strategies`, `timeframe`, `limit` (default 500)
    - Call `engine.run(...)`; on `BacktestTimeoutError` return HTTP 408; on `ValueError` return HTTP 400
    - On success return `{"ok": True, "result": ..., "skipped_pairs": [...]}` with HTTP 200
    - _Requirements: 2.6, 2.7_

  - [x] 5.2 Add `GET /api/trading/backtest/history` route
    - Query `BacktestResult` ordered by `created_at DESC`, limit 20
    - Return `[result.to_dict(), ...]` with HTTP 200
    - _Requirements: 8.4_

  - [x] 5.3 Add `POST /api/bot/suspend` and `POST /api/bot/resume` routes
    - `/api/bot/suspend`: call `bot.suspend()` (no-op if already suspended); return `{"ok": True}`
    - `/api/bot/resume`: call `bot.resume()` (no-op if not suspended); return `{"ok": True}`
    - _Requirements: 6.4, 6.5_

  - [x] 5.4 Extend `POST /api/bot/start` to accept `timeframe`, `pairs`, and `strategies`
    - Read optional `timeframe`, `pairs`, `strategies` from request JSON
    - Set `bot.state["trading_timeframe"]` to provided timeframe (default `"1m"` if omitted)
    - If `pairs` provided, set `bot.state["selected_pairs"] = pairs`
    - If `strategies` provided, override the strategy list passed to `bot.configure()`
    - Call `bot.configure(strategies_cfg, _get_risk())` then `bot.start()`
    - _Requirements: 5.4, 7.1, 7.2_

  - [x] 5.5 Extend `POST /api/settings` to persist TCP parameter selections
    - Accept and store `trading_timeframe`, `tcp_pairs`, `tcp_strategies` in the `BotState` `"settings"` JSON blob alongside existing fields
    - On `GET /api/status`, include `trading_timeframe`, `tcp_pairs`, `tcp_strategies` from saved settings in the response
    - _Requirements: 1.6_

  - [ ]* 5.6 Write unit tests for new routes in `tests/test_api.py`
    - Test `POST /api/trading/backtest` returns HTTP 408 on timeout (mock slow `fetch_ohlcv`)
    - Test `POST /api/trading/backtest` returns HTTP 400 for unknown strategy ID
    - Test `POST /api/bot/start` with not-connected bot returns HTTP 400
    - Test `POST /api/bot/suspend` → `POST /api/bot/resume` toggling `bot.state["suspended"]`
    - Test `GET /api/trading/backtest/history` returns at most 20 records newest-first


  - [ ]* 5.7 Write property test for parameter persistence round-trip (Property 2)
    - **Property 2: Parameter persistence round-trip**
    - **Validates: Requirements 1.6**
    - Use `@given` with valid timeframe strings, lists of pair symbols, lists of strategy IDs
    - POST to `/api/settings` then GET `/api/status`; assert returned `trading_timeframe`, `tcp_pairs`, `tcp_strategies` equal what was saved

- [x] 6. Checkpoint — backend API
  - Ensure all route tests pass and migrations apply cleanly (`alembic upgrade head`). Ask the user if questions arise.

- [ ] 7. Implement Trading Control Panel in `templates/dashboard.html` — Section A (Parameter Selection)
  - [-] 7.1 Add TCP Vue data properties to the `setup()` return object
    - Add: `tcpStep` (`'params'`), `suspended` (`false`), `tcpTimeframe` (`'15m'`), `tcpPairs` (`[]`), `tcpStrategies` (`[]`), `backtestLoading` (`false`), `backtestResult` (`null`), `backtestSkipped` (`[]`), `showConfirmDialog` (`false`)
    - Load persisted values from `/api/status` response fields `trading_timeframe`, `tcp_pairs`, `tcp_strategies` during `onMounted`
    - _Requirements: 1.6, 9.2_

  - [-] 7.2 Insert Trading Control Panel HTML above the `.metrics` grid in the dashboard section
    - Add a containing `<div class="card">` with a heading and four labelled subsections (A–D)
    - Section A: timeframe `<select>` with options `1m/5m/15m/1h/4h/1d` bound to `tcpTimeframe`; multi-select pair picker (checkboxes or `<select multiple>`) populated from `allPairs` bound to `tcpPairs`; multi-select strategy picker populated from `strategies` bound to `tcpStrategies`
    - Bind `:disabled="running"` on all three selectors per Requirement 1.4
    - Show inline validation message when `tcpPairs.length === 0 || tcpStrategies.length === 0`
    - Call `POST /api/settings` with `tcpTimeframe`, `tcpPairs`, `tcpStrategies` on each change to persist selections
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6_

  - [ ]* 7.3 Write property test for empty selection disabling backtest (Property 1)
    - **Property 1: Empty selection disables backtest**
    - **Validates: Requirements 1.5**
    - Use `@given` with empty pairs list, empty strategies list, and both empty
    - Assert the "Run Backtest" button has the `disabled` attribute and a validation message element exists in the DOM


- [ ] 8. Implement Trading Control Panel — Section B (Backtest & Results)
  - [-] 8.1 Add `runBacktest()` method and Section B HTML
    - "Run Backtest" button: disabled when `tcpPairs.length === 0 || tcpStrategies.length === 0 || backtestLoading`; shows `'...'` when `backtestLoading`
    - `runBacktest()`: set `backtestLoading = true`, `tcpStep = 'running_backtest'`; POST to `/api/trading/backtest` with `{pairs: tcpPairs, strategies: tcpStrategies, timeframe: tcpTimeframe, limit: 500}`
    - On 408 response: show toast "Backtest timed out — try fewer pairs or a higher timeframe"; reset to `'params'` step
    - On other error: `showToast(error, 'error')`; reset to `'params'` step
    - On success: set `backtestResult`, `backtestSkipped`, advance `tcpStep` to `'results'` (or back to `'params'` if `total_trades === 0`)
    - Always set `backtestLoading = false` in finally block
    - _Requirements: 2.6, 2.7, 3.5, 3.6, 9.4, 9.5_

  - [-] 8.2 Render backtest results card and skipped pairs warning
    - Results card (`v-if="tcpStep==='results' || tcpStep==='plan'"`) showing: `total_trades`, `win_rate`, `total_pnl`, `max_drawdown`, `sharpe_ratio`
    - Apply `p-pos` class when `total_pnl > 0`, `p-neg` when `total_pnl <= 0`
    - Apply green/amber/red CSS classes for `max_drawdown` thresholds (< 10 / 10–25 / > 25)
    - Warning card (`v-if="backtestSkipped.length > 0"`) listing each skipped pair and reason
    - "No signals generated" notice (`v-if="backtestResult && backtestResult.total_trades === 0"`)
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

  - [ ]* 8.3 Write property test for P&L colour-coding (Property 8)
    - **Property 8: P&L colour-coding correctness**
    - **Validates: Requirements 3.2**
    - Use `@given` with float values spanning positive, zero, negative range
    - Assert element has `p-pos` class for strictly positive values, `p-neg` for zero or negative

  - [ ]* 8.4 Write property test for max drawdown colour-coding (Property 9)
    - **Property 9: Max drawdown colour-coding correctness**
    - **Validates: Requirements 3.3**
    - Use `@given` with float values in [0, 100]
    - Assert correct CSS class applied for < 10, 10–25, > 25 ranges

  - [ ]* 8.5 Write property test for skipped pairs warning visibility (Property 10)
    - **Property 10: Skipped pairs warning visibility**
    - **Validates: Requirements 3.4**
    - Use `@given` with non-empty lists of pair strings in `skipped_pairs`
    - Assert warning element is visible and lists each pair name

  - [ ]* 8.6 Write property test for loading state preventing duplicate submissions (Property 24)
    - **Property 24: Loading state prevents duplicate API submissions**
    - **Validates: Requirements 9.4**
    - Simulate a request in-progress (`backtestLoading = true`)
    - Assert the "Run Backtest" button is disabled

  - [ ]* 8.7 Write property test for API errors surfacing via toast (Property 25)
    - **Property 25: API errors surface via toast notification**
    - **Validates: Requirements 9.5**
    - Use `@given` with error response structures (`ok: false`, HTTP error codes)
    - Assert `showToast` (or `toastMsg`) is called with `'error'` type


- [ ] 9. Implement Trading Control Panel — Section C (Trading Plan & Confirmation Dialog)
  - [-] 9.1 Render Trading Plan card
    - Show `v-if="tcpStep === 'plan'"` card listing: selected pairs, strategy names, timeframe, and all `RiskConfig` fields from `risk` Vue data property (max risk per trade, R/R ratio, SL ATR multiplier, trailing stop enabled/%, max open trades, daily loss limit)
    - "Approve & Start Trading" button: `v-if="!running"` (hidden when bot is Running)
    - "Cancel" button: resets `backtestResult = null`, `tcpStep = 'params'`, no order placed
    - Auto-advance to `'plan'` step when `backtestResult.total_trades >= 1`
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_

  - [-] 9.2 Implement Confirmation Dialog
    - Modal/overlay rendered `v-if="showConfirmDialog"` containing: Trading Plan summary, current account balance, sandbox/live mode indicator
    - Show prominent `"LIVE MODE — Real funds will be used."` warning `v-if="!sandbox"`
    - "Confirm — Start Trading" button: calls `confirmStart()`
    - Dismiss button: sets `showConfirmDialog = false`, returns to `'plan'` state
    - `confirmStart()`: POST to `/api/bot/start` with `{pairs: tcpPairs, strategies: tcpStrategies, timeframe: tcpTimeframe}`; on error display error inside dialog (keep dialog open); on success close dialog, show toast "Bot started", reset panel to show Running controls
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6_

  - [ ]* 9.3 Write property test for Trading Plan shown only when backtest has trades (Property 11)
    - **Property 11: Trading Plan shown only when backtest has trades**
    - **Validates: Requirements 4.1**
    - Use `@given` with `total_trades` values (0 and positive integers)
    - Assert plan card is rendered when `total_trades >= 1` and NOT rendered when `total_trades == 0`

  - [ ]* 9.4 Write property test for Trading Plan card containing all required fields (Property 12)
    - **Property 12: Trading Plan card contains all required fields**
    - **Validates: Requirements 4.2**
    - Use `@given` with varied pairs, strategies, and risk config combinations
    - Assert all required fields are present in the rendered card: pair names, strategy names, timeframe, all 7 risk config values

  - [ ]* 9.5 Write property test for Approve button hidden when bot is Running (Property 13)
    - **Property 13: Approve button hidden when bot is Running**
    - **Validates: Requirements 4.5**
    - Use `@given` with any panel state combined with `running = True`
    - Assert "Approve & Start Trading" button is absent from the DOM

  - [ ]* 9.6 Write property test for live mode warning in Confirmation Dialog (Property 14)
    - **Property 14: Live mode warning in Confirmation Dialog**
    - **Validates: Requirements 5.3**
    - Use `@given` with `sandbox = False`
    - Assert warning text "LIVE MODE — Real funds will be used." is visible in the dialog

  - [ ]* 9.7 Write property test for correct payload sent to /api/bot/start (Property 15)
    - **Property 15: Confirmation dialog sends correct payload to /api/bot/start**
    - **Validates: Requirements 5.4**
    - Use `@given` with arbitrary pairs, strategies, and timeframe combinations
    - Assert the intercepted POST body contains exactly those pairs, strategies, and timeframe


- [ ] 10. Implement Trading Control Panel — Section D (Bot Lifecycle Controls)
  - [-] 10.1 Render bot lifecycle buttons and status badge
    - "Start Trading" button: `v-if="!running"`, `:disabled="running || !connected"`, calls `showConfirmDialog = true` (or direct start when plan already approved)
    - "Suspend" button: `v-if="running && !suspended"`, `:disabled="!running || suspended"`, calls `suspendBot()`
    - "Resume" button: `v-if="suspended"`, calls `resumeBot()`
    - "Stop" button: `v-if="running || suspended"`, calls `stopBot()`
    - Status badge: displays "Running" / "Suspended" / "Stopped" with colour-coded CSS class updated from `state_update` SocketIO events
    - _Requirements: 6.1, 6.2, 6.3, 6.5, 6.7_

  - [ ] 10.2 Implement `suspendBot()`, `resumeBot()` methods and wire SocketIO state updates
    - `suspendBot()`: POST `/api/bot/suspend`; on success set `suspended = true`; show toast "Bot suspended — monitoring open positions"
    - `resumeBot()`: POST `/api/bot/resume`; on success set `suspended = false`; show toast "Bot resumed — scanning for entries"
    - On `state_update` SocketIO event: update `running` and `suspended` Vue properties from payload
    - On each state transition show toast describing the new state (Requirement 6.8)
    - _Requirements: 6.4, 6.5, 6.8_

  - [ ]* 10.3 Write property test for bot lifecycle button states (Property 16)
    - **Property 16: Bot lifecycle button states are consistent with bot state**
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.5**
    - Use `@given` with all (running, suspended, connected) boolean combinations (8 states)
    - Assert each button's enabled/visible state matches the rules defined in the requirements

  - [ ]* 10.4 Write property test for status badge reflecting SocketIO state updates (Property 17)
    - **Property 17: Status badge reflects SocketIO state updates**
    - **Validates: Requirements 6.7**
    - Use `@given` with bot state values (running/suspended/stopped)
    - Assert status badge text and CSS class update when `state_update` event is received

  - [ ]* 10.5 Write property test for toast notification on every state transition (Property 18)
    - **Property 18: Toast notification on every state transition**
    - **Validates: Requirements 6.8**
    - Use `@given` to cover all four transitions: Stopped→Running, Running→Suspended, Suspended→Running, Running/Suspended→Stopped
    - Assert `toastMsg` is non-empty after each transition

- [~] 11. Checkpoint — frontend panel
  - Ensure Section A–D render correctly, SocketIO events drive reactive updates, and all related tests pass. Ask the user if questions arise.


- [ ] 12. Wire live trading path and SocketIO events
  - [~] 12.1 Handle `trade_opened` and `bot_error` SocketIO events in the frontend
    - In the existing `socket.on("trade_opened", ...)` handler (or add one): update `openPositions` so the new position appears in the Open Positions table within the 10-second window
    - Add `socket.on("bot_error", (data) => showToast(data.message, 'error'))` handler
    - _Requirements: 7.3, 7.4_

  - [~] 12.2 Verify `ScalpingBot._open_position` emits `trade_opened` and handles exceptions correctly
    - Confirm the existing `self._emit("trade_opened", pos)` call in `_open_position` fires correctly after the DB commit
    - Wrap `_open_position` order-placement block to catch all exceptions: log error, call `self._emit("bot_error", {"message": str(e)})`, and `return` (do not re-raise) so the loop continues
    - Confirm `RiskManager.can_open()` is called in `_tick` before the scanning loop — no change needed if already present; otherwise add the guard
    - _Requirements: 7.3, 7.4, 7.5_

  - [ ]* 12.3 Write integration tests for live trading path in `tests/test_bot.py`
    - Test that `_open_position` emits `"trade_opened"` SocketIO event after successful order
    - Test that `_open_position` emits `"bot_error"` and does not raise when exchange throws
    - Test that `stop()` sets `running = False` and halts the loop

- [x] 13. Add `hypothesis` to `requirements.txt` and update `conftest.py`
  - [x] 13.1 Add `hypothesis==6.112.2` and `vectorbt` to `requirements.txt`
    - Add `hypothesis==6.112.2` pinned for Python 3.12+ compatibility
    - Add `vectorbt` (latest) for portfolio backtesting — replaces custom candle-by-candle simulation
    - _Requirements: (testing infrastructure, 2.3, 2.4)_

  - [x] 13.2 Add shared Hypothesis fixtures and settings to `tests/conftest.py`
    - Import `hypothesis.settings` and configure `max_examples=100` as project default via `settings.register_profile("ci", max_examples=100)`
    - Add a `backtest_engine` fixture that returns a `BacktestEngine` with mocked `ExchangeManager`, real `IndicatorEngine`, and real `RiskManager(risk_config)`
    - Add `flask_test_client` fixture wrapping the Flask `app` from `run.py` with `app.config["TESTING"] = True`
    - _Requirements: (testing infrastructure)_

- [~] 14. Final checkpoint — full integration
  - Ensure `alembic upgrade head` applies migration 004 cleanly, all 25 property tests and all integration tests pass, and the dashboard panel is functional end-to-end. Ask the user if questions arise.


---

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Each task references specific requirements for traceability
- Checkpoints (tasks 3, 6, 11, 14) ensure incremental validation at meaningful milestones
- All property tests live in `tests/test_backtest.py` (backend properties P3–P7, P19–P23) and `tests/test_tcp.py` (frontend/API properties P1–P2, P8–P18, P24–P25)
- `hypothesis==6.112.2` must be added to `requirements.txt` before running property tests
- Migration 004 must be applied (`alembic upgrade head`) before any backtest routes are exercised
- The frontend uses Vue.js 3 Composition API patterns already established in `dashboard.html`; no new frameworks introduced
- All CSS uses the existing SCALPX design system variables (`--accent`, `--bg2`, etc.) and utility classes (`.card`, `.btn`, `.badge`, `.form-group`)

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "13.1"] },
    { "id": 1, "tasks": ["2.1", "13.2"] },
    { "id": 2, "tasks": ["2.2", "2.3", "4.1"] },
    { "id": 3, "tasks": ["2.4", "2.5", "4.2"] },
    { "id": 4, "tasks": ["2.6", "2.7", "2.8", "2.9", "4.3", "4.4", "4.5"] },
    { "id": 5, "tasks": ["2.10", "2.11", "5.1", "5.2", "5.3", "5.4", "5.5"] },
    { "id": 6, "tasks": ["5.6", "5.7", "7.1"] },
    { "id": 7, "tasks": ["7.2"] },
    { "id": 8, "tasks": ["7.3", "8.1"] },
    { "id": 9, "tasks": ["8.2", "9.1"] },
    { "id": 10, "tasks": ["8.3", "8.4", "8.5", "8.6", "8.7", "9.2"] },
    { "id": 11, "tasks": ["9.3", "9.4", "9.5", "9.6", "9.7", "10.1"] },
    { "id": 12, "tasks": ["10.2"] },
    { "id": 13, "tasks": ["10.3", "10.4", "10.5", "12.1"] },
    { "id": 14, "tasks": ["12.2"] },
    { "id": 15, "tasks": ["12.3"] }
  ]
}
```
