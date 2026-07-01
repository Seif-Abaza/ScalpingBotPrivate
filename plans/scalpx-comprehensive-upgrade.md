# SCALPX v2.0 Comprehensive Upgrade Plan

## Phase 1 — Quick Fixes
1. Add `validate_exchange_keys()` to `scalpx/exchange.py`
2. Add `POST /api/settings/validate` endpoint to `run.py`
3. Add "Validate Keys" button in dashboard Settings tab (before Save)
4. Add frontend toast feedback for validation result

## Phase 2 — Combobox Pair Selector
1. Replace free-text pairs input with searchable dropdown
2. Fetch available USDT pairs from exchange on connect
3. Multi-select with tag chips

## Phase 3 — Settings Persistence
1. Save API keys to database (`BotState` or new `ApiKeyConfig` model)
2. Save all settings (daily_target, account_mode, selected_pairs, etc.)
3. Persist to `.env` on save

## Phase 4 — API Key Loading Chain
1. Load order: .env → DB → runtime (dashboard input)
2. On startup, auto-connect if keys exist in DB
3. Runtime override takes precedence

## Phase 5 — Fix /api/analyze
1. Verify endpoint works with path param `<symbol>`
2. Add error handling for missing exchange connection
3. Return full indicator data for modal display

## Phase 6 — Rebuild Trading Strategies
1. Review all 9 built-in strategies for correctness
2. Fix signal generation logic
3. Add proper multi-timeframe confirmation
4. Test with backtesting data

## Phase 7 — Real-time Indicators
1. Add WebSocket updates for indicator values
2. Dashboard shows live RSI, MACD, BB for selected pairs
3. Auto-refresh on new candle

## Phase 8 — Filter Data by Selected Pairs
1. Trade history filtered by selected pairs
2. P&L chart filtered by selected pairs
3. Allocation table filtered

## Phase 9 — Transparent Position Entry
1. Show entry price, current price, SL/TP on positions table
2. Real-time P&L per position
3. Visual indicators (profit/loss coloring)

## Phase 10 — Telegram Notifications
1. Add `python-telegram-bot` dependency
2. Notify on: position open, position close, daily summary
3. Configurable via settings
