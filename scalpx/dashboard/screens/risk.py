"""Risk management screen."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Grid, Horizontal, Vertical
from textual.widgets import Button, DataTable, Input, Label, Rule, Static
from textual import on


class RiskScreen(Vertical):

    def __init__(self, engine: Any = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.engine = engine

    def compose(self) -> ComposeResult:
        yield Label("Risk Management", classes="section-title")

        with Grid(id="risk-grid"):
            with Vertical():
                yield Label("Kill Switch")
                yield Static("INACTIVE", id="kill-status")
                yield Button("Activate Kill Switch", id="btn-kill", variant="error")
                yield Button("Deactivate", id="btn-unkill", variant="default")
            with Vertical():
                yield Label("Daily P&L")
                yield Static("$0.00", id="risk-daily-pnl")
            with Vertical():
                yield Label("Consecutive Losses")
                yield Static("0", id="risk-consec-losses")
            with Vertical():
                yield Label("Hourly Loss")
                yield Static("$0.00", id="risk-hourly-loss")
            with Vertical():
                yield Label("Max Daily Loss %")
                yield Static("5.0%", id="risk-max-daily")
            with Vertical():
                yield Label("Max Position Size")
                yield Static("$1000", id="risk-max-pos")

        yield Rule()

        yield Label("Risk Parameters", classes="section-title")
        with Vertical():
            with Horizontal():
                yield Label("Max Leverage:")
                yield Input(id="risk-max-lev", value="10")
                yield Label("Max Open Positions:")
                yield Input(id="risk-max-positions", value="5")
            with Horizontal():
                yield Label("Max Spread %:")
                yield Input(id="risk-max-spread", value="0.3")
                yield Label("Position Timeout (min):")
                yield Input(id="risk-timeout", value="120")
            yield Button("Update Risk Parameters", id="btn-update-risk")

        yield Rule()

        yield Label("Circuit Breaker", classes="section-title")
        yield DataTable(id="circuit-breaker-table")

    def on_mount(self) -> None:
        table = self.query_one("#circuit-breaker-table", DataTable)
        table.add_columns("Parameter", "Value", "Status")
        table.add_row("Max Consecutive Losses", "5", "OK")
        table.add_row("Cooldown (minutes)", "60", "OK")
        table.add_row("Max Hourly Loss %", "3.0%", "OK")

        self.set_interval(2.0, self._refresh)

    def _refresh(self) -> None:
        if not self.engine or not self.engine._risk_manager:
            return
        try:
            rm = self.engine._risk_manager
            status = rm.get_status()
            self.query_one("#kill-status", Static).update(
                "ACTIVE" if status["kill_switch"] else "INACTIVE"
            )
            self.query_one("#risk-daily-pnl", Static).update(f"${status['daily_pnl']:+.2f}")
            self.query_one("#risk-consec-losses", Static).update(
                str(status["consecutive_losses"])
            )
            self.query_one("#risk-hourly-loss", Static).update(
                f"${status['hourly_loss_total']:.2f}"
            )
        except Exception:
            pass

    @on(Button.Pressed, "#btn-kill")
    async def activate_kill(self) -> None:
        if self.engine and self.engine._risk_manager:
            await self.engine._risk_manager.activate_kill_switch()
            self.notify("KILL SWITCH ACTIVATED", severity="error")

    @on(Button.Pressed, "#btn-unkill")
    def deactivate_kill(self) -> None:
        if self.engine and self.engine._risk_manager:
            self.engine._risk_manager.deactivate_kill_switch()
            self.notify("Kill switch deactivated")