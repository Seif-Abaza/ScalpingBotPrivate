"""Telegram notification service for trade signals."""

import os
import logging
import requests

log = logging.getLogger("scalpx.telegram")


class TelegramNotifier:
    def __init__(self):
        self.bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
        self.enabled = bool(self.bot_token and self.chat_id)

    def configure(self, bot_token, chat_id, enabled=None):
        self.bot_token = bot_token or ""
        self.chat_id = chat_id or ""
        if enabled is not None:
            self.enabled = bool(enabled) and bool(self.bot_token and self.chat_id)
        else:
            self.enabled = bool(self.bot_token and self.chat_id)

    def send(self, message):
        if not self.enabled:
            return False
        try:
            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            resp = requests.post(
                url,
                json={"chat_id": self.chat_id, "text": message, "parse_mode": "HTML"},
                timeout=10,
            )
            if resp.status_code == 200:
                log.info("Telegram message sent")
                return True
            log.warning("Telegram send failed: %s", resp.text)
            return False
        except Exception as e:
            log.error("Telegram send error: %s", e)
            return False

    def notify_trade_opened(self, pos):
        emoji = "\U0001f7e2" if pos["side"] == "buy" else "\U0001f534"
        entry_info_str = ""
        if pos.get("entry_info"):
            ei = pos["entry_info"]
            entry_info_str = (
                f"\nEntry Reason: {ei.get('reason', 'N/A')}"
                f"\nRSI: {ei.get('rsi', 'N/A')} | MACD: {ei.get('macd_hist', 'N/A')}"
                f"\nEMA9/21: {ei.get('ema_9', 'N/A')} / {ei.get('ema_21', 'N/A')}"
                f"\nADX: {ei.get('adx', 'N/A')} | ATR: {ei.get('atr', 'N/A')}"
            )
        msg = (
            f"{emoji} <b>TRADE OPENED</b>\n"
            f"Symbol: <b>{pos['symbol']}</b>\n"
            f"Side: <b>{pos['side'].upper()}</b>\n"
            f"Entry: <code>{pos['entry_price']}</code>\n"
            f"Size: <code>{pos['size']}</code>\n"
            f"SL: <code>{pos['stop_loss']}</code>\n"
            f"TP: <code>{pos['take_profit']}</code>\n"
            f"Strategy: {pos['strategy']}"
            f"{entry_info_str}\n"
            f"Time: {pos['opened_at']}"
        )
        return self.send(msg)

    def notify_trade_closed(self, trade):
        pnl = trade.get("pnl", 0)
        emoji = "\u2705" if pnl >= 0 else "\u274c"
        msg = (
            f"{emoji} <b>TRADE CLOSED</b>\n"
            f"Symbol: <b>{trade['symbol']}</b>\n"
            f"Side: {trade['side'].upper()}\n"
            f"Entry: <code>{trade['entry_price']}</code>\n"
            f"PnL: <code>${pnl:.4f}</code>\n"
            f"Strategy: {trade['strategy']}\n"
            f"Closed: {trade.get('closed_at', 'N/A')}"
        )
        return self.send(msg)
