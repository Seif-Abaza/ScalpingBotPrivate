"""Notification manager — routes events to all enabled notification channels."""

from __future__ import annotations

import logging
from typing import Any

from scalpx.core.events import Event, EventBus, EventType
from scalpx.notifications.base import BaseNotifier

log = logging.getLogger("scalpx.notifications.manager")


class NotificationManager:
    """Manages and routes notifications to all registered channels.

    Subscribes to EventBus events and formats notifications for:
    - Order fills
    - Trade opened/closed
    - Errors
    - Liquidation warnings
    - Risk warnings
    - Daily reports
    """

    def __init__(self, event_bus: EventBus | None = None):
        self._event_bus = event_bus
        self._notifiers: list[BaseNotifier] = []

    def add_notifier(self, notifier: BaseNotifier) -> None:
        """Add a notification channel."""
        self._notifiers.append(notifier)
        log.info("Added notifier: %s (enabled=%s)", notifier.name, notifier.enabled)

    def wire_events(self) -> None:
        """Subscribe to EventBus events for automatic notifications."""
        if not self._event_bus:
            return

        self._event_bus.subscribe(EventType.ORDER_FILLED, self._on_order_filled)
        self._event_bus.subscribe(EventType.ORDER_REJECTED, self._on_order_rejected)
        self._event_bus.subscribe(EventType.POSITION_OPENED, self._on_position_opened)
        self._event_bus.subscribe(EventType.POSITION_CLOSED, self._on_position_closed)
        self._event_bus.subscribe(EventType.POSITION_SL_HIT, self._on_sl_hit)
        self._event_bus.subscribe(EventType.POSITION_TP_HIT, self._on_tp_hit)
        self._event_bus.subscribe(EventType.RISK_ALERT, self._on_risk_alert)
        self._event_bus.subscribe(EventType.RISK_BREACH, self._on_risk_breach)
        self._event_bus.subscribe(EventType.ERROR, self._on_error)
        self._event_bus.subscribe(EventType.KILL_SWITCH, self._on_kill_switch)

    # ─── Manual Notifications ─────────────────────────────────────────────

    async def notify(self, title: str, message: str, level: str = "info") -> dict[str, bool]:
        """Send a notification to all channels.

        Returns dict of {channel_name: success}.
        """
        results: dict[str, bool] = {}
        for notifier in self._notifiers:
            success = await notifier.send_safe(title, message, level)
            results[notifier.name] = success
        return results

    async def daily_report(self, stats: dict[str, Any]) -> dict[str, bool]:
        """Send a daily performance report."""
        pnl = stats.get("total_pnl", 0)
        trades = stats.get("total_trades", 0)
        win_rate = stats.get("win_rate", 0)

        level = "success" if pnl >= 0 else "warning"
        title = f"Daily Report — PnL: ${pnl:.2f}"

        lines = [
            f"Trades: {trades}",
            f"Win Rate: {win_rate:.1%}",
            f"Balance: ${stats.get('balance', 0):.2f}",
            f"Open Positions: {stats.get('open_positions', 0)}",
        ]
        if "max_drawdown_pct" in stats:
            lines.append(f"Max Drawdown: {stats['max_drawdown_pct']:.2f}%")

        return await self.notify(title, "\n".join(lines), level)

    # ─── Event Handlers ───────────────────────────────────────────────────

    async def _on_order_filled(self, event: Event) -> None:
        data = event.data
        await self.notify(
            "Order Filled",
            f"{data.get('side', '').upper()} {data.get('symbol', '')}\n"
            f"Size: {data.get('filled_size', data.get('filled', 0))}\n"
            f"Avg Price: {data.get('average_price', data.get('average', 0))}\n"
            f"Fees: {data.get('fee', data.get('fees', 0))}",
            "success",
        )

    async def _on_order_rejected(self, event: Event) -> None:
        data = event.data
        await self.notify(
            "Order Rejected",
            f"{data.get('symbol', '')} — {data.get('error', 'Unknown reason')}",
            "warning",
        )

    async def _on_position_opened(self, event: Event) -> None:
        data = event.data
        await self.notify(
            "Position Opened",
            f"{data.get('side', '').upper()} {data.get('symbol', '')}\n"
            f"Entry: {data.get('entry_price', 0)}\n"
            f"Size: {data.get('size', 0)}",
            "info",
        )

    async def _on_position_closed(self, event: Event) -> None:
        data = event.data
        pnl = data.get("realized_pnl", data.get("unrealized_pnl", 0))
        level = "success" if pnl >= 0 else "warning"
        await self.notify(
            "Position Closed",
            f"{data.get('side', '').upper()} {data.get('symbol', '')}\n"
            f"PnL: ${pnl:.2f}\n"
            f"Reason: {data.get('close_reason', 'manual')}",
            level,
        )

    async def _on_sl_hit(self, event: Event) -> None:
        data = event.data
        pnl = data.get("realized_pnl", data.get("unrealized_pnl", 0))
        await self.notify(
            "Stop Loss Hit",
            f"{data.get('side', '').upper()} {data.get('symbol', '')}\n"
            f"PnL: ${pnl:.2f}",
            "error",
        )

    async def _on_tp_hit(self, event: Event) -> None:
        data = event.data
        pnl = data.get("realized_pnl", data.get("unrealized_pnl", 0))
        await self.notify(
            "Take Profit Hit",
            f"{data.get('side', '').upper()} {data.get('symbol', '')}\n"
            f"PnL: ${pnl:.2f}",
            "success",
        )

    async def _on_risk_alert(self, event: Event) -> None:
        data = event.data
        await self.notify(
            "Risk Alert",
            f"{data.get('message', data)}",
            "warning",
        )

    async def _on_risk_breach(self, event: Event) -> None:
        data = event.data
        await self.notify(
            "Risk Breach",
            f"{data.get('message', data)}",
            "error",
        )

    async def _on_error(self, event: Event) -> None:
        data = event.data
        await self.notify(
            "Error",
            f"Phase: {data.get('phase', 'unknown')}\n{data.get('error', str(data))}",
            "error",
        )

    async def _on_kill_switch(self, event: Event) -> None:
        data = event.data
        await self.notify(
            "🚨 KILL SWITCH ACTIVATED",
            f"All trading has been stopped.\n{data.get('reason', '')}",
            "error",
        )

    # ─── Stats ────────────────────────────────────────────────────────────

    def get_stats(self) -> dict[str, Any]:
        return {
            "notifiers": len(self._notifiers),
            "enabled": sum(1 for n in self._notifiers if n.enabled),
            "channels": [n.name for n in self._notifiers],
        }
