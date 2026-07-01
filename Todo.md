# SCALPX v2.0 — TODO

## Completed ✅
- [x] Phase 1: Quick fixes — validate API keys (dashboard + backend), fix /api/analyze/ 404 with path param
- [x] Phase 2: DB persistence — add entry_info_json to Trade/Position, load/save settings via BotState
- [x] Phase 3: API key loading chain — DB → .env → empty, save keys to DB on connect
- [x] Phase 4: Pair combobox — /api/pairs endpoint, searchable dropdown in settings
- [x] Phase 5: User-pair-scoped data — filter trades/daily_pnl/allocations by selected_pairs
- [x] Phase 6: Position transparency — _build_entry_info(), expandable rows in UI
- [x] Phase 9: Telegram notifications — telegram.py with trade open/close alerts

## In Progress 🔄
- [ ] BUG FIX: Position model missing columns (opened_at, highest_price, lowest_price)
- [ ] BUG FIX: telegram.py configure() missing enabled parameter
- [ ] BUG FIX: VolumeBreakout references volume_sma_20 but indicators creates vol_sma20
- [ ] Phase 7: Real-time indicators — SocketIO periodic updates for selected pairs
- [ ] Phase 8: Multi-timeframe strategies — add higher-TF confirmation to key strategies
- [ ] Phase 10: Dashboard UI — wire real-time indicator panel
