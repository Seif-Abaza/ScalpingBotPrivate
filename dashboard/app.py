"""Main Textual TUI application."""

from __future__ import annotations

import asyncio
from typing import Any

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import (
    Button, DataTable, Footer, Header, Label, Log, ProgressBar,
    RichLog, Static, TabbedContent, TabPane, Input, Select, Checkbox,
    Collapsible, Rule, Sparkline,
)
from textual import on, work
from textual.css.query import DOMQuery

from scalpx.dashboard.screens.home import HomeScreen
from scalpx.dashboard.screens.trading import TradingScreen
from scalpx.dashboard.screens.strategies import StrategiesScreen
from scalpx.dashboard.screens.risk import RiskScreen
from scalpx.dashboard.screens.backtest import BacktestScreen
from scalpx.dashboard.screens.logs import LogsScreen
from scalpx.dashboard.screens.fast_test import FastTestScreen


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

    .status-bar {
        dock: bottom;
        height: 1;
        background: #12121a;
        color: #6666aa;
        padding: 0 2;
    }

    DataTable {
        background: #0d0d15;
    }

    .profit {
        color: #00ff88;
    }

    .loss {
        color: #ff4444;
    }

    .warning {
        color: #ffaa00;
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

    Collapsible {
        background: #12121a;
        border: tall #2a2a3a;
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
        Binding("1", "show_home", "Home"),
        Binding("2", "show_trading", "Trading"),
        Binding("3", "show_strategies", "Strategies"),
        Binding("4", "show_risk", "Risk"),
        Binding("5", "show_backtest", "Backtest"),
        Binding("6", "show_fast_test", "Fast Test"),
        Binding("7", "show_logs", "Logs"),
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
                Static("─" * 28, classes="sidebar-btn"),
                Button("Start Bot", id="btn-start", classes="sidebar-btn success"),
                Button("Stop Bot", id="btn-stop", classes="sidebar-btn error"),
                id="sidebar",
            )
            with Container(id="main-content"):
                yield TabbedContent(
                    TabPane("Dashboard", HomeScreen(self.engine), id="tab-home"),
                    TabPane("Trading", TradingScreen(self.engine), id="tab-trading"),
                    TabPane("Strategies", StrategiesScreen(self.engine), id="tab-strategies"),
                    TabPane("Risk", RiskScreen(self.engine), id="tab-risk"),
                    TabPane("Backtest", BacktestScreen(self.engine), id="tab-backtest"),
                    TabPane("Fast Test", FastTestScreen(self.engine), id="tab-fast-test"),
                    TabPane("Logs", LogsScreen(self.engine), id="tab-logs"),
                    id="tabs",
                )
        yield Footer()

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
            tabs = self.query_one("#tabs", TabbedContent)
            tabs.active = tab_map[btn_id]

            # Update active button style
            for bid in tab_map:
                btn = self.query_one(f"#{bid}", Button)
                btn.remove_class("active")
            event.button.add_class("active")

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