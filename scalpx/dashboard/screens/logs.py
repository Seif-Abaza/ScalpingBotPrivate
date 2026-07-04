"""Logs screen."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Label, Log, Select
from textual import on


class LogsScreen(Vertical):

    def __init__(self, engine: Any = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.engine = engine
        self._seen_count = 0

    def compose(self) -> ComposeResult:
        yield Label("Live Logs", classes="section-title")

        with Horizontal():
            yield Select(
                [
                    ("All", "all"),
                    ("Orders", "orders"),
                    ("Strategy", "strategy"),
                    ("Exchange", "exchange"),
                    ("Risk", "risk"),
                    ("Performance", "performance"),
                ],
                id="log-filter", value="all",
            )
            yield Button("Clear", id="btn-clear-log", variant="default")

        yield Log(id="main-log", highlight=True, max_lines=2000)

    def on_mount(self) -> None:
        self.set_interval(2.0, self._poll_events)

    def _poll_events(self) -> None:
        if not self.engine:
            return

        try:
            log_widget = self.query_one("#main-log", Log)
            filter_val = str(self.query_one("#log-filter", Select).value)

            events = self.engine.event_bus.get_history(limit=100)
            new_events = events[self._seen_count:]
            self._seen_count = len(events)

            for event in new_events:
                event_type = event.event_type.value
                if filter_val != "all":
                    if filter_val == "orders" and "order" not in event_type and "fill" not in event_type:
                        continue
                    if filter_val == "strategy" and "strategy" not in event_type and "signal" not in event_type:
                        continue
                    if filter_val == "exchange" and "ticker" not in event_type and "ohlcv" not in event_type:
                        continue
                    if filter_val == "risk" and "risk" not in event_type:
                        continue

                line = f"[{event.timestamp.strftime('%H:%M:%S')}] {event_type}: {event.data or ''}"
                log_widget.write_line(line)
        except Exception:
            pass

    @on(Button.Pressed, "#btn-clear-log")
    def clear_log(self) -> None:
        try:
            self.query_one("#main-log", Log).clear()
            self._seen_count = 0
        except Exception:
            pass