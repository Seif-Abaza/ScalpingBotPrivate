"""Notifications module — multi-channel alerts."""

from scalpx.notifications.base import BaseNotifier
from scalpx.notifications.manager import NotificationManager

__all__ = ["BaseNotifier", "NotificationManager"]
