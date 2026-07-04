"""Main Textual TUI application."""

from __future__ import annotations

import asyncio
from typing import Any

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.widgets import (
    Button, Footer, Header, Static, TabbedContent, TabPane,
)

from scalpx.dashboard.screens.home import HomeScreen
from scalpx.dashboard.screens.trading import TradingScreen
from scalpx.dashboard.screens.strategies import StrategiesScreen
from scalpx.dashboard.screens.risk import RiskScreen
from scalpx.dashboard.screens.backtest import BacktestScreen
from scalpx.dashboard.screens.fast_test import FastTestScreen
from scalpx.dashboard.screens.logs import LogsScreen


class SCALPXApp(App):
    """SCALPX Professional Trading Dashboard TUI."""

    TITLE = "SCALPX v3.0 — Professional Scalping Framework"
    SUB_TITLE = "Bybit Edition"

    CSS = """
    Screen {
        background: #0a0a0f;
    }

    #sidebar {
        width: 30;
        background: #12121a;
        border-right: tall #2a2a3a;
        padding: 1 0;
    }

    .sidebar-btn {
        width: 100%;
        height: 3;
        background: transparent;
        color: #8888aa;
        border: none;
        text-align: left;
        padding: 0 2;
    }

    .sidebar-btn:hover {
        background: #1a1a2e;
        color: #e0e0ff;
    }

    .sidebar-btn.active {
        background: #1a1a3e;
        color: #7b68ee;
        border-left: thick #7b68ee;
    }

    #main-content {
        width: 1fr;
        padding: 0 1;
    }

    .section-title {
        text-style: bold;
        color: #7b68ee;
        margin: 1 0;
    }

    DataTable {
        background: #0d0d15;
    }

    Log {
        background: #0d0d15;
        border: tall #2a2a3a;
        color: #ccccdd;
    }

    Input {
        background: #1a1a2e;
        color: #e0e0ff;
        border: tall #2a2a3a;
    }

    Button {
        background: #1a1a3e;
        color: #e0e0ff;
        border: tall #3a3a5a;
    }

    Button:hover {
        background: #2a2a5e;
    }

    Button.success {
        background: #003322;
        color: #00ff88;
    }

    Button.error {
        background: #330022;
        color: #ff4444;
    }

    TabbedContent {
        background: #0a0a0f;
    }

    TabPane {
        background: #0a0a0f;
    }

    .-tab-active {
        background: #1a1a3e;
        color: #7b68ee;
    }

    #investment-form {
        height: auto;
        padding: 1;
        background: #12121a;
        border: tall #2a2a3a;
        margin: 1 0;
    }
    """

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("1", "switch_tab('tab-home')", "Home", show=False),
        Binding("2", "switch_tab('tab-trading')", "Trading", show=False),
        Binding("3", "switch_tab('tab-strategies')", "Strategies", show=False),
        Binding("4", "switch_tab('tab-risk')", "Risk", show=False),
        Binding("5", "switch_tab('tab-backtest')", "Backtest", show=False),
        Binding("6", "switch_tab('tab-fast-test')", "Fast Test", show=False),
        Binding("7", "switch_tab('tab-logs')", "Logs", show=False),
    ]

    def __init__(self, engine: Any = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.engine = engine

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            yield Vertical(
                Button("Dashboard", id="btn-home", classes="sidebar-btn active"),
                Button("Trading", id="btn-trading", classes="sidebar-btn"),
                Button("Strategies", id="btn-strategies", classes="sidebar-btn"),
                Button("Risk Mgmt", id="btn-risk", classes="sidebar-btn"),
                Button("Backtest", id="btn-backtest", classes="sidebar-btn"),
                Button("Fast Test", id="btn-fast-test", classes="sidebar-btn"),
                Button("Logs", id="btn-logs", classes="sidebar-btn"),
                Static("\u2500" * 28, classes="sidebar-btn"),
                Button("Start Bot", id="btn-start", classes="sidebar-btn success"),
                Button("Stop Bot", id="btn-stop", classes="sidebar-btn error"),
                id="sidebar",
            )
            with Container(id="main-content"):
                with TabbedContent(id="tabs", initial="tab-home"):
                    with TabPane("Dashboard", id="tab-home"):
                        yield HomeScreen(self.engine)
                    with TabPane("Trading", id="tab-trading"):
                        yield TradingScreen(self.engine)
                    with TabPane("Strategies", id="tab-strategies"):
                        yield StrategiesScreen(self.engine)
                    with TabPane("Risk", id="tab-risk"):
                        yield RiskScreen(self.engine)
                    with TabPane("Backtest", id="tab-backtest"):
                        yield BacktestScreen(self.engine)
                    with TabPane("Fast Test", id="tab-fast-test"):
                        yield FastTestScreen(self.engine)
                    with TabPane("Logs", id="tab-logs"):
                        yield LogsScreen(self.engine)
        yield Footer()

    def action_switch_tab(self, tab_id: str) -> None:
        """Switch to a tab by id."""
        try:
            tabs = self.query_one("#tabs", TabbedContent)
            tabs.active = tab_id
            self._update_sidebar(tab_id)
        except Exception:
            pass

    def _update_sidebar(self, active_tab: str) -> None:
        """Highlight the sidebar button that matches the active tab."""
        btn_map = {
            "tab-home": "btn-home",
            "tab-trading": "btn-trading",
            "tab-strategies": "btn-strategies",
            "tab-risk": "btn-risk",
            "tab-backtest": "btn-backtest",
            "tab-fast-test": "btn-fast-test",
            "tab-logs": "btn-logs",
        }
        for btn_id in btn_map.values():
            try:
                self.query_one(f"#{btn_id}", Button).remove_class("active")
            except Exception:
                pass
        active_btn = btn_map.get(active_tab)
        if active_btn:
            try:
                self.query_one(f"#{active_btn}", Button).add_class("active")
            except Exception:
                pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        tab_map = {
            "btn-home": "tab-home",
            "btn-trading": "tab-trading",
            "btn-strategies": "tab-strategies",
            "btn-risk": "tab-risk",
            "btn-backtest": "tab-backtest",
            "btn-fast-test": "tab-fast-test",
            "btn-logs": "tab-logs",
        }

        if btn_id in tab_map:
            self.action_switch_tab(tab_map[btn_id])
        elif btn_id == "btn-start":
            self._start_bot()
        elif btn_id == "btn-stop":
            self._stop_bot()

    def _start_bot(self) -> None:
        if self.engine:
            asyncio.create_task(self.engine.start())
            self.notify("Bot started!", severity="information")

    def _stop_bot(self) -> None:
        if self.engine:
            asyncio.create_task(self.engine.stop())
            self.notify("Bot stopped.", severity="warning")


def run_tui(engine: Any = None) -> None:
    """Run the TUI application."""
    app = SCALPXApp(engine=engine)
    app.run()