"""Abstract base notifier interface."""

from __future__ import annotations

import abc
import logging
from typing import Any

log = logging.getLogger("scalpx.notifications")


class BaseNotifier(abc.ABC):
    """Abstract base for all notification channels."""

    name: str = "base"

    def __init__(self, enabled: bool = True):
        self.enabled = enabled

    @abc.abstractmethod
    async def send(self, title: str, message: str, level: str = "info", **kwargs: Any) -> bool:
        """Send a notification.

        Args:
            title: Notification title
            message: Notification body
            level: Severity level (info, warning, error, success)
            **kwargs: Channel-specific options

        Returns:
            True if sent successfully, False otherwise
        """

    async def send_safe(self, title: str, message: str, level: str = "info", **kwargs: Any) -> bool:
        """Send with error handling — never raises."""
        if not self.enabled:
            return False
        try:
            return await self.send(title, message, level, **kwargs)
        except Exception as e:
            log.error("%s notification failed: %s", self.name, e)
            return False

    @staticmethod
    def _format_level_emoji(level: str) -> str:
        return {
            "info": "ℹ️",
            "warning": "⚠️",
            "error": "🔴",
            "success": "✅",
        }.get(level, "📢")
