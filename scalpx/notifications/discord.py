"""Discord webhook notification channel."""

from __future__ import annotations

import logging
from typing import Any

from scalpx.notifications.base import BaseNotifier

log = logging.getLogger("scalpx.notifications.discord")


class DiscordNotifier(BaseNotifier):
    """Discord webhook notifications.

    Requires: webhook_url.
    """

    name = "discord"

    def __init__(self, webhook_url: str, enabled: bool = True):
        super().__init__(enabled=enabled)
        self.webhook_url = webhook_url

    async def send(self, title: str, message: str, level: str = "info", **kwargs: Any) -> bool:
        """Send Discord webhook embed."""
        if not self.webhook_url:
            log.warning("Discord: missing webhook_url")
            return False

        import asyncio
        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None, self._send_sync, title, message, level
            )
            return result
        except Exception as e:
            log.error("Discord send failed: %s", e)
            return False

    def _send_sync(self, title: str, message: str, level: str) -> bool:
        """Synchronous Discord webhook call."""
        import requests

        color_map = {
            "info": 0x3498DB,      # Blue
            "warning": 0xF39C12,   # Orange
            "error": 0xE74C3C,     # Red
            "success": 0x2ECC71,   # Green
        }

        embed = {
            "title": title,
            "description": message,
            "color": color_map.get(level, 0x95A5A6),
        }

        payload = {"embeds": [embed]}

        try:
            resp = requests.post(self.webhook_url, json=payload, timeout=10)
            if resp.status_code in (200, 204):
                return True
            log.warning("Discord webhook error: %d — %s", resp.status_code, resp.text)
            return False
        except Exception as e:
            log.error("Discord request failed: %s", e)
            return False
