"""Main scalping bot engine."""

import threading, time, logging, json
from datetime import datetime, timezone
import pandas as pd
from scalpx.exchange import ExchangeManager
from scalpx.indicators import IndicatorEngine
from scalpx.strategies import build_strategy, StrategyBase
from scalpx.risk import RiskManager
from scalpx.allocator import ProfitAllocator
from scalpx.telegram import TelegramNotifier
from scalpx.database import SessionLocal
from scalpx.models import Trade, Position, CoinAllocation, TradeLog

log = logging.getLogger("scalpx.bot")


def _build_entry_info(df, side, strat_name):
    """Extract indicator snapshot + human-readable entry reason."""
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last

    def _v(col):
        if col in df.columns:
            v = last[col]
            if not pd.isna(v):
                return round(float(v), 6)
        return None

    def _cross(a, b):
        if a in df.columns and b in df.columns:
            return float(last[a]) > float(last[b]) and float(prev[a]) <= float(prev[b])
        return False

    rsi = _v("rsi")
    macd_hist = _v("macd_hist")
    adx = _v("adx")
    ema_9 = _v("ema_9")
    ema_21 = _v("ema_21")
    ema_50 = _v("ema_50")
    atr = _v("atr")
    stoch_k = _v("stoch_k")
    close = _v("close")

    reasons = []
    if rsi is not None:
        if rsi < 30:
            reasons.append(f"RSI oversold ({rsi:.1f})")
        elif rsi > 70:
            reasons.append(f"RSI overbought ({rsi:.1f})")
    if macd_hist is not None:
        if (side == "buy" and macd_hist > 0) or (side == "sell" and macd_hist < 0):
            reasons.append(
                f"MACD {'bullish' if side == 'buy' else 'bearish'} ({macd_hist:.4f})"
            )
    if _cross("macd", "macd_signal"):
        reasons.append("MACD golden cross")
    if _cross("macd_signal", "macd"):
        reasons.append("MACD death cross")
    if ema_9 and ema_21 and close:
        if side == "buy" and close > ema_9 > ema_21:
            reasons.append("Price > EMA9 > EMA21")
        elif side == "sell" and close < ema_9 < ema_21:
            reasons.append("Price < EMA9 < EMA21")
    if adx and adx > 25:
        reasons.append(f"ADX trend ({adx:.1f})")
    if stoch_k is not None:
        if stoch_k < 20:
            reasons.append(f"Stoch oversold ({stoch_k:.1f})")
        elif stoch_k > 80:
            reasons.append(f"Stoch overbought ({stoch_k:.1f})")

    reason_str = f"{strat_name}: " + ", ".join(reasons) if reasons else strat_name

    return {
        "strategy": strat_name,
        "rsi": rsi,
        "macd_hist": macd_hist,
        "adx": adx,
        "ema_9": ema_9,
        "ema_21": ema_21,
        "ema_50": ema_50,
        "atr": atr,
        "stoch_k": stoch_k,
        "close": close,
        "side": side,
        "reason": reason_str,
    }


class ScalpingBot:
    def __init__(self, emit_fn=None):
        self.em = None
        self.rm = None
        self.pa = None
        self.ind = IndicatorEngine()
        self.tg = TelegramNotifier()
        self.strategies = []
        self._running = False
        self._thread = None
        self._emit = emit_fn or (lambda *a: None)
        self._tick_count = 0
        self.state = {
            "running": False,
            "connected": False,
            "exchange_id": "bybit",
            "sandbox": True,
            "trading_mode": "spot",
            "account_mode": "percentage",
            "daily_target_pct": 2.0,
            "balance": 0.0,
            "initial_balance": 0.0,
            "peak_balance": 0.0,
            "daily_pnl": 0.0,
            "total_pnl": 0.0,
            "trades_today": 0,
            "wins": 0,
            "losses": 0,
            "open_positions": [],
            "trade_history": [],
            "selected_pairs": [],
            "pnl_history": [],
            "coin_allocations": [],
            "suspended": False,
            "trading_timeframe": "1m",
        }

    def connect(
        self, exchange_id, api_key, api_secret, sandbox=True, trading_mode="spot"
    ):
        self.em = ExchangeManager(
            exchange_id, api_key, api_secret, sandbox, trading_mode
        )
        self.em.load_markets()
        bal = self.em.fetch_balance()
        self.state.update(
            {
                "balance": bal["free"],
                "initial_balance": bal["free"],
                "peak_balance": bal["free"],
                "connected": True,
                "exchange_id": exchange_id,
                "sandbox": sandbox,
                "trading_mode": trading_mode,
            }
        )
        self.pa = ProfitAllocator(self.em)
        log.info("Connected \u00b7 balance = %.2f USDT", bal["free"])

    def configure(self, strategies_cfg, risk_cfg):
        self.rm = RiskManager(risk_cfg)
        self.strategies = [
            build_strategy(s) for s in strategies_cfg if s.get("enabled")
        ]
        log.info("Configured \u00b7 %d strategies active", len(self.strategies))

    def start(self):
        if self._running:
            return
        if not self.em:
            raise RuntimeError("Not connected to exchange")
        self._running = True
        self.state["running"] = True
        self.state.update(
            {
                "daily_pnl": 0,
                "trades_today": 0,
                "wins": 0,
                "losses": 0,
                "pnl_history": [],
            }
        )
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        log.info("Bot started")

    def stop(self):
        self._running = False
        self.state["running"] = False
        log.info("Bot stopped")

    def suspend(self):
        self.state["suspended"] = True
        log.info("Bot suspended — monitoring open positions")
        self._emit("state_update", {"suspended": True, "running": self._running})

    def resume(self):
        self.state["suspended"] = False
        log.info("Bot resumed — scanning for entries")
        self._emit("state_update", {"suspended": False, "running": self._running})

    def _loop(self):
        while self._running:
            try:
                self._tick()
            except Exception as e:
                log.error("Tick error: %s", e, exc_info=True)
                self._emit("bot_error", {"message": str(e)})
            time.sleep(5)

    def _tick(self):
        bal = self.em.fetch_balance()
        self.state["balance"] = bal["free"]
        self.state["peak_balance"] = max(self.state["peak_balance"], bal["free"])
        self._manage_positions()
        if not self.state["selected_pairs"]:
            pairs = self.pa.scan()
            self.state["selected_pairs"] = [p["symbol"] for p in pairs[:5]]
            allocs = self.pa.allocate(
                self.state["daily_target_pct"], self.state["balance"], pairs
            )
            self.state["coin_allocations"] = allocs
            self._save_allocations(allocs)
        if not self.state.get("suspended", False) and self.rm.can_open(self.state):
            for sym in list(self.state["selected_pairs"]):
                if not self._running:
                    break
                try:
                    self._scan_pair(sym)
                except Exception as e:
                    log.error("Scan %s: %s", sym, e)
        self._tick_count += 1
        if self._tick_count % 3 == 0:
            self._emit_indicators()
        self._emit_state()

    def _emit_indicators(self):
        """Broadcast live indicator values for selected pairs via SocketIO."""
        timeframe = self.state.get("trading_timeframe", "1m")
        ind_keys = [
            "ema_21",
            "ema_55",
            "rsi",
            "rsi_7",
            "macd",
            "macd_signal",
            "macd_hist",
            "bb_upper",
            "bb_middle",
            "bb_lower",
            "bb_pctb",
            "atr",
            "stoch_k",
            "stoch_d",
            "adx",
            "vol_ratio",
            "supertrend_10_3.0",
            "supertrend_direction_10_3.0",
        ]
        for sym in list(self.state.get("selected_pairs", [])):
            try:
                df = self.em.fetch_ohlcv(sym, timeframe, 200)
                if df is None or len(df) < 55:
                    continue
                df = self.ind.compute(df)
                last = df.iloc[-1]
                indicators = {"close": round(float(last["close"]), 6)}
                for key in ind_keys:
                    if key in df.columns:
                        val = last[key]
                        indicators[key] = (
                            round(float(val), 6) if not pd.isna(val) else None
                        )
                self._emit(
                    "indicator_update", {"symbol": sym, "indicators": indicators}
                )
            except Exception as e:
                log.error("Indicator emit %s: %s", sym, e)

    def _log_trade_event(
        self,
        trade_id,
        event_type,
        symbol,
        side,
        price,
        size=None,
        pnl=None,
        pnl_pct=None,
        strategy=None,
        indicator_snapshot=None,
        metadata=None,
    ):
        """Persist an event-by-event trade log entry with full indicator snapshot."""
        db = SessionLocal()
        try:
            db.add(
                TradeLog(
                    trade_id=trade_id,
                    event_type=event_type,
                    symbol=symbol,
                    side=side,
                    price=price,
                    size=size,
                    pnl=round(pnl, 4) if pnl is not None else None,
                    pnl_pct=round(pnl_pct, 4) if pnl_pct is not None else None,
                    strategy=strategy,
                    indicator_snapshot_json=json.dumps(indicator_snapshot)
                    if indicator_snapshot
                    else None,
                    metadata_json=json.dumps(metadata) if metadata else None,
                )
            )
            db.commit()
        except Exception as e:
            log.error("TradeLog write failed: %s", e)
        finally:
            db.close()

    _HIGHER_TF = {
        "1m": "5m",
        "3m": "15m",
        "5m": "15m",
        "15m": "1h",
        "30m": "4h",
        "1h": "4h",
        "4h": "1d",
        "1d": "1w",
    }

    def _get_higher_tf_trend(self, symbol):
        tf = self._HIGHER_TF.get(self.state.get("trading_timeframe", "1m"), "1h")
        try:
            df = self.em.fetch_ohlcv(symbol, tf, 100)
            if df is None or len(df) < 55:
                return None
            df = self.ind.compute(df)
            ema21 = float(df["ema_21"].iloc[-1])
            ema55 = float(df["ema_55"].iloc[-1])
            if pd.isna(ema21) or pd.isna(ema55):
                return None
            if ema21 > ema55 * 1.001:
                return "BUY"
            elif ema55 > ema21 * 1.001:
                return "SELL"
            return "HOLD"
        except Exception as e:
            log.error("Higher TF trend %s: %s", symbol, e)
            return None

    def _scan_pair(self, symbol):
        df = self.em.fetch_ohlcv(symbol, self.state.get("trading_timeframe", "1m"), 200)
        if df is None or len(df) < 55:
            return
        df = self.ind.compute(df)
        higher_tf_trend = self._get_higher_tf_trend(symbol)
        for strat in self.strategies:
            sig = strat.signal(df, pair=symbol, higher_tf_trend=higher_tf_trend)
            # Handle both SignalResult objects and plain strings
            direction = sig.direction.value if hasattr(sig, "direction") else str(sig)
            if direction == "BUY":
                self._open_position(symbol, "buy", df, strat.name)
            elif direction == "SELL":
                opened = [
                    p
                    for p in self.state["open_positions"]
                    if p["symbol"] == symbol and p["side"] == "buy"
                ]
                if opened:
                    self._close_position(opened[0], "sell")
                elif self.state["trading_mode"] == "futures":
                    self._open_position(symbol, "sell", df, strat.name)

    def _open_position(self, symbol, side, df, strat_name):
        price = float(df["close"].iloc[-1])
        atr = (
            float(df["atr"].iloc[-1])
            if not pd.isna(df["atr"].iloc[-1])
            else price * 0.003
        )
        sl = self.rm.calc_stop_loss(price, atr, side)
        tp = self.rm.calc_take_profit(price, sl, side)
        size = self.rm.position_size(self.state["balance"], price, sl)
        if size <= 0:
            return
        try:
            size = float(self.em.exchange.amount_to_precision(symbol, size))
        except:
            size = round(size, 6)
        if size <= 0:
            return
        try:
            market = self.em.exchange.markets.get(symbol, {})
            limits = market.get("limits", {})
            amount_limits = limits.get("amount", {})
            max_amount = amount_limits.get("max")
            min_amount = amount_limits.get("min")
            if max_amount is not None and size > max_amount:
                log.warning(
                    "Size %.6f exceeds max %.6f for %s — capping",
                    size,
                    max_amount,
                    symbol,
                )
                size = float(self.em.exchange.amount_to_precision(symbol, max_amount))
            if min_amount is not None and size < min_amount:
                log.warning(
                    "Size %.6f below min %.6f for %s — skipping",
                    size,
                    min_amount,
                    symbol,
                )
                return
        except Exception as e:
            log.error("Limits check failed for %s: %s", symbol, e)
        if size <= 0:
            return
        try:
            order = (
                self.em.market_buy(symbol, size)
                if side == "buy"
                else self.em.market_sell(symbol, size)
            )
        except Exception as e:
            log.error("Order failed %s %s: %s", side, symbol, e)
            self._emit(
                "bot_error", {"message": f"Order failed {side} {symbol}: {str(e)}"}
            )
            return

        entry_info = _build_entry_info(df, side, strat_name)
        entry_info_json_str = json.dumps(entry_info)

        db = SessionLocal()
        try:
            trade = Trade(
                exchange=self.state["exchange_id"],
                symbol=symbol,
                side=side,
                entry_price=price,
                size=size,
                stop_loss=round(sl, 8),
                take_profit=round(tp, 8),
                strategy=strat_name,
                trading_mode=self.state["trading_mode"],
                status="open",
                order_id=order.get("id", ""),
                entry_info_json=entry_info_json_str,
            )
            db.add(trade)
            db.commit()
            db.refresh(trade)
            db.add(
                Position(
                    trade_id=trade.id,
                    exchange=self.state["exchange_id"],
                    symbol=symbol,
                    side=side,
                    entry_price=price,
                    size=size,
                    stop_loss=round(sl, 8),
                    take_profit=round(tp, 8),
                    strategy=strat_name,
                    highest_price=price if side == "buy" else None,
                    lowest_price=price if side == "sell" else None,
                    entry_info_json=entry_info_json_str,
                )
            )
            db.commit()
        finally:
            db.close()

        self._log_trade_event(
            trade_id=trade.id,
            event_type="open",
            symbol=symbol,
            side=side,
            price=price,
            size=size,
            strategy=strat_name,
            indicator_snapshot=entry_info,
            metadata={
                "stop_loss": sl,
                "take_profit": tp,
                "order_id": order.get("id", ""),
            },
        )

        pos = {
            "id": order.get("id", str(time.time())),
            "db_trade_id": trade.id,
            "symbol": symbol,
            "side": side,
            "entry_price": price,
            "size": size,
            "stop_loss": round(sl, 8),
            "take_profit": round(tp, 8),
            "strategy": strat_name,
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "unrealized_pnl": 0.0,
            "entry_info": entry_info,
        }
        self.state["open_positions"].append(pos)
        self._emit("trade_opened", pos)
        log.info(
            "OPEN %s %s @ %.6f SL=%.6f TP=%.6f [%s]",
            side.upper(),
            symbol,
            price,
            sl,
            tp,
            entry_info["reason"],
        )

        try:
            self.tg.notify_trade_opened(pos)
        except Exception as e:
            log.error("Telegram notify failed: %s", e)

    def _close_position(self, pos, side, reason="signal"):
        try:
            self.em.close_position(pos["symbol"], side, pos["size"])
        except Exception as e:
            log.error("Close failed %s: %s", pos["symbol"], e)
            return
        pnl = pos["unrealized_pnl"]
        trade = {
            **pos,
            "pnl": round(pnl, 4),
            "closed_at": datetime.now(timezone.utc).isoformat(),
        }
        self.state["trade_history"].append(trade)
        self.state["daily_pnl"] += pnl
        self.state["total_pnl"] += pnl
        self.state["trades_today"] += 1
        if pnl >= 0:
            self.state["wins"] += 1
        else:
            self.state["losses"] += 1
        self.state["pnl_history"].append(
            {
                "time": datetime.now(timezone.utc).strftime("%H:%M:%S"),
                "cum_pnl": round(self.state["daily_pnl"], 2),
            }
        )
        db = SessionLocal()
        try:
            dbt = db.query(Trade).filter_by(id=pos.get("db_trade_id")).first()
            if dbt:
                dbt.exit_price = pos["entry_price"] + (
                    pnl / pos["size"] if pos["size"] else 0
                )
                dbt.pnl = round(pnl, 4)
                dbt.status = "closed"
                dbt.closed_at = datetime.now(timezone.utc)
                db.commit()
            db.query(Position).filter_by(trade_id=pos.get("db_trade_id")).delete()
            db.commit()
        finally:
            db.close()

        pnl_pct = (
            (pnl / (pos["entry_price"] * pos["size"]) * 100)
            if pos["size"] and pos["entry_price"]
            else 0.0
        )
        self._log_trade_event(
            trade_id=pos.get("db_trade_id"),
            event_type="close",
            symbol=pos["symbol"],
            side=pos["side"],
            price=pos["entry_price"] + (pnl / pos["size"] if pos["size"] else 0),
            size=pos["size"],
            pnl=pnl,
            pnl_pct=pnl_pct,
            strategy=pos.get("strategy"),
            indicator_snapshot=pos.get("entry_info"),
            metadata={
                "exit_reason": reason,
                "stop_loss": pos["stop_loss"],
                "take_profit": pos["take_profit"],
            },
        )
        self.state["open_positions"].remove(pos)
        self._emit("trade_closed", trade)

        try:
            self.tg.notify_trade_closed(trade)
        except Exception as e:
            log.error("Telegram notify failed: %s", e)

    def _manage_positions(self):
        to_close = []
        for pos in self.state["open_positions"]:
            try:
                t = self.em.fetch_ticker(pos["symbol"])
                price = float(t["last"])
            except:
                continue
            if pos["side"] == "buy":
                pos["unrealized_pnl"] = round(
                    (price - pos["entry_price"]) * pos["size"], 4
                )
                pos["highest_price"] = max(
                    pos.get("highest_price", pos["entry_price"]), price
                )
                pos["lowest_price"] = min(
                    pos.get("lowest_price", pos["entry_price"]), price
                )
            else:
                pos["unrealized_pnl"] = round(
                    (pos["entry_price"] - price) * pos["size"], 4
                )
                pos["highest_price"] = max(
                    pos.get("highest_price", pos["entry_price"]), price
                )
                pos["lowest_price"] = min(
                    pos.get("lowest_price", pos["entry_price"]), price
                )
            pos["stop_loss"] = round(self.rm.update_trailing_stop(pos, price), 8)
            db_id = pos.get("db_trade_id")
            if db_id:
                try:
                    db = SessionLocal()
                    db.query(Position).filter_by(trade_id=db_id).update(
                        {
                            "highest_price": pos["highest_price"],
                            "lowest_price": pos["lowest_price"],
                        }
                    )
                    db.commit()
                except Exception as e:
                    log.error("Failed to persist price extremes: %s", e)
                finally:
                    db.close()
            hit_sl = (pos["side"] == "buy" and price <= pos["stop_loss"]) or (
                pos["side"] == "sell" and price >= pos["stop_loss"]
            )
            hit_tp = (pos["side"] == "buy" and price >= pos["take_profit"]) or (
                pos["side"] == "sell" and price <= pos["take_profit"]
            )
            if hit_sl or hit_tp:
                reason = "stop_loss" if hit_sl else "take_profit"
                to_close.append((pos, reason))
        for pos, reason in to_close:
            self._close_position(pos, "sell" if pos["side"] == "buy" else "buy", reason)

    def _save_allocations(self, allocs):
        db = SessionLocal()
        try:
            today = datetime.now(timezone.utc).date()
            for a in allocs:
                db.add(
                    CoinAllocation(
                        date=today,
                        symbol=a["symbol"],
                        score=a["score"],
                        weight=a["weight"],
                        target_amount=a["target_amount"],
                        target_pct=a["target_pct"],
                        volatility=a.get("volatility", 0),
                        volume=a.get("volume", 0),
                        spread=a.get("spread", 0),
                    )
                )
            db.commit()
        finally:
            db.close()

    def _emit_state(self):
        total = self.state["wins"] + self.state["losses"]
        self._emit(
            "state_update",
            {
                "running": self.state["running"],
                "balance": round(self.state["balance"], 2),
                "daily_pnl": round(self.state["daily_pnl"], 2),
                "total_pnl": round(self.state["total_pnl"], 2),
                "trades_today": self.state["trades_today"],
                "win_rate": round(self.state["wins"] / total * 100, 1) if total else 0,
                "open_positions": self.state["open_positions"],
                "pnl_history": self.state["pnl_history"][-60:],
                "coin_allocations": self.state["coin_allocations"],
                "selected_pairs": self.state["selected_pairs"],
                "suspended": self.state.get("suspended", False),
                "trading_timeframe": self.state.get("trading_timeframe", "1m"),
            },
        )
