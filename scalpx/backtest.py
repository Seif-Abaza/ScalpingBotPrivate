"""BacktestEngine — vectorbt-powered backtesting for SCALPX v2.0.

Uses vectorbt's Portfolio.from_signals() for vectorised portfolio simulation,
providing accurate metrics (win_rate, total_pnl, max_drawdown, sharpe_ratio).
Falls back to a manual candle-by-candle simulation when vectorbt is unavailable
(e.g. numpy compatibility issues on newer environments).
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from scalpx.database import SessionLocal
from scalpx.indicators import IndicatorEngine
from scalpx.models import BacktestResult
from scalpx.risk import RiskManager
from scalpx.strategies import Direction, build_strategy

try:
    import vectorbt as vbt
    VBT_AVAILABLE = True
except (ImportError, Exception):
    VBT_AVAILABLE = False

log = logging.getLogger("scalpx.backtest")


# ─── Exceptions ──────────────────────────────────────────────────────────────

class BacktestTimeoutError(Exception):
    """Raised when the backtest run exceeds the configured timeout."""


# ─── Data Structures ─────────────────────────────────────────────────────────

@dataclass
class SimulatedTrade:
    """A single simulated trade produced by the backtest engine."""
    symbol: str
    strategy_id: str
    side: str          # "buy" | "sell"
    entry_price: float
    exit_price: float
    entry_candle: int  # index into the source DataFrame
    exit_candle: int
    pnl: float         # USDT
    pnl_pct: float
    exit_reason: str   # "tp" | "sl" | "end_of_data"


# ─── Engine ──────────────────────────────────────────────────────────────────

class BacktestEngine:
    """Runs symbol-by-symbol backtests using vectorbt portfolio simulation.

    Constructor args are injected so tests can substitute mocks easily.
    """

    VALID_TIMEFRAMES = {"1m", "5m", "15m", "1h", "4h", "1d"}

    def __init__(
        self,
        exchange_manager,
        indicator_engine: IndicatorEngine,
        risk_manager: RiskManager,
    ) -> None:
        self.em = exchange_manager
        self.ind = indicator_engine
        self.rm = risk_manager

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(
        self,
        pairs: list,
        strategy_configs: list,
        timeframe: str,
        limit: int = 500,
        timeout_seconds: int = 30,
    ) -> dict:
        """Run backtest for given pairs/strategies/timeframe.

        Uses vectorbt for simulation when available. Enforces a 30-second
        timeout. Persists the result to DB (best-effort).

        Returns:
            {
                "ok": bool,
                "result": BacktestResultDict | None,
                "skipped_pairs": list,
                "error": str | None,
            }
        """
        # Validate timeframe
        if timeframe not in self.VALID_TIMEFRAMES:
            return {
                "ok": False,
                "error": (
                    f"Invalid timeframe '{timeframe}'. "
                    f"Must be one of {sorted(self.VALID_TIMEFRAMES)}"
                ),
                "skipped_pairs": [],
            }

        # Validate and build strategy instances
        strategies = []
        for cfg in strategy_configs:
            try:
                s = build_strategy(cfg) if isinstance(cfg, dict) else cfg
                strategies.append(s)
            except (ValueError, KeyError) as exc:
                return {
                    "ok": False,
                    "error": f"Unknown strategy: {exc}",
                    "skipped_pairs": [],
                }

        if not strategies:
            return {"ok": False, "error": "No valid strategies provided", "skipped_pairs": []}

        if not pairs:
            return {"ok": False, "error": "No pairs provided", "skipped_pairs": []}

        # Enforce minimum candle limit
        limit = max(limit, 500)

        # ── Timeout enforcement via threading.Timer ──────────────────
        timed_out = threading.Event()

        def _timeout_fn():
            timed_out.set()

        timer = threading.Timer(timeout_seconds, _timeout_fn)
        timer.start()

        all_trades: list[SimulatedTrade] = []
        skipped_pairs: list = []

        try:
            for pair in pairs:
                if timed_out.is_set():
                    raise BacktestTimeoutError("Backtest exceeded 30 seconds")

                # Fetch OHLCV ------------------------------------------------
                try:
                    df = self.em.fetch_ohlcv(pair, timeframe, limit)
                except Exception as exc:
                    log.warning("fetch_ohlcv failed for %s: %s", pair, exc)
                    skipped_pairs.append({"symbol": pair, "reason": f"Fetch error: {exc}"})
                    continue

                if df is None or len(df) < 100:
                    actual = len(df) if df is not None else 0
                    skipped_pairs.append({
                        "symbol": pair,
                        "reason": f"Insufficient data ({actual} candles)",
                    })
                    continue

                # Compute indicators -----------------------------------------
                try:
                    df = self.ind.compute(df)
                except Exception as exc:
                    log.warning("Indicator compute failed for %s: %s", pair, exc)
                    skipped_pairs.append({"symbol": pair, "reason": f"Indicator error: {exc}"})
                    continue

                if timed_out.is_set():
                    raise BacktestTimeoutError("Backtest exceeded 30 seconds")

                # Simulate each strategy -------------------------------------
                for strat in strategies:
                    try:
                        trades = self._simulate_pair(pair, df, strat)
                        all_trades.extend(trades)
                    except Exception as exc:
                        sid = getattr(strat, "strategy_id", "?")
                        log.warning("Simulation failed for %s/%s: %s", pair, sid, exc)

        finally:
            timer.cancel()

        # Aggregate results
        metrics = self._aggregate(all_trades)
        strategy_ids = [getattr(s, "strategy_id", str(s)) for s in strategies]

        result = {
            **metrics,
            "pairs": pairs,
            "strategies": strategy_ids,
            "timeframe": timeframe,
            "timestamp": datetime.utcnow().isoformat(),
        }

        # Persist to DB (best-effort) ----------------------------------------
        try:
            db = SessionLocal()
            try:
                record = BacktestResult(
                    pairs_json=json.dumps(pairs),
                    strategies_json=json.dumps(strategy_ids),
                    timeframe=timeframe,
                    limit_candles=limit,
                    total_trades=metrics["total_trades"],
                    win_rate=metrics["win_rate"],
                    total_pnl=metrics["total_pnl"],
                    max_drawdown=metrics["max_drawdown"],
                    sharpe_ratio=metrics["sharpe_ratio"],
                    skipped_pairs_json=json.dumps(
                        [s["symbol"] if isinstance(s, dict) else s for s in skipped_pairs]
                    ),
                    created_at=datetime.utcnow(),
                )
                db.add(record)
                db.commit()
            finally:
                db.close()
        except Exception as exc:
            log.warning("Failed to persist BacktestResult: %s", exc)

        return {
            "ok": True,
            "result": result,
            "skipped_pairs": skipped_pairs,
        }

    # ------------------------------------------------------------------
    # Core simulation
    # ------------------------------------------------------------------

    def _simulate_pair(
        self,
        symbol: str,
        df: pd.DataFrame,
        strategy,
    ) -> list:
        """Simulate trades on a single pair using vectorbt for accurate metrics.

        Iterates candle-by-candle to avoid look-ahead bias, generating
        entry/exit signal arrays, then delegates to vectorbt or the manual
        fallback simulator.

        Args:
            symbol: Trading pair name.
            df: OHLCV + indicator DataFrame (already computed).
            strategy: Instantiated StrategyBase implementation.

        Returns:
            List of SimulatedTrade objects (may be empty).
        """
        if len(df) < 55:
            return []

        strategy_id = getattr(strategy, "strategy_id", getattr(strategy, "name", "unknown"))

        # Step 1: Generate signal arrays (no look-ahead bias) ---------------
        entries = np.zeros(len(df), dtype=bool)
        exits = np.zeros(len(df), dtype=bool)

        for i in range(55, len(df)):
            df_slice = df.iloc[: i + 1]
            sig = strategy.signal(df_slice)
            # Support both SignalResult objects and plain strings
            direction = sig.direction.value if hasattr(sig, "direction") else str(sig)
            if direction == "BUY":
                entries[i] = True
            elif direction == "SELL":
                exits[i] = True

        if not entries.any():
            return []

        # Step 2: Calculate SL/TP percentages from RiskManager -------------
        atr_col = "atr"
        if atr_col in df.columns:
            atr_median = df[atr_col].dropna().median()
        else:
            atr_median = None

        if atr_median is None or pd.isna(atr_median) or atr_median <= 0:
            atr_median = df["close"].median() * 0.002

        price_median = df["close"].median()
        if price_median <= 0:
            return []

        sl_price = self.rm.calc_stop_loss(price_median, atr_median, "buy")
        tp_price = self.rm.calc_take_profit(price_median, sl_price, "buy")

        sl_pct = abs(price_median - sl_price) / price_median  # fractional
        tp_pct = abs(tp_price - price_median) / price_median  # fractional

        # Guard against degenerate values
        sl_pct = max(sl_pct, 1e-4)
        tp_pct = max(tp_pct, 1e-4)

        # Step 3: Run simulation --------------------------------------------
        if VBT_AVAILABLE:
            return self._run_vbt_simulation(symbol, df, strategy_id, entries, exits, sl_pct, tp_pct)
        return self._run_manual_simulation(symbol, df, strategy_id, entries, exits, sl_pct, tp_pct)

    # ------------------------------------------------------------------
    # vectorbt simulation
    # ------------------------------------------------------------------

    def _run_vbt_simulation(
        self,
        symbol: str,
        df: pd.DataFrame,
        strategy_id: str,
        entries: np.ndarray,
        exits: np.ndarray,
        sl_pct: float,
        tp_pct: float,
    ) -> list:
        """Run backtest using vectorbt Portfolio.from_signals().

        Falls back to the manual simulator on any vectorbt error.
        """
        try:
            close = df["close"].reset_index(drop=True)

            portfolio = vbt.Portfolio.from_signals(
                close=close,
                entries=pd.Series(entries, index=close.index),
                exits=pd.Series(exits, index=close.index),
                sl_stop=sl_pct,
                tp_stop=tp_pct,
                init_cash=10_000.0,
                fees=0.001,   # 0.1 % maker/taker fee
                freq="1T",
            )

            trades: list[SimulatedTrade] = []
            try:
                trade_records = portfolio.trades.records_readable
                if trade_records is not None and len(trade_records) > 0:
                    for _, row in trade_records.iterrows():
                        entry_idx = int(row.get("Entry Index", row.get("Entry Bar", row.get("entry_idx", 0))))
                        exit_idx  = int(row.get("Exit Index",  row.get("Exit Bar",  row.get("exit_idx",  len(df) - 1))))
                        entry_price = float(
                            row.get("Avg Entry Price", row.get("Entry Price", row.get("entry_price",
                                df["close"].iloc[min(entry_idx, len(df) - 1)])))
                        )
                        exit_price = float(
                            row.get("Avg Exit Price", row.get("Exit Price", row.get("exit_price",
                                df["close"].iloc[min(exit_idx, len(df) - 1)])))
                        )
                        pnl_val = float(row.get("PnL", row.get("pnl", 0.0)))

                        # Infer exit reason from return magnitude
                        ret = float(row.get("Return", 0.0))
                        if ret >= tp_pct * 0.9:
                            exit_reason = "tp"
                        elif ret <= -sl_pct * 0.9:
                            exit_reason = "sl"
                        else:
                            # Also check the Exit Type column when present
                            exit_type_raw = str(row.get("Exit Type", "")).lower()
                            if "sl" in exit_type_raw or "stop" in exit_type_raw:
                                exit_reason = "sl"
                            elif "tp" in exit_type_raw or "target" in exit_type_raw:
                                exit_reason = "tp"
                            else:
                                exit_reason = "end_of_data"

                        pnl_pct = (
                            (exit_price - entry_price) / entry_price * 100
                            if entry_price > 0
                            else 0.0
                        )

                        trades.append(
                            SimulatedTrade(
                                symbol=symbol,
                                strategy_id=strategy_id,
                                side="buy",
                                entry_price=entry_price,
                                exit_price=exit_price,
                                entry_candle=entry_idx,
                                exit_candle=exit_idx,
                                pnl=pnl_val,
                                pnl_pct=pnl_pct,
                                exit_reason=exit_reason,
                            )
                        )
            except Exception as exc:
                log.warning("Failed to parse vbt trade records for %s: %s", symbol, exc)

            log.info(
                "[%s][%s] vbt simulation: %d trades (sl=%.4f tp=%.4f)",
                symbol, strategy_id, len(trades), sl_pct, tp_pct,
            )
            return trades

        except Exception as exc:
            log.warning(
                "vectorbt simulation failed for %s: %s — falling back to manual", symbol, exc
            )
            return self._run_manual_simulation(symbol, df, strategy_id, entries, exits, sl_pct, tp_pct)

    # ------------------------------------------------------------------
    # Manual fallback simulation
    # ------------------------------------------------------------------

    def _run_manual_simulation(
        self,
        symbol: str,
        df: pd.DataFrame,
        strategy_id: str,
        entries: np.ndarray,
        exits: np.ndarray,
        sl_pct: float,
        tp_pct: float,
    ) -> list:
        """Manual candle-by-candle simulation fallback when vectorbt is unavailable."""
        trades: list[SimulatedTrade] = []
        in_position = False
        entry_price = 0.0
        entry_idx = 0
        sl_price = 0.0
        tp_price = 0.0

        for i in range(len(df)):
            close = float(df["close"].iloc[i])
            high  = float(df["high"].iloc[i])  if "high"  in df.columns else close
            low   = float(df["low"].iloc[i])   if "low"   in df.columns else close

            if not in_position and entries[i]:
                in_position = True
                entry_price = close
                entry_idx   = i
                sl_price    = entry_price * (1 - sl_pct)
                tp_price    = entry_price * (1 + tp_pct)

            elif in_position:
                exit_price  = None
                exit_reason = None

                if low <= sl_price:
                    exit_price  = sl_price
                    exit_reason = "sl"
                elif high >= tp_price:
                    exit_price  = tp_price
                    exit_reason = "tp"
                elif exits[i]:
                    exit_price  = close
                    exit_reason = "end_of_data"
                elif i == len(df) - 1:
                    exit_price  = close
                    exit_reason = "end_of_data"

                if exit_price is not None:
                    pnl     = exit_price - entry_price
                    pnl_pct = pnl / entry_price * 100
                    trades.append(
                        SimulatedTrade(
                            symbol=symbol,
                            strategy_id=strategy_id,
                            side="buy",
                            entry_price=entry_price,
                            exit_price=exit_price,
                            entry_candle=entry_idx,
                            exit_candle=i,
                            pnl=pnl,
                            pnl_pct=pnl_pct,
                            exit_reason=exit_reason,
                        )
                    )
                    in_position = False

        log.info(
            "[%s][%s] manual simulation: %d trades (sl=%.4f tp=%.4f)",
            symbol, strategy_id, len(trades), sl_pct, tp_pct,
        )
        return trades

    # ------------------------------------------------------------------
    # Aggregation
    # ------------------------------------------------------------------

    def _aggregate(self, trades: list) -> dict:
        """Aggregate SimulatedTrade list into summary metrics.

        All ranges are clamped: win_rate in [0, 100], max_drawdown in [0, 100].
        """
        total = len(trades)
        if total == 0:
            return {
                "total_trades": 0,
                "win_rate": 0.0,
                "total_pnl": 0.0,
                "max_drawdown": 0.0,
                "sharpe_ratio": 0.0,
            }

        pnls = [t.pnl for t in trades]
        wins = sum(1 for p in pnls if p > 0)
        win_rate = max(0.0, min(100.0, wins / total * 100))

        total_pnl = sum(pnls)

        # Max drawdown: peak-to-trough of running equity curve
        equity    = np.cumsum(pnls)
        peak      = np.maximum.accumulate(equity)
        with np.errstate(divide="ignore", invalid="ignore"):
            drawdowns = np.where(peak > 0, (peak - equity) / peak * 100, 0.0)
        max_dd = float(max(0.0, min(100.0, float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0)))

        # Sharpe ratio: annualised (sqrt(252) factor, per-trade returns)
        pnl_arr = np.array(pnls, dtype=float)
        std      = np.std(pnl_arr)
        mean     = np.mean(pnl_arr)
        sharpe   = float((mean / std) * np.sqrt(252)) if std > 0 else 0.0

        return {
            "total_trades": total,
            "win_rate":     round(win_rate, 2),
            "total_pnl":    round(total_pnl, 4),
            "max_drawdown": round(max_dd, 2),
            "sharpe_ratio": round(sharpe, 4),
        }
