"""Main scalping bot engine."""

import threading, time, logging, json
from datetime import datetime
import pandas as pd
from scalpx.exchange import ExchangeManager
from scalpx.indicators import IndicatorEngine
from scalpx.strategies import build_strategy, StrategyBase
from scalpx.risk import RiskManager
from scalpx.allocator import ProfitAllocator
from scalpx.telegram import TelegramNotifier
from scalpx.database import SessionLocal
from scalpx.models import Trade, Position, CoinAllocation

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
        self.state = {
            "running": False,
            "connected": False,
            "exchange_id": "binance",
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
        self._emit_state()

    def _scan_pair(self, symbol):
        df = self.em.fetch_ohlcv(symbol, self.state.get("trading_timeframe", "1m"), 200)
        if df is None or len(df) < 55:
            return
        df = self.ind.compute(df)
        for strat in self.strategies:
            sig = strat.signal(df)
            # Handle both SignalResult objects and plain strings
            direction = sig.direction.value if hasattr(sig, 'direction') else str(sig)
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
            order = (
                self.em.market_buy(symbol, size)
                if side == "buy"
                else self.em.market_sell(symbol, size)
            )
        except Exception as e:
            log.error("Order failed %s %s: %s", side, symbol, e)
            self._emit("bot_error", {"message": f"Order failed {side} {symbol}: {str(e)}"})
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
            "opened_at": datetime.utcnow().isoformat(),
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

    def _close_position(self, pos, side):
        try:
            self.em.close_position(pos["symbol"], side, pos["size"])
        except Exception as e:
            log.error("Close failed %s: %s", pos["symbol"], e)
            return
        pnl = pos["unrealized_pnl"]
        trade = {
            **pos,
            "pnl": round(pnl, 4),
            "closed_at": datetime.utcnow().isoformat(),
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
                "time": datetime.utcnow().strftime("%H:%M:%S"),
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
                dbt.closed_at = datetime.utcnow()
                db.commit()
            db.query(Position).filter_by(trade_id=pos.get("db_trade_id")).delete()
            db.commit()
        finally:
            db.close()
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
            else:
                pos["unrealized_pnl"] = round(
                    (pos["entry_price"] - price) * pos["size"], 4
                )
            pos["stop_loss"] = round(self.rm.update_trailing_stop(pos, price), 8)
            hit_sl = (pos["side"] == "buy" and price <= pos["stop_loss"]) or (
                pos["side"] == "sell" and price >= pos["stop_loss"]
            )
            hit_tp = (pos["side"] == "buy" and price >= pos["take_profit"]) or (
                pos["side"] == "sell" and price <= pos["take_profit"]
            )
            if hit_sl or hit_tp:
                to_close.append(pos)
        for pos in to_close:
            self._close_position(pos, "sell" if pos["side"] == "buy" else "buy")

    def _save_allocations(self, allocs):
        db = SessionLocal()
        try:
            today = datetime.utcnow().date()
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
