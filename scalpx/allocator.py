"""Momentum-based profit target allocator across coins."""
import numpy as np
import logging
log = logging.getLogger("scalpx.allocator")

class ProfitAllocator:
    def __init__(self, exchange_manager):
        self.em = exchange_manager

    def scan(self, quote="USDT", top_n=10):
        try:
            tickers = self.em.fetch_tickers()
        except Exception as e:
            log.error("Ticker scan failed: %s", e)
            return []
        cands = []
        for sym, t in tickers.items():
            if not sym.endswith(f"/{quote}"): continue
            vol = t.get("quoteVolume") or 0
            if vol < 500_000: continue
            pct = abs(t.get("percentage") or 0)
            bid = t.get("bid") or 0
            ask = t.get("ask") or 0
            spread = ((ask - bid) / bid * 100) if bid > 0 else 99
            score = pct * 0.4 + np.log1p(vol) * 0.35 - spread * 0.25
            cands.append({
                "symbol": sym, "score": round(score, 3),
                "volatility": round(pct, 2), "volume": round(vol, 0),
                "spread": round(spread, 4), "price": t.get("last", 0),
                "change_24h": round(t.get("percentage") or 0, 2),
            })
        cands.sort(key=lambda x: x["score"], reverse=True)
        return cands[:top_n]

    def allocate(self, daily_target_pct, balance, pairs):
        if not pairs or balance <= 0: return []
        total = sum(p["score"] for p in pairs if p["score"] > 0)
        if total <= 0: return []
        target = balance * daily_target_pct / 100
        result = []
        for p in pairs:
            if p["score"] <= 0: continue
            w = p["score"] / total
            result.append({**p, "weight": round(w, 4),
                          "target_amount": round(target * w, 2),
                          "target_pct": round(daily_target_pct * w, 3)})
        return result
