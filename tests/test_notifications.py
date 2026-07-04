from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch
from scalpx.notifications.base import BaseNotifier
from scalpx.notifications.manager import NotificationManager
from scalpx.notifications.discord import DiscordNotifier
from scalpx.notifications.telegram import TelegramNotifier
from scalpx.notifications.webhook import WebhookNotifier


class ConcreteNotifier(BaseNotifier):
    def __init__(self):
        super().__init__()
        self.sent = []

    async def send(self, title, message, level="info", **kwargs):
        self.sent.append({"title": title, "message": message, "level": level, **kwargs})
        return True


class FailNotifier(BaseNotifier):
    def __init__(self):
        super().__init__()

    async def send(self, title, message, level="info", **kwargs):
        raise ConnectionError("offline")


class TestBaseNotifier:
    @pytest.mark.asyncio
    async def test_send_safe_success(self):
        n = ConcreteNotifier()
        result = await n.send_safe("Title", "Body")
        assert result is True
        assert len(n.sent) == 1

    @pytest.mark.asyncio
    async def test_send_safe_failure_returns_false(self):
        n = FailNotifier()
        result = await n.send_safe("Title", "Body")
        assert result is False

    def test_format_level_emoji(self):
        n = ConcreteNotifier()
        assert n._format_level_emoji("info") == "ℹ️"
        assert n._format_level_emoji("warning") == "⚠️"
        assert n._format_level_emoji("error") == "🔴"
        assert n._format_level_emoji("success") == "✅"
        assert n._format_level_emoji("unknown") == "📢"


class TestNotificationManager:
    @pytest.mark.asyncio
    async def test_add_notifier(self):
        mgr = NotificationManager()
        n = ConcreteNotifier()
        mgr.add_notifier(n)
        assert n in mgr._notifiers

    @pytest.mark.asyncio
    async def test_notify_calls_all_notifiers(self):
        mgr = NotificationManager()
        n1 = ConcreteNotifier()
        n2 = ConcreteNotifier()
        mgr.add_notifier(n1)
        mgr.add_notifier(n2)
        await mgr.notify("Test Title", "Test Body", level="info")
        assert len(n1.sent) == 1
        assert len(n2.sent) == 1

    @pytest.mark.asyncio
    async def test_notify_with_level(self):
        mgr = NotificationManager()
        n = ConcreteNotifier()
        mgr.add_notifier(n)
        await mgr.notify("Alert", "Danger!", level="warning")
        assert n.sent[0]["level"] == "warning"

    @pytest.mark.asyncio
    async def test_notify_survives_notifier_failure(self):
        mgr = NotificationManager()
        good = ConcreteNotifier()
        bad = FailNotifier()
        mgr.add_notifier(bad)
        mgr.add_notifier(good)
        await mgr.notify("Title", "Body")
        assert len(good.sent) == 1

    @pytest.mark.asyncio
    async def test_daily_report(self):
        mgr = NotificationManager()
        n = ConcreteNotifier()
        mgr.add_notifier(n)
        stats = {"total_trades": 10, "total_pnl": 500.0}
        await mgr.daily_report(stats)
        assert len(n.sent) == 1
        assert "Daily Report" in n.sent[0]["title"]


class TestDiscordNotifier:
    @pytest.mark.asyncio
    async def test_send_success(self):
        n = DiscordNotifier(webhook_url="https://discord.com/api/webhooks/test")
        with patch("requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 204
            mock_post.return_value = mock_resp
            result = await n.send("Test", "Body")
            assert result is True

    @pytest.mark.asyncio
    async def test_send_failure(self):
        n = DiscordNotifier(webhook_url="https://discord.com/api/webhooks/test")
        with patch("requests.post") as mock_post:
            mock_post.side_effect = Exception("network error")
            result = await n.send("Test", "Body")
            assert result is False


class TestTelegramNotifier:
    @pytest.mark.asyncio
    async def test_send_success(self):
        n = TelegramNotifier(bot_token="test:token", chat_id="123")
        with patch("requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"ok": True}
            mock_post.return_value = mock_resp
            result = await n.send("Test", "Body")
            assert result is True

    @pytest.mark.asyncio
    async def test_send_failure(self):
        n = TelegramNotifier(bot_token="test:token", chat_id="123")
        with patch("requests.post") as mock_post:
            mock_post.side_effect = Exception("timeout")
            result = await n.send("Test", "Body")
            assert result is False


class TestWebhookNotifier:
    @pytest.mark.asyncio
    async def test_send_success(self):
        n = WebhookNotifier(url="https://example.com/hook")
        with patch("requests.request") as mock_request:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_request.return_value = mock_resp
            result = await n.send("Test", "Body")
            assert result is True

    @pytest.mark.asyncio
    async def test_send_with_secret(self):
        n = WebhookNotifier(url="https://example.com/hook", secret="my_secret")
        with patch("requests.request") as mock_request:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_request.return_value = mock_resp
            result = await n.send("Test", "Body")
            assert result is True

    @pytest.mark.asyncio
    async def test_send_failure(self):
        n = WebhookNotifier(url="https://example.com/hook")
        with patch("requests.request") as mock_request:
            mock_request.side_effect = Exception("connection refused")
            result = await n.send("Test", "Body")
            assert result is False
