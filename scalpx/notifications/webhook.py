"""Generic HTTP webhook notification channel."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from scalpx.notifications.base import BaseNotifier

log = logging.getLogger("scalpx.notifications.webhook")


class WebhookNotifier(BaseNotifier):
    """Generic HTTP webhook notifications.

    Sends JSON payloads to any HTTP endpoint.
    Supports optional HMAC signature verification.
    """

    name = "webhook"

    def __init__(
        self,
        url: str,
        secret: str = "",
        headers: dict[str, str] | None = None,
        method: str = "POST",
        enabled: bool = True,
    ):
        super().__init__(enabled=enabled)
        self.url = url
        self.secret = secret
        self.headers = headers or {"Content-Type": "application/json"}
        self.method = method

    async def send(self, title: str, message: str, level: str = "info", **kwargs: Any) -> bool:
        """Send webhook notification."""
        if not self.url:
            log.warning("Webhook: missing URL")
            return False

        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None, self._send_sync, title, message, level, kwargs
            )
            return result
        except Exception as e:
            log.error("Webhook send failed: %s", e)
            return False

    def _send_sync(self, title: str, message: str, level: str, extra: dict) -> bool:
        """Synchronous HTTP webhook call."""
        import requests

        payload = {
            "event": "scalpx_notification",
            "title": title,
            "message": message,
            "level": level,
            "timestamp": time.time(),
            **extra,
        }

        headers = dict(self.headers)

        # HMAC signature
        if self.secret:
            import hmac
            import hashlib
            body = json.dumps(payload, sort_keys=True)
            sig = hmac.new(
                self.secret.encode(), body.encode(), hashlib.sha256
            ).hexdigest()
            headers["X-SCALPX-Signature"] = f"sha256={sig}"

        try:
            resp = requests.request(
                self.method, self.url,
                json=payload, headers=headers, timeout=10,
            )
            if 200 <= resp.status_code < 300:
                return True
            log.warning("Webhook error: %d — %s", resp.status_code, resp.text[:200])
            return False
        except Exception as e:
            log.error("Webhook request failed: %s", e)
            return False
