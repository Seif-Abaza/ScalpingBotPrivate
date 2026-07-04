"""Notification manager for Telegram, Discord, Email, Webhook."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

import httpx

from scalpx.core.events import Event, EventBus, EventType

logger = logging.getLogger("scalpx.notifications")


class NotificationManager:
    """Manages notification dispatch across multiple channels."""

    def __init__(self, config: dict[str, Any], event_bus: EventBus) -> None:
        self.config = config
        self.event_bus = event_bus
        self._client: Optional[httpx.AsyncClient] = None

        # Subscribe to notification events
        event_bus.subscribe(EventType.NOTIFICATION, self._on_notification)
        event_bus.subscribe(EventType.RISK_ALERT, self._on_risk_alert)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=30)
        return self._client

    async def _on_notification(self, event: Event) -> None:
        if isinstance(event.data, dict):
            message = event.data.get("message", "")
            level = event.data.get("level", "info")
            await self.send_all(message, level)

    async def _on_risk_alert(self, event: Event) -> None:
        await self.send_all(f"RISK: {event.data}", "warning")

    async def send_all(self, message: str, level: str = "info") -> None:
        """Send notification to all enabled channels."""
        tasks = []
        if self.config.get("telegram", {}).get("enabled"):
            tasks.append(self._send_telegram(message))
        if self.config.get("discord", {}).get("enabled"):
            tasks.append(self._send_discord(message))
        if self.config.get("webhook", {}).get("enabled"):
            tasks.append(self._send_webhook(message, level))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _send_telegram(self, message: str) -> None:
        token = self.config.get("telegram", {}).get("bot_token", "")
        chat_id = self.config.get("telegram", {}).get("chat_id", "")
        if not token or not chat_id:
            return

        try:
            client = await self._get_client()
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            await client.post(url, json={
                "chat_id": chat_id,
                "text": f"[SCALPX] {message}",
                "parse_mode": "HTML",
            })
        except Exception as e:
            logger.error("Telegram notification failed: %s", e)

    async def _send_discord(self, message: str) -> None:
        webhook_url = self.config.get("discord", {}).get("webhook_url", "")
        if not webhook_url:
            return

        try:
            client = await self._get_client()
            await client.post(webhook_url, json={
                "content": f"[SCALPX] {message}",
            })
        except Exception as e:
            logger.error("Discord notification failed: %s", e)

    async def _send_webhook(self, message: str, level: str) -> None:
        url = self.config.get("webhook", {}).get("url", "")
        if not url:
            return

        try:
            client = await self._get_client()
            await client.post(url, json={
                "source": "scalpx",
                "message": message,
                "level": level,
            })
        except Exception as e:
            logger.error("Webhook notification failed: %s", e)

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()