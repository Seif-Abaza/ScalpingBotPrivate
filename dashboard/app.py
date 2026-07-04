"""FastAPI-based monitoring dashboard (optional)."""

from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger("scalpx.dashboard")

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import JSONResponse
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False


def create_app(engine=None, db_url: str = "sqlite:///scalpx.db"):
    """Create the FastAPI dashboard app.

    Args:
        engine: Optional TradingEngine instance for live data.
        db_url: Database URL for historical queries.

    Returns:
        FastAPI application instance.
    """
    if not FASTAPI_AVAILABLE:
        raise ImportError("FastAPI is required for the dashboard. Install with: pip install fastapi uvicorn")

    app = FastAPI(title="SCALPX Dashboard", version="2.0")

    @app.get("/")
    async def root():
        return {"name": "SCALPX", "version": "2.0", "status": "running" if engine and engine.running else "stopped"}

    @app.get("/api/status")
    async def status():
        if not engine:
            return {"ok": False, "error": "No engine connected"}
        return {
            "ok": True,
            "running": engine.running,
            "connected": engine.connected,
            "balance": engine.balance,
            "daily_pnl": engine.daily_pnl,
            "total_pnl": engine.total_pnl,
            "trades_today": engine.trades_today,
            "open_positions": len(engine.open_positions),
        }

    @app.get("/api/positions")
    async def positions():
        if not engine:
            return {"ok": False, "error": "No engine connected"}
        return {"ok": True, "positions": [p for p in engine.open_positions]}

    @app.get("/api/trades")
    async def trades(limit: int = 100):
        try:
            from scalpx.database.engine import get_session
            from scalpx.database.models import Trade
            Session = get_session()
            db = Session()
            rows = db.query(Trade).order_by(Trade.id.desc()).limit(limit).all()
            db.close()
            return {"ok": True, "trades": [r.to_dict() for r in rows]}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @app.get("/api/pnl")
    async def pnl(days: int = 30):
        try:
            from scalpx.database.engine import get_session
            from scalpx.database.models import DailyPnl
            Session = get_session()
            db = Session()
            rows = db.query(DailyPnl).order_by(DailyPnl.date.desc()).limit(days).all()
            db.close()
            return {"ok": True, "pnl": [r.to_dict() for r in rows]}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @app.get("/api/health")
    async def health():
        return {"status": "ok"}

    return app


def run_dashboard(host: str = "0.0.0.0", port: int = 8080, engine=None, db_url: str = "sqlite:///scalpx.db"):
    """Run the dashboard server."""
    import uvicorn
    app = create_app(engine=engine, db_url=db_url)
    log.info("Dashboard starting on http://%s:%d", host, port)
    uvicorn.run(app, host=host, port=port)
