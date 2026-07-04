"""Telegram notification channel."""

from __future__ import annotations

import logging
from typing import Any

from scalpx.notifications.base import BaseNotifier

log = logging.getLogger("scalpx.notifications.telegram")


class TelegramNotifier(BaseNotifier):
    """Telegram bot notifications via HTTP API.

    Requires: bot_token and chat_id.
    Uses requests library (no async HTTP dependency).
    """

    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str, enabled: bool = True):
        super().__init__(enabled=enabled)
        self.bot_token = bot_token
        self.chat_id = chat_id
        self._base_url = f"https://api.telegram.org/bot{bot_token}"

    async def send(self, title: str, message: str, level: str = "info", **kwargs: Any) -> bool:
        """Send Telegram message using HTML parse mode."""
        if not self.bot_token or not self.chat_id:
            log.warning("Telegram: missing bot_token or chat_id")
            return False

        emoji = self._format_level_emoji(level)
        text = f"{emoji} <b>{title}</b>\n\n{message}"

        import asyncio
        try:
            # Use requests in a thread to avoid blocking
            result = await asyncio.get_event_loop().run_in_executor(
                None, self._send_sync, text
            )
            return result
        except Exception as e:
            log.error("Telegram send failed: %s", e)
            return False

    def _send_sync(self, text: str) -> bool:
        """Synchronous Telegram API call."""
        import requests
        url = f"{self._base_url}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        try:
            resp = requests.post(url, json=payload, timeout=10)
            if resp.status_code == 200:
                return True
            log.warning("Telegram API error: %d — %s", resp.status_code, resp.text)
            return False
        except Exception as e:
            log.error("Telegram request failed: %s", e)
            return False
