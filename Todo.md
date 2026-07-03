# SCALPX v2.0 — TODO

## Completed ✅
- [x] Phase 1: Quick fixes — validate API keys (dashboard + backend), fix /api/analyze/ 404 with path param
- [x] Phase 2: DB persistence — add entry_info_json to Trade/Position, load/save settings via BotState
- [x] Phase 3: API key loading chain — DB → .env → empty, save keys to DB on connect
- [x] Phase 4: Pair combobox — /api/pairs endpoint, searchable dropdown in settings
- [x] Phase 5: User-pair-scoped data — filter trades/daily_pnl/allocations by selected_pairs
- [x] Phase 6: Position transparency — _build_entry_info(), expandable rows in UI
- [x] Phase 7: Real-time indicators — _emit_indicators() in bot.py, SocketIO broadcast every ~15s, request_indicators handler
- [x] Phase 9: Telegram notifications — telegram.py with trade open/close alerts

## Completed ✅ (Bugs)
- [x] BUG FIX: Position model missing columns — ALREADY has opened_at, highest_price, lowest_price
- [x] BUG FIX: telegram.py configure() — ALREADY accepts enabled=None parameter
- [x] BUG FIX: VolumeBreakout strategy — STALE (strategy doesn't exist in STRATEGY_MAP)

## Completed ✅
- [x] Phase 7: Real-time indicators — _emit_indicators() in bot.py, SocketIO broadcast every ~15s
- [x] Phase 8: Multi-timeframe strategies — _get_higher_tf_trend() in bot.py, wired into _scan_pair()
- [x] Phase 10: Dashboard UI — wire real-time indicator panel
  - [x] 10.1: _emit_indicators() broadcasts `indicator_update` every ~15s
  - [x] 10.2: Client-side `initSocket()` listens for `indicator_update`, updates `rtIndicators`
  - [x] 10.3: Live Stream card in indicators tab (Close, EMA21/55, RSI, MACD, BB, ATR, Stoch, ADX, Vol, SuperTrend)
  - [x] 10.4: rtIndicators returned in dashboard API response
  - [x] 10.5: 153/153 tests passing

## SCALPX v2.0 Upgrade ✅ (ALL COMPLETE)

### Trade Event Logging
- [x] TradeLog model in scalpx/models.py (lines 72-118)
- [x] _log_trade_event() method in scalpx/bot.py (lines 270-308)
- [x] Hooks in _open_position() (line 437) and _close_position() (line 531)
- [x] TradeLog import added to bot.py and run.py
- [x] /api/trades/log GET endpoint in run.py with query params
- [x] Dashboard sidebar nav link + Trade Log section HTML (lines 499-613)
- [x] Vue refs (tradeLog, tradeLogPage, tradeLogTotal, etc.) at lines 985-992
- [x] loadTradeLog() async function at lines 993-1016
- [x] Return object updated at line 1154

### Strategy Upgrades
- [x] SignalQuality dataclass (lines 61-86)
- [x] MultiTimeframeConfluence class (lines 1022-1109)
- [x] AdaptiveStrategyWrapper class (lines 1115-1210)
- [x] SignalQualityScorer class (lines 1216-1370)
- [x] STRATEGY_MAP updated — 11 strategies (was 9)
- [x] get_all_strategies() .strip() fix

### Tests
- [x] tests/test_strategies_v2.py — 35 tests
- [x] tests/test_trade_log.py — 12 tests
- [x] Full suite: 200 tests passing

### Comments Cleanup
- [x] Removed ~15 unnecessary inline comments from new classes
