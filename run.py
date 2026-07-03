"""SCALPX v2.0 — Entry point. Run: python run.py"""

import os, time, logging, json
from copy import deepcopy
from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO, emit
from config import FLASK_SECRET, DEFAULT_RISK, DEFAULT_STRATEGIES, EXCHANGES
from scalpx.database import init_db, SessionLocal
from scalpx.models import Trade, TradeLog, RiskConfig, Strategy, DailyPnl, BotState
from scalpx.indicators import IndicatorEngine
from scalpx.bot import ScalpingBot
from scalpx.exchange import validate_exchange_keys
from scalpx.telegram import TelegramNotifier
from scalpx.backtest import BacktestEngine, BacktestTimeoutError
from scalpx.risk import RiskManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [SCALPX] %(levelname)s %(name)s: %(message)s",
)

app = Flask(__name__)
app.config["SECRET_KEY"] = FLASK_SECRET
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="eventlet",
    ping_timeout=5,
    ping_interval=10,
)
init_db()


def _seed():
    db = SessionLocal()
    try:
        if db.query(RiskConfig).count() == 0:
            db.add(RiskConfig(**DEFAULT_RISK, is_active=True))
            db.commit()
        if db.query(Strategy).count() == 0:
            for s in DEFAULT_STRATEGIES:
                db.add(Strategy.from_dict(s))
            db.commit()
    finally:
        db.close()


_seed()


def _save_settings(d):
    db = SessionLocal()
    try:
        bs = db.query(BotState).filter_by(key="settings").first()
        if not bs:
            bs = BotState(key="settings", value_json="{}")
            db.add(bs)
        bs.value_json = json.dumps(d)
        db.commit()
    finally:
        db.close()


def _load_settings():
    db = SessionLocal()
    try:
        bs = db.query(BotState).filter_by(key="settings").first()
        if bs and bs.value_json:
            return json.loads(bs.value_json)
    except Exception:
        pass
    finally:
        db.close()
    return {}


def _emit(e, d):
    try:
        socketio.emit(e, d)
    except:
        pass


bot = ScalpingBot(emit_fn=_emit)


def _apply_saved_settings():
    saved = _load_settings()
    if saved:
        bot.state["exchange_id"] = saved.get("exchange", bot.state["exchange_id"])
        bot.state["sandbox"] = saved.get("sandbox", bot.state["sandbox"])
        bot.state["trading_mode"] = saved.get("trading_mode", bot.state["trading_mode"])
        bot.state["daily_target_pct"] = saved.get(
            "daily_target_pct", bot.state["daily_target_pct"]
        )
        bot.state["account_mode"] = saved.get("account_mode", bot.state["account_mode"])
        bot.state["selected_pairs"] = saved.get(
            "selected_pairs", bot.state["selected_pairs"]
        )
        if saved.get("api_key") and saved.get("api_secret"):
            ex = saved.get("exchange", "bybit")
            EXCHANGES.setdefault(ex, {})["api_key"] = saved["api_key"]
            EXCHANGES[ex]["api_secret"] = saved["api_secret"]
        if saved.get("telegram_bot_token") and saved.get("telegram_chat_id"):
            bot.tg.configure(
                saved["telegram_bot_token"],
                saved["telegram_chat_id"],
                saved.get("telegram_enabled", False),
            )
        return saved
    return {}


_saved = _apply_saved_settings()
if _saved.get("api_key") and _saved.get("api_secret"):
    try:
        bot.connect(
            _saved["exchange"],
            _saved["api_key"],
            _saved["api_secret"],
            _saved.get("sandbox", False),
            _saved.get("trading_mode", "spot"),
        )
        logging.getLogger("scalpx.run").info(
            "Auto-connected to %s from saved settings", _saved["exchange"]
        )
    except Exception as e:
        logging.getLogger("scalpx.run").warning("Auto-connect failed: %s", e)


@app.route("/")
def index():
    return render_template("dashboard.html")


@app.route("/api/status")
def api_status():
    s = bot.state
    saved = _load_settings()
    return jsonify(
        {
            "running": s["running"],
            "connected": s["connected"],
            "exchange_id": s["exchange_id"],
            "sandbox": s["sandbox"],
            "api_key": saved.get("api_key"),
            "api_secrit": saved.get("api_secret"),
            "trading_mode": s["trading_mode"],
            "account_mode": s["account_mode"],
            "balance": round(s["balance"], 2),
            "daily_pnl": round(s["daily_pnl"], 2),
            "total_pnl": round(s["total_pnl"], 2),
            "trades_today": s["trades_today"],
            "wins": s["wins"],
            "losses": s["losses"],
            "open_positions": s["open_positions"],
            "trade_history": s["trade_history"][-100:],
            "daily_target_pct": s["daily_target_pct"],
            "coin_allocations": s["coin_allocations"],
            "pnl_history": s["pnl_history"],
            "strategies": _get_strategies(),
            "risk": _get_risk(),
            "selected_pairs": s["selected_pairs"],
            "saved_exchange": saved.get("exchange", ""),
            "saved_sandbox": saved.get("sandbox", False),
            "saved_trading_mode": saved.get("trading_mode", "spot"),
            "telegram_enabled": bot.tg.enabled if bot.tg else False,
            "telegram_chat_id": bot.tg.chat_id if bot.tg else "",
            "telegram_token_set": bool(bot.tg.bot_token) if bot.tg else False,
            "trading_timeframe": saved.get(
                "trading_timeframe", bot.state.get("trading_timeframe", "1m")
            ),
            "tcp_pairs": saved.get("tcp_pairs", []),
            "tcp_strategies": saved.get("tcp_strategies", []),
            "tcp_strategy_ids": saved.get("tcp_strategy_ids", []),
            "investment_amount": saved.get("investment_amount", 100),
            "suspended": bot.state.get("suspended", False),
        }
    )


@app.route("/api/indicators")
def api_indicators():
    return jsonify(IndicatorEngine.available())


@app.route("/api/connect", methods=["POST"])
def api_connect():
    d = request.get_json(force=True, silent=True) or {}
    try:
        bot.connect(
            d["exchange"],
            d["api_key"],
            d["api_secret"],
            d.get("sandbox", False),
            d.get("trading_mode", "spot"),
        )
        ex = d["exchange"]
        EXCHANGES.setdefault(ex, {})["api_key"] = d["api_key"]
        EXCHANGES[ex]["api_secret"] = d["api_secret"]
        _save_settings(
            {
                "exchange": ex,
                "api_key": d["api_key"],
                "api_secret": d["api_secret"],
                "sandbox": d.get("sandbox", False),
                "trading_mode": d.get("trading_mode", "spot"),
                "daily_target_pct": bot.state["daily_target_pct"],
                "account_mode": bot.state["account_mode"],
                "selected_pairs": bot.state["selected_pairs"],
            }
        )
        return jsonify({"ok": True, "balance": bot.state["balance"]})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/bot/start", methods=["POST"])
def api_bot_start():
    if not bot.state["connected"]:
        return jsonify({"ok": False, "error": "Not connected"}), 400
    d = request.get_json(force=True, silent=True) or {}
    try:
        # Apply optional overrides from the TCP panel
        timeframe = d.get("timeframe")
        pairs = d.get("pairs")
        strategy_ids = d.get("strategies")

        if timeframe:
            bot.state["trading_timeframe"] = timeframe
        if pairs:
            bot.state["selected_pairs"] = pairs

        # Build strategy list — use request strategies if provided, else DB
        if strategy_ids:
            all_strats = _get_strategies()
            strategies_cfg = [s for s in all_strats if s.get("id") in strategy_ids]
            if not strategies_cfg:
                strategies_cfg = _get_strategies()
        else:
            strategies_cfg = _get_strategies()

        bot.configure(strategies_cfg, _get_risk())
        bot.start()
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/bot/stop", methods=["POST"])
def api_bot_stop():
    bot.stop()
    return jsonify({"ok": True})


@app.route("/api/bot/suspend", methods=["POST"])
def api_bot_suspend():
    bot.suspend()
    return jsonify({"ok": True})


@app.route("/api/bot/resume", methods=["POST"])
def api_bot_resume():
    bot.resume()
    return jsonify({"ok": True})


@app.route("/api/strategies", methods=["POST"])
def api_strategies():
    d = request.get_json(force=True, silent=True) or {}
    action = d.get("action", "add")
    db = SessionLocal()
    try:
        if action == "replace":
            db.query(Strategy).delete()
            for s in d.get("strategies", []):
                db.add(Strategy.from_dict(s))
            db.commit()
        elif action == "add":
            s = d.get("strategy")
            if s:
                db.add(Strategy.from_dict(s))
                db.commit()
        elif action == "delete":
            strategy_id = d.get("id")
            if strategy_id:
                db.query(Strategy).filter(Strategy.id == strategy_id).delete()
                db.commit()
        else:
            return jsonify({"ok": False, "error": f"Unknown action: {action}"}), 400
    finally:
        db.close()
    return jsonify({"ok": True})


@app.route("/api/risk", methods=["POST"])
def api_risk():
    d = request.get_json(force=True, silent=True) or {}
    db = SessionLocal()
    try:
        rc = db.query(RiskConfig).filter_by(is_active=True).first()
        if rc:
            for k, v in d.items():
                if hasattr(rc, k):
                    setattr(rc, k, v)
            db.commit()
    finally:
        db.close()
    return jsonify({"ok": True})


@app.route("/api/settings", methods=["POST"])
def api_settings():
    d = request.get_json(force=True, silent=True) or {}
    bot.state["daily_target_pct"] = d.get(
        "daily_target_pct", bot.state["daily_target_pct"]
    )
    bot.state["account_mode"] = d.get("account_mode", bot.state["account_mode"])
    bot.state["selected_pairs"] = d.get("selected_pairs", bot.state["selected_pairs"])
    if "trading_timeframe" in d:
        bot.state["trading_timeframe"] = d["trading_timeframe"]
    _save_settings(
        {
            "exchange": d.get("exchange", bot.state["exchange_id"]),
            "api_key": d.get("api_key", ""),
            "api_secret": d.get("api_secret", ""),
            "sandbox": d.get("sandbox", bot.state["sandbox"]),
            "trading_mode": d.get("trading_mode", bot.state["trading_mode"]),
            "daily_target_pct": bot.state["daily_target_pct"],
            "account_mode": bot.state["account_mode"],
            "selected_pairs": bot.state["selected_pairs"],
            "trading_timeframe": bot.state.get("trading_timeframe", "1m"),
            "tcp_pairs": d.get("tcp_pairs", []),
            "tcp_strategies": d.get("tcp_strategies", []),
            "tcp_strategy_ids": d.get("tcp_strategy_ids", []),
            "investment_amount": d.get("investment_amount", 100),
        }
    )
    return jsonify({"ok": True})


@app.route("/api/settings/validate", methods=["POST"])
def api_settings_validate():
    d = request.get_json(force=True, silent=True) or {}
    result = validate_exchange_keys(
        d.get("exchange", "bybit"),
        d.get("api_key", ""),
        d.get("api_secret", ""),
        d.get("sandbox", False),
        d.get("trading_mode", "spot"),
    )
    return jsonify(result)


@app.route("/api/settings/telegram", methods=["GET", "POST"])
def api_settings_telegram():
    if request.method == "GET":
        return jsonify(
            {
                "ok": True,
                "enabled": bot.tg.enabled if bot.tg else False,
                "bot_token": bot.tg.bot_token if bot.tg else "",
                "chat_id": bot.tg.chat_id if bot.tg else "",
            }
        )
    d = request.get_json(force=True, silent=True) or {}
    token = d.get("bot_token", "").strip()
    chat_id = d.get("chat_id", "").strip()
    enabled = d.get("enabled", False)
    if bot.tg:
        bot.tg.configure(token, chat_id, enabled)
    _save_settings(
        {
            "exchange": bot.state["exchange_id"],
            "api_key": EXCHANGES.get(bot.state["exchange_id"], {}).get("api_key", ""),
            "api_secret": EXCHANGES.get(bot.state["exchange_id"], {}).get(
                "api_secret", ""
            ),
            "sandbox": bot.state["sandbox"],
            "trading_mode": bot.state["trading_mode"],
            "daily_target_pct": bot.state["daily_target_pct"],
            "account_mode": bot.state["account_mode"],
            "selected_pairs": bot.state["selected_pairs"],
            "telegram_bot_token": token,
            "telegram_chat_id": chat_id,
            "telegram_enabled": enabled,
        }
    )
    return jsonify({"ok": True})


@app.route("/api/telegram/test", methods=["POST"])
def api_telegram_test():
    if not bot.tg:
        return jsonify({"ok": False, "error": "Telegram notifier not initialized"})
    d = request.get_json(force=True, silent=True) or {}
    token = d.get("bot_token", "").strip()
    chat_id = d.get("chat_id", "").strip()
    if not token or not chat_id:
        return jsonify({"ok": False, "error": "Bot token and chat ID required"})
    test_notifier = TelegramNotifier()
    test_notifier.configure(token, chat_id, True)
    result = test_notifier.send(
        f"<b>SCALPX Test</b>\n\n"
        f"Connection successful!\n"
        f"Chat ID: <code>{chat_id}</code>\n"
        f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}"
    )
    return jsonify(result)


@app.route("/api/pairs/selected")
def api_pairs_selected():
    return jsonify({"ok": True, "selected_pairs": bot.state.get("selected_pairs", [])})


@app.route("/api/pairs")
def api_pairs():
    """Return available USDT trading pairs from the connected exchange."""
    if not bot.em:
        return jsonify({"ok": True, "pairs": []})
    try:
        markets = bot.em.load_markets()
        quote = "USDT"
        pairs = sorted(
            [
                s
                for s, m in markets.items()
                if m.get("quote") == quote and m.get("active", True)
            ]
        )
        return jsonify({"ok": True, "pairs": pairs})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/indicators/compute", methods=["POST"])
def api_indicators_compute():
    if not bot.em:
        return jsonify({"ok": False, "error": "Not connected to exchange"})
    d = request.get_json(force=True, silent=True) or {}
    symbol = d.get("symbol", "BTC/USDT")
    timeframe = d.get("timeframe", "15m")
    limit = d.get("limit", 200)
    try:
        df = bot.em.fetch_ohlcv(symbol, timeframe, limit)
        if df is None or len(df) < 55:
            return jsonify(
                {
                    "ok": False,
                    "error": f"Insufficient data for {symbol} ({len(df) if df is not None else 0} bars)",
                }
            ), 400
        df = bot.ind.compute(df)
        last = df.iloc[-1]
        prev = df.iloc[-2] if len(df) > 1 else last

        def _v(col, decimals=4):
            if col in df.columns and last[col] == last[col]:
                return round(float(last[col]), decimals)
            return None

        def _cross(col_a, col_b):
            if col_a in df.columns and col_b in df.columns:
                return float(last[col_a]) > float(last[col_b]) and float(
                    prev[col_a]
                ) <= float(prev[col_b])
            return False

        close = _v("close")
        indicators = {
            "close": close,
            "rsi": _v("rsi", 2),
            "rsi_7": _v("rsi_7", 2),
            "macd": _v("macd", 6),
            "macd_signal": _v("macd_signal", 6),
            "macd_hist": _v("macd_hist", 6),
            "ema_9": _v("ema_9"),
            "ema_21": _v("ema_21"),
            "ema_50": _v("ema_50"),
            "ema_200": _v("ema_200"),
            "sma_20": _v("sma_20"),
            "bb_upper": _v("bb_upper"),
            "bb_middle": _v("bb_middle"),
            "bb_lower": _v("bb_lower"),
            "atr": _v("atr", 6),
            "adx": _v("adx", 2),
            "cci": _v("cci", 2),
            "mfi": _v("mfi", 2),
            "stoch_k": _v("stoch_k", 2),
            "stoch_d": _v("stoch_d", 2),
            "willr": _v("willr", 2),
            "psar": _v("psar", 6),
            "supertrend": _v("supertrend", 6),
            "supertrend_dir": _v("supertrend_dir", 0),
            "obv": _v("obv", 0),
            "volume": _v("volume", 0),
            "volume_sma": _v("volume_sma", 0),
            "roc": _v("roc", 2),
            "trix": _v("trix", 4),
        }

        signals = []
        if indicators["rsi"] is not None:
            if indicators["rsi"] < 30:
                signals.append({"text": "RSI Oversold", "dir": "buy"})
            elif indicators["rsi"] > 70:
                signals.append({"text": "RSI Overbought", "dir": "sell"})
            elif indicators["rsi"] < 40:
                signals.append({"text": "RSI Approaching Oversold", "dir": "neutral"})
            elif indicators["rsi"] > 60:
                signals.append({"text": "RSI Approaching Overbought", "dir": "neutral"})
        if indicators["macd_hist"] is not None:
            if indicators["macd_hist"] > 0:
                signals.append({"text": "MACD Bullish", "dir": "buy"})
            else:
                signals.append({"text": "MACD Bearish", "dir": "sell"})
        if _cross("macd", "macd_signal"):
            signals.append({"text": "MACD Golden Cross", "dir": "buy"})
        if _cross("macd_signal", "macd"):
            signals.append({"text": "MACD Death Cross", "dir": "sell"})
        if indicators["adx"] is not None:
            if indicators["adx"] > 25:
                signals.append(
                    {
                        "text": f"Strong Trend (ADX {indicators['adx']:.0f})",
                        "dir": "neutral",
                    }
                )
            else:
                signals.append(
                    {
                        "text": f"Weak Trend (ADX {indicators['adx']:.0f})",
                        "dir": "neutral",
                    }
                )
        ema9, ema21, ema50, ema200 = (
            indicators["ema_9"],
            indicators["ema_21"],
            indicators["ema_50"],
            indicators["ema_200"],
        )
        if ema9 and ema21 and close:
            if close > ema9 > ema21:
                signals.append({"text": "Price > EMA9 > EMA21 (Uptrend)", "dir": "buy"})
            elif close < ema9 < ema21:
                signals.append(
                    {"text": "Price < EMA9 < EMA21 (Downtrend)", "dir": "sell"}
                )
        if ema50 and ema200:
            if ema50 > ema200:
                signals.append({"text": "Golden Cross (EMA50 > EMA200)", "dir": "buy"})
            else:
                signals.append({"text": "Death Cross (EMA50 < EMA200)", "dir": "sell"})
        if indicators["bb_upper"] and indicators["bb_lower"] and close:
            bb_range = indicators["bb_upper"] - indicators["bb_lower"]
            if bb_range > 0:
                bb_pos = (close - indicators["bb_lower"]) / bb_range * 100
                if bb_pos > 90:
                    signals.append({"text": "Price at Upper BB", "dir": "sell"})
                elif bb_pos < 10:
                    signals.append({"text": "Price at Lower BB", "dir": "buy"})
        if indicators["stoch_k"] is not None and indicators["stoch_d"] is not None:
            if indicators["stoch_k"] < 20 and indicators["stoch_d"] < 20:
                signals.append({"text": "Stochastic Oversold", "dir": "buy"})
            elif indicators["stoch_k"] > 80 and indicators["stoch_d"] > 80:
                signals.append({"text": "Stochastic Overbought", "dir": "sell"})
        if indicators["mfi"] is not None:
            if indicators["mfi"] < 20:
                signals.append({"text": "MFI Oversold", "dir": "buy"})
            elif indicators["mfi"] > 80:
                signals.append({"text": "MFI Overbought", "dir": "sell"})
        if indicators["supertrend_dir"] is not None:
            if indicators["supertrend_dir"] == 1:
                signals.append({"text": "SuperTrend Bullish", "dir": "buy"})
            else:
                signals.append({"text": "SuperTrend Bearish", "dir": "sell"})

        buy_count = sum(1 for s in signals if s["dir"] == "buy")
        sell_count = sum(1 for s in signals if s["dir"] == "sell")
        if buy_count > sell_count + 1:
            overall = "STRONG BUY"
        elif buy_count > sell_count:
            overall = "BUY"
        elif sell_count > buy_count + 1:
            overall = "STRONG SELL"
        elif sell_count > buy_count:
            overall = "SELL"
        else:
            overall = "NEUTRAL"

        return jsonify(
            {
                "ok": True,
                "symbol": symbol,
                "timeframe": timeframe,
                "bars": len(df),
                "indicators": indicators,
                "signals": signals,
                "overall": overall,
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/analyze/<symbol>")
def api_analyze(symbol):
    if not bot.em:
        return jsonify({"ok": False, "error": "Not connected to exchange"}), 400
    try:
        df = bot.em.fetch_ohlcv(symbol, "15m", 200)
        if df is None or len(df) < 55:
            return jsonify(
                {"ok": False, "error": "Insufficient data for " + symbol}
            ), 400
        df = bot.ind.compute(df)
        last = df.iloc[-1]
        close = float(last["close"])
        rsi = float(last["rsi"]) if "rsi" in df.columns else None
        macd_val = float(last["macd"]) if "macd" in df.columns else None
        macd_sig = float(last["macd_signal"]) if "macd_signal" in df.columns else None
        macd_hist = float(last["macd_hist"]) if "macd_hist" in df.columns else None
        ema20 = float(last["ema_20"]) if "ema_20" in df.columns else None
        ema50 = float(last["ema_50"]) if "ema_50" in df.columns else None
        bb_upper = float(last["bb_upper"]) if "bb_upper" in df.columns else None
        bb_lower = float(last["bb_lower"]) if "bb_lower" in df.columns else None
        atr = float(last["atr"]) if "atr" in df.columns else None
        adx = float(last["adx"]) if "adx" in df.columns else None
        vol = float(last["volume"]) if "volume" in df.columns else None

        trend = "NEUTRAL"
        if ema20 and ema50:
            if ema20 > ema50 and close > ema20:
                trend = "BULLISH"
            elif ema20 < ema50 and close < ema20:
                trend = "BEARISH"

        signals = []
        if rsi is not None:
            if rsi < 30:
                signals.append("BUY (RSI oversold)")
            elif rsi > 70:
                signals.append("SELL (RSI overbought)")
        if macd_hist is not None:
            if macd_hist > 0:
                signals.append("BULLISH (MACD)")
            elif macd_hist < 0:
                signals.append("BEARISH (MACD)")
        if adx is not None:
            if adx > 25:
                signals.append(f"STRONG TREND (ADX {adx:.0f})")
            else:
                signals.append(f"WEAK TREND (ADX {adx:.0f})")

        recommendation = "HOLD"
        buy_count = sum(1 for s in signals if "BUY" in s or "BULLISH" in s)
        sell_count = sum(1 for s in signals if "SELL" in s or "BEARISH" in s)
        if buy_count > sell_count:
            recommendation = "BUY"
        elif sell_count > buy_count:
            recommendation = "SELL"

        try:
            ticker = bot.em.fetch_ticker(symbol)
            change_24h = ticker.get("percentage", 0)
            high_24h = ticker.get("high", 0)
            low_24h = ticker.get("low", 0)
        except Exception:
            change_24h = 0
            high_24h = 0
            low_24h = 0

        return jsonify(
            {
                "ok": True,
                "symbol": symbol,
                "price": close,
                "change_24h": round(change_24h, 2) if change_24h else 0,
                "high_24h": high_24h,
                "low_24h": low_24h,
                "rsi": round(rsi, 2) if rsi else None,
                "macd": round(macd_val, 6) if macd_val else None,
                "macd_signal": round(macd_sig, 6) if macd_sig else None,
                "macd_hist": round(macd_hist, 6) if macd_hist else None,
                "ema20": round(ema20, 6) if ema20 else None,
                "ema50": round(ema50, 6) if ema50 else None,
                "bb_upper": round(bb_upper, 6) if bb_upper else None,
                "bb_lower": round(bb_lower, 6) if bb_lower else None,
                "atr": round(atr, 6) if atr else None,
                "adx": round(adx, 2) if adx else None,
                "volume": vol,
                "trend": trend,
                "signals": signals,
                "recommendation": recommendation,
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/scan_pairs", methods=["POST"])
def api_scan_pairs():
    if not bot.pa:
        return jsonify({"ok": True, "allocations": [], "error": "Not connected"})
    d = request.get_json(force=True, silent=True) or {}
    force_all = d.get("force_all", False)
    if force_all or not bot.state["selected_pairs"]:
        pairs = bot.pa.scan()
    else:
        pairs = [
            p
            for p in bot.pa.scan(top_n=50)
            if p["symbol"] in bot.state["selected_pairs"]
        ]
        if not pairs:
            pairs = bot.pa.scan()
    allocs = bot.pa.allocate(bot.state["daily_target_pct"], bot.state["balance"], pairs)
    bot.state["coin_allocations"] = allocs
    bot.state["selected_pairs"] = [a["symbol"] for a in allocs]
    return jsonify({"ok": True, "allocations": allocs})


@app.route("/api/trading/backtest", methods=["POST"])
def api_trading_backtest():
    if not bot.em:
        saved = _load_settings()
        ex = saved.get("exchange", "bybit")
        api_key = EXCHANGES.get(ex, {}).get("api_key", "")
        api_secret = EXCHANGES.get(ex, {}).get("api_secret", "")
        if api_key and api_secret:
            try:
                bot.connect(
                    ex,
                    api_key,
                    api_secret,
                    saved.get("sandbox", False),
                    saved.get("trading_mode", "spot"),
                )
            except Exception:
                pass
    if not bot.em:
        return jsonify({"ok": False, "error": "Not connected to exchange"}), 400
    d = request.get_json(force=True, silent=True) or {}
    pairs = d.get("pairs", [])
    strategies = d.get("strategies", [])
    timeframe = d.get("timeframe", "15m")
    limit = d.get("limit", 500)

    if not pairs:
        return jsonify({"ok": False, "error": "No pairs provided"}), 400
    if not strategies:
        return jsonify({"ok": False, "error": "No strategies provided"}), 400

    # Build strategy configs from IDs
    all_strats = _get_strategies()
    strategy_cfgs = [s for s in all_strats if s.get("id") in strategies]
    if not strategy_cfgs:
        return jsonify(
            {"ok": False, "error": f"No matching strategies found for: {strategies}"}
        ), 400

    try:
        engine = BacktestEngine(bot.em, bot.ind, RiskManager(_get_risk()))
        result = engine.run(
            pairs=pairs,
            strategy_configs=strategy_cfgs,
            timeframe=timeframe,
            limit=limit,
            timeout_seconds=30,
        )
        if not result.get("ok"):
            return jsonify(result), 400
        return jsonify(result)
    except BacktestTimeoutError:
        return jsonify(
            {
                "ok": False,
                "error": "Backtest timed out — try fewer pairs or a higher timeframe",
            }
        ), 408
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        logging.getLogger("scalpx.run").error("Backtest error: %s", e, exc_info=True)
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/trading/backtest/history")
def api_trading_backtest_history():
    db = SessionLocal()
    try:
        from scalpx.models import BacktestResult

        records = (
            db.query(BacktestResult)
            .order_by(BacktestResult.created_at.desc())
            .limit(20)
            .all()
        )
        return jsonify([r.to_dict() for r in records])
    finally:
        db.close()


@app.route("/api/custom_strategy", methods=["POST"])
def api_custom_strategy():
    d = request.get_json(force=True, silent=True) or {}
    new_s = {
        "id": f"custom_{int(time.time())}",
        "name": d.get("name", "Custom"),
        "enabled": True,
        "params": {},
        "buy_conditions": d.get("buy_conditions", []),
        "sell_conditions": d.get("sell_conditions", []),
    }
    db = SessionLocal()
    try:
        db.add(Strategy.from_dict(new_s))
        db.commit()
    finally:
        db.close()
    bot.configure(_get_strategies(), _get_risk())
    return jsonify({"ok": True, "strategy": new_s})


@app.route("/api/allocations")
def api_allocations():
    selected = bot.state.get("selected_pairs", [])
    allocs = bot.state.get("coin_allocations", [])
    if selected:
        allocs = [a for a in allocs if a.get("symbol") in selected]
    return jsonify({"ok": True, "allocations": allocs})


@app.route("/api/trades")
def api_trades():
    db = SessionLocal()
    try:
        selected = bot.state.get("selected_pairs", [])
        query = db.query(Trade)
        if selected:
            query = query.filter(Trade.symbol.in_(selected))
        return jsonify(
            [t.to_dict() for t in query.order_by(Trade.id.desc()).limit(200).all()]
        )
    finally:
        db.close()


@app.route("/api/trades/log")
def api_trades_log():
    db = SessionLocal()
    try:
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 50, type=int)
        per_page = min(per_page, 200)

        query = db.query(TradeLog)

        symbol = request.args.get("symbol")
        if symbol:
            query = query.filter(TradeLog.symbol == symbol)

        event_type = request.args.get("event_type")
        if event_type:
            query = query.filter(TradeLog.event_type == event_type)

        strategy = request.args.get("strategy")
        if strategy:
            query = query.filter(TradeLog.strategy == strategy)

        trade_id = request.args.get("trade_id", type=int)
        if trade_id:
            query = query.filter(TradeLog.trade_id == trade_id)

        date_from = request.args.get("date_from")
        if date_from:
            query = query.filter(TradeLog.created_at >= date_from)

        date_to = request.args.get("date_to")
        if date_to:
            query = query.filter(TradeLog.created_at <= date_to)

        total = query.count()
        logs = (
            query.order_by(TradeLog.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
            .all()
        )

        return jsonify(
            {
                "ok": True,
                "logs": [log.to_dict() for log in logs],
                "total": total,
                "page": page,
                "per_page": per_page,
                "pages": (total + per_page - 1) // per_page,
            }
        )
    finally:
        db.close()


@app.route("/api/daily_pnl")
def api_daily_pnl():
    db = SessionLocal()
    try:
        selected = bot.state.get("selected_pairs", [])
        query = db.query(DailyPnl).order_by(DailyPnl.date.desc()).limit(30)
        return jsonify([r.to_dict() for r in query.all()])
    finally:
        db.close()


def _get_strategies():
    db = SessionLocal()
    try:
        rows = db.query(Strategy).all()
        return [r.to_dict() for r in rows] if rows else deepcopy(DEFAULT_STRATEGIES)
    finally:
        db.close()


def _get_risk():
    db = SessionLocal()
    try:
        rc = db.query(RiskConfig).filter_by(is_active=True).first()
        return rc.to_dict() if rc else deepcopy(DEFAULT_RISK)
    finally:
        db.close()


@socketio.on("connect")
def on_connect():
    emit(
        "state_update",
        {
            "running": bot.state["running"],
            "connected": bot.state["connected"],
            "balance": round(bot.state["balance"], 2),
        },
    )


@socketio.on("request_state")
def on_req():
    bot._emit_state()


@socketio.on("request_indicators")
def on_req_indicators():
    bot._emit_indicators()


if __name__ == "__main__":
    PORT = int(os.environ.get("SCALPX_PORT", 8080))
    print(f"\n  SCALPX v2.0 · http://localhost:{PORT}\n")
    socketio.run(app, host="0.0.0.0", port=PORT, debug=True, allow_unsafe_werkzeug=True)
