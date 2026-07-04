"""Home/Dashboard screen."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Grid, Horizontal, Vertical
from textual.widgets import DataTable, Label, Rule, Static


class HomeScreen(Vertical):
    """Main dashboard showing overview of the trading system."""

    def __init__(self, engine: Any = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.engine = engine

    def compose(self) -> ComposeResult:
        yield Label("System Overview", classes="section-title")

        with Grid(id="overview-grid"):
            with Vertical():
                yield Label("Status")
                yield Static("STOPPED", id="lbl-status")
            with Vertical():
                yield Label("Strategy")
                yield Static("---", id="lbl-strategy")
            with Vertical():
                yield Label("Balance")
                yield Static("---", id="lbl-balance")
            with Vertical():
                yield Label("Daily P&L")
                yield Static("---", id="lbl-daily-pnl")
            with Vertical():
                yield Label("Open Positions")
                yield Static("0", id="lbl-positions-count")
            with Vertical():
                yield Label("Open Orders")
                yield Static("0", id="lbl-orders-count")

        yield Rule()

        yield Label("Open Positions", classes="section-title")
        yield DataTable(id="positions-table")

        yield Rule()

        yield Label("Recent Signals", classes="section-title")
        yield DataTable(id="signals-table")

    def on_mount(self) -> None:
        table = self.query_one("#positions-table", DataTable)
        table.add_columns(
            "Symbol", "Side", "Size", "Entry", "Mark", "P&L", "P&L %", "Strategy",
        )

        sig_table = self.query_one("#signals-table", DataTable)
        sig_table.add_columns("Time", "Symbol", "Side", "Strategy", "Reason", "Price")

        self.set_interval(2.0, self._refresh)

    def _refresh(self) -> None:
        if not self.engine:
            return

        try:
            status = self.engine.get_status()
        except Exception:
            return

        self.query_one("#lbl-status", Static).update(
            "RUNNING" if status.get("running") else "STOPPED"
        )
        self.query_one("#lbl-strategy", Static).update(status.get("strategy", "---"))

        balance_text = " | ".join(
            f"{c}: {b:.2f}" for c, b in status.get("balances", {}).items()
        ) or "---"
        self.query_one("#lbl-balance", Static).update(balance_text)

        positions = status.get("positions", {})
        self.query_one("#lbl-positions-count", Static).update(str(len(positions)))

        table = self.query_one("#positions-table", DataTable)
        table.clear()
        for symbol, pos in positions.items():
            pnl = pos.get("pnl", 0)
            pnl_str = f"+{pnl:.2f}" if pnl >= 0 else f"{pnl:.2f}"
            table.add_row(
                symbol, pos.get("side", ""), str(pos.get("size", 0)),
                f"{pos.get('entry', 0):.2f}", f"{pos.get('mark', 0):.2f}",
                pnl_str, f"{pos.get('pnl_pct', 0):.2f}%", "",
            )