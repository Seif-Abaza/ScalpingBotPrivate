# Requirements Document

## Introduction

This feature adds a prominent **Trading Control Panel** to the Dashboard (home tab) of the SCALPX crypto scalping bot. The panel gives users a single, clean interface to configure trading parameters (timeframe, coin pairs, strategies), run a pre-trade backtest against historical OHLCV data, review the results and the generated trading plan, confirm or reject the plan, and then start, suspend, or stop live trading — all without leaving the Dashboard.

The feature extends the existing Flask/SocketIO backend, the `ScalpingBot` engine, and the Vue.js SPA (`dashboard.html`). No new dependencies are introduced; all backtest logic uses `pandas_ta` + the existing `IndicatorEngine` and `StrategyBase` infrastructure, and all live-order placement uses the existing `ExchangeManager`.

---

## Glossary

- **Trading_Control_Panel**: The new UI section rendered on the Dashboard tab that hosts all trading configuration, backtest, plan review, confirmation, and bot-control actions.
- **Backtest_Engine**: The backend component (`/api/trading/backtest`) that fetches historical OHLCV data via `ExchangeManager`, applies `IndicatorEngine.compute()`, runs each selected `StrategyBase` instance, and produces `BacktestResult` objects.
- **BacktestResult**: A data structure containing: `total_trades`, `win_rate` (%), `total_pnl` (USDT), `max_drawdown` (%), `sharpe_ratio`, and a list of individual simulated trades.
- **Trading_Plan**: A read-only summary generated after a successful backtest, listing: selected pairs, selected strategies, chosen timeframe, active `RiskConfig` parameters (max risk per trade, SL/TP ratios, trailing stop), and the `BacktestResult` summary.
- **Confirmation_Dialog**: The modal or inline component that displays the `Trading_Plan` and requires an explicit user approval before live orders are placed.
- **Bot_Control**: The trio of actions — Start Trading, Suspend, and Stop — that control the lifecycle of the `ScalpingBot` daemon thread.
- **Suspended_State**: A bot lifecycle state where the `ScalpingBot` ceases scanning for new entries but continues managing (trailing stops, SL/TP) already open positions.
- **OHLCV**: Open, High, Low, Close, Volume candlestick data fetched via `ExchangeManager.fetch_ohlcv()`.
- **Strategy_ID**: The string key (`ema_cross`, `rsi_reversion`, etc.) used by `build_strategy()` to instantiate a `StrategyBase` subclass.
- **Timeframe**: A ccxt-compatible candle interval string: `1m`, `5m`, `15m`, `1h`, `4h`, or `1d`.

---

## Requirements

### Requirement 1: Trading Parameter Selection

**User Story:** As a trader, I want to select the timeframe, coin pairs, and strategies I intend to trade before starting, so that I can tailor each session to current market conditions.

#### Acceptance Criteria

1. THE `Trading_Control_Panel` SHALL display a timeframe selector with options `1m`, `5m`, `15m`, `1h`, `4h`, and `1d`.
2. THE `Trading_Control_Panel` SHALL display a multi-select coin pair picker populated from the pairs returned by `GET /api/pairs`.
3. THE `Trading_Control_Panel` SHALL display a multi-select strategy picker showing all `Strategy_ID` values returned by `GET /api/status` (`strategies` field), with each strategy's enabled/disabled state reflected.
4. WHILE the bot is in the Running state, THE `Trading_Control_Panel` SHALL render the timeframe, pair, and strategy selectors as read-only.
5. IF the user has not selected at least one coin pair and at least one strategy, THEN THE `Trading_Control_Panel` SHALL disable the "Run Backtest" button and display an inline validation message indicating which selections are missing.
6. THE `Trading_Control_Panel` SHALL persist the most recent parameter selections to `BotState` via `POST /api/settings` so that they survive a page reload.

---

### Requirement 2: Pre-Trade Backtest

**User Story:** As a trader, I want to run a backtest with my chosen parameters before committing real capital, so that I can evaluate strategy performance on recent historical data.

#### Acceptance Criteria

1. WHEN the user clicks the "Run Backtest" button with at least one pair and one strategy selected, THE `Backtest_Engine` SHALL fetch a minimum of 500 OHLCV candles per selected pair at the chosen `Timeframe` via `ExchangeManager.fetch_ohlcv()`.
2. WHEN the `Backtest_Engine` fetches OHLCV data, THE `Backtest_Engine` SHALL apply `IndicatorEngine.compute()` to each pair's DataFrame before running strategies.
3. WHEN the `Backtest_Engine` runs a strategy, THE `Backtest_Engine` SHALL simulate entries and exits using `RiskManager.calc_stop_loss()` and `RiskManager.calc_take_profit()` applied to each generated signal, without placing real orders.
4. WHEN a backtest completes, THE `Backtest_Engine` SHALL return a `BacktestResult` containing: `total_trades` (integer ≥ 0), `win_rate` (float, 0–100%), `total_pnl` (float, USDT), `max_drawdown` (float, 0–100%), and `sharpe_ratio` (float).
5. IF `ExchangeManager.fetch_ohlcv()` returns fewer than 100 candles for a pair, THEN THE `Backtest_Engine` SHALL exclude that pair from the backtest and include it in a `skipped_pairs` list in the response.
6. IF the backtest takes longer than 30 seconds, THEN THE `Backtest_Engine` SHALL return a timeout error with HTTP 408 and THE `Trading_Control_Panel` SHALL display a "Backtest timed out — try fewer pairs or a higher timeframe" message.
7. THE `Backtest_Engine` SHALL be exposed at `POST /api/trading/backtest` and accept: `pairs` (list of strings), `strategies` (list of `Strategy_ID` strings), `timeframe` (string), and `limit` (integer, default 500).

---

### Requirement 3: Backtest Results Display

**User Story:** As a trader, I want to see clear backtest results before I approve live trading, so that I can make an informed decision about whether to proceed.

#### Acceptance Criteria

1. WHEN a backtest completes successfully, THE `Trading_Control_Panel` SHALL display the `BacktestResult` metrics — total trades, win rate, total P&L, max drawdown, and Sharpe ratio — in a visually distinct results card.
2. THE `Trading_Control_Panel` SHALL colour-code the total P&L value: green for positive values and red for negative or zero values.
3. THE `Trading_Control_Panel` SHALL colour-code the max drawdown value: green for values below 10%, amber for values 10–25%, and red for values above 25%.
4. WHEN a `skipped_pairs` list is non-empty, THE `Trading_Control_Panel` SHALL display a warning listing each skipped pair and the reason (e.g., "Insufficient data").
5. WHEN the backtest returns zero trades, THE `Trading_Control_Panel` SHALL display a "No signals generated — consider adjusting strategy parameters or timeframe" notice in place of the results card.
6. WHILE a backtest is running, THE `Trading_Control_Panel` SHALL display a loading indicator and disable the "Run Backtest" button to prevent concurrent backtest submissions.

---

### Requirement 4: Trading Plan Display

**User Story:** As a trader, I want to review the exact plan that will be executed before approving live trading, so that I have full visibility into what the bot will do.

#### Acceptance Criteria

1. WHEN a backtest returns at least one trade, THE `Trading_Control_Panel` SHALL generate and display a `Trading_Plan` card immediately below the backtest results.
2. THE `Trading_Plan` card SHALL list: selected pairs (comma-separated), selected strategies (by name), chosen timeframe, and the active `RiskConfig` parameters (max risk per trade %, risk/reward ratio, SL ATR multiplier, trailing stop enabled/disabled, trailing stop %, max open trades, daily loss limit %).
3. THE `Trading_Plan` card SHALL include an "Approve & Start Trading" button and a "Cancel" button.
4. WHEN the user clicks "Cancel", THE `Trading_Control_Panel` SHALL dismiss the `Trading_Plan` card, reset the backtest results, and return to the parameter selection state without placing any orders.
5. THE `Trading_Control_Panel` SHALL NOT display the "Approve & Start Trading" button when the bot is already in the Running state.

---

### Requirement 5: User Confirmation Before Live Trading

**User Story:** As a trader, I want to confirm the trading plan before real orders are placed, so that I cannot accidentally start live trading.

#### Acceptance Criteria

1. WHEN the user clicks "Approve & Start Trading", THE `Confirmation_Dialog` SHALL appear and display a summary of the `Trading_Plan` along with the current account balance and sandbox/live mode indicator.
2. THE `Confirmation_Dialog` SHALL require an explicit action — clicking a clearly labelled "Confirm — Start Trading" button — before THE `Dashboard` initiates the start sequence.
3. IF the account is in live (non-sandbox) mode, THE `Confirmation_Dialog` SHALL display a prominent warning: "LIVE MODE — Real funds will be used."
4. WHEN the user clicks "Confirm — Start Trading", THE `Dashboard` SHALL call `POST /api/bot/start` with the selected pairs, strategies, and timeframe, then apply those settings to `ScalpingBot` before starting the trading loop.
5. WHEN the user dismisses the `Confirmation_Dialog` without confirming, THE `Dashboard` SHALL return to the `Trading_Plan` display state without placing any orders.
6. IF `POST /api/bot/start` returns an error, THEN THE `Dashboard` SHALL display the error message inside the `Confirmation_Dialog` and keep the dialog open.

---

### Requirement 6: Bot Lifecycle Controls (Start / Suspend / Stop)

**User Story:** As a trader, I want Start, Suspend, and Stop controls on the Dashboard, so that I can manage the bot's trading lifecycle without navigating to other tabs.

#### Acceptance Criteria

1. THE `Trading_Control_Panel` SHALL display a "Start Trading" button that is enabled only when the bot is in the Stopped state and the exchange is connected.
2. THE `Trading_Control_Panel` SHALL display a "Suspend" button that is enabled only when the bot is in the Running state.
3. THE `Trading_Control_Panel` SHALL display a "Stop" button that is enabled only when the bot is in the Running or Suspended state.
4. WHEN the user clicks "Suspend", THE `Dashboard` SHALL call `POST /api/bot/suspend` and THE `ScalpingBot` SHALL enter the `Suspended_State`, ceasing new entry scanning while continuing to manage open positions.
5. WHEN the bot is in the `Suspended_State`, THE `Trading_Control_Panel` SHALL display a "Resume" button that calls `POST /api/bot/resume` and returns the bot to the Running state.
6. WHEN the user clicks "Stop", THE `Dashboard` SHALL call `POST /api/bot/stop` and THE `ScalpingBot` SHALL halt the trading loop and set `running` to `false`.
7. THE `Trading_Control_Panel` SHALL reflect the bot's current state (Running / Suspended / Stopped) via a clearly visible status badge updated in real time via SocketIO `state_update` events.
8. WHEN the bot transitions between states, THE `Dashboard` SHALL emit a toast notification describing the new state (e.g., "Bot suspended — monitoring open positions").

---

### Requirement 7: Live Trading Initiation

**User Story:** As a trader, I want the bot to begin placing real orders immediately after I approve the plan, so that I don't miss trading opportunities.

#### Acceptance Criteria

1. WHEN the user approves the `Trading_Plan`, THE `ScalpingBot` SHALL call `bot.configure()` with the selected strategies and the active `RiskConfig` before calling `bot.start()`.
2. WHEN `bot.start()` is called, THE `ScalpingBot` SHALL use `ExchangeManager.fetch_ohlcv()` with the user-selected `Timeframe` (not the hardcoded `"1m"`) during the scanning loop.
3. WHEN the bot places a new order, THE `Dashboard` SHALL receive a `trade_opened` SocketIO event and display the new position in the Open Positions table within 10 seconds.
4. IF `ExchangeManager` raises an exception during order placement, THEN THE `ScalpingBot` SHALL log the error, emit a `bot_error` SocketIO event with the error message, and continue scanning other pairs.
5. THE `ScalpingBot` SHALL apply `RiskManager.can_open()` before every new position, respecting the active daily loss limit, max drawdown, and max open trades constraints configured in `RiskConfig`.

---

### Requirement 8: Backtest Result Persistence

**User Story:** As a trader, I want backtest results to be saved, so that I can compare runs and audit past decisions.

#### Acceptance Criteria

1. WHEN a backtest completes, THE `Backtest_Engine` SHALL persist a `BacktestResult` record — pairs, strategies, timeframe, `total_trades`, `win_rate`, `total_pnl`, `max_drawdown`, `sharpe_ratio`, and timestamp — to a new `backtest_results` table in the SQLite database.
2. THE `backtest_results` table SHALL be created via a new Alembic migration.
3. WHEN a user navigates back to the Dashboard after a completed backtest, THE `Trading_Control_Panel` SHALL display the most recent `BacktestResult` for the currently selected parameters, if one exists in the database.
4. THE `Backtest_Engine` SHALL expose `GET /api/trading/backtest/history` returning the last 20 backtest records, ordered by timestamp descending.

---

### Requirement 9: UI Appearance and Usability

**User Story:** As a trader, I want the Trading Control Panel to be clean, clear, and intuitive, so that I can operate it quickly and confidently under time pressure.

#### Acceptance Criteria

1. THE `Trading_Control_Panel` SHALL be the first visible section on the Dashboard tab, rendered above the existing P&L metrics.
2. THE `Trading_Control_Panel` SHALL use the existing SCALPX design system: CSS custom properties (`--accent`, `--bg2`, `--t1`, `--t2`, `--t3`), `.card`, `.btn`, `.badge`, and `.form-group` classes from `static/style.css`.
3. THE `Trading_Control_Panel` SHALL be fully responsive, maintaining usability at viewport widths from 768 px upward.
4. WHEN any API call from the `Trading_Control_Panel` is in-flight, THE `Trading_Control_Panel` SHALL display a loading state on the triggering button (spinner or "..." label) and prevent duplicate submissions.
5. WHEN any API call returns an error, THE `Trading_Control_Panel` SHALL display the error message using the existing toast notification system (`toastMsg` / `toastType` Vue data properties).
6. THE `Trading_Control_Panel` SHALL group controls into logical visual sections: (a) Parameter Selection, (b) Backtest & Results, (c) Trading Plan & Confirmation, (d) Bot Lifecycle Controls — each clearly labelled with a section heading.
