"""Strategies management screen."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Input, Label, Rule, Select, Static
from textual import on

from scalpx.strategies.registry import register_all_strategies
from scalpx.core.registry import registry


class StrategiesScreen(Vertical):

    def __init__(self, engine: Any = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.engine = engine

    def compose(self) -> ComposeResult:
        yield Label("Strategy Management", classes="section-title")

        with Horizontal():
            yield Button("Refresh", id="btn-refresh-strats", variant="primary")
            yield Button("Run Active", id="btn-run-strat", variant="success")
            yield Button("Stop Active", id="btn-stop-strat", variant="error")

        yield Rule()

        yield Label("Available Strategies", classes="section-title")
        yield DataTable(id="strategies-table")

        yield Rule()

        yield Label("Add / Switch Strategy", classes="section-title")
        with Horizontal(id="strat-form"):
            with Vertical():
                yield Label("Strategy:")
                yield Select([], id="strat-select")
            with Vertical():
                yield Label("Parameters (YAML):")
                yield Input(value="{}", id="strat-params", placeholder='{"period": 14}')
            with Vertical():
                yield Label(" ")
                yield Button("Apply & Start", id="btn-apply-strat", variant="success")

        yield Rule()

        yield Label("Custom Strategy Builder", classes="section-title")
        with Vertical():
            yield Label("Composite Operator:")
            yield Select(
                [("AND", "AND"), ("OR", "OR")],
                id="composite-op", value="AND",
            )
            yield Label("Sub-strategies (comma separated):")
            yield Input(
                id="composite-strats", placeholder="ema_cross, rsi, macd",
            )
            yield Button("Create Composite", id="btn-create-composite")

    def on_mount(self) -> None:
        table = self.query_one("#strategies-table", DataTable)
        table.add_columns("Name", "Description", "Status", "Parameters")

        register_all_strategies()

        strat_select = self.query_one("#strat-select", Select)
        strategies = registry.list_strategies()
        strat_select.set_options([(s, s) for s in strategies])

        self._refresh_table()

    def _refresh_table(self) -> None:
        table = self.query_one("#strategies-table", DataTable)
        table.clear()
        strategies = registry.list_strategies()
        active = self.engine.config.get("strategy", {}).get("active", "") if self.engine else ""

        for name in strategies:
            status = "ACTIVE" if name == active else "available"
            strat_cls = registry.get_strategy(name)
            table.add_row(
                name, getattr(strat_cls, "description", ""), status, "",
            )

    @on(Button.Pressed, "#btn-refresh-strats")
    def on_refresh_strategies(self) -> None:
        """Handle Refresh button press — do NOT name this 'refresh'."""
        self._refresh_table()

    @on(Button.Pressed, "#btn-apply-strat")
    async def apply_strategy(self) -> None:
        import yaml
        strat_select = self.query_one("#strat-select", Select)
        params_input = self.query_one("#strat-params", Input)

        name = strat_select.value
        if name is None or name == Select.BLANK:
            self.notify("Select a strategy first", severity="warning")
            return

        try:
            params = yaml.safe_load(params_input.value) or {}
        except Exception:
            params = {}

        if self.engine:
            self.engine.config.setdefault("strategy", {})["active"] = str(name)
            self.engine.config["strategy"][str(name)] = {**params, "enabled": True}

            from scalpx.strategies.base import load_strategy
            self.engine._strategy = load_strategy(
                str(name), params, self.engine.event_bus,
                self.engine._exchange, self.engine._risk_manager,
            )
            self.notify(f"Strategy switched to: {name}")

        self._refresh_table()

    @on(Button.Pressed, "#btn-create-composite")
    async def create_composite(self) -> None:
        op_select = self.query_one("#composite-op", Select)
        strats_input = self.query_one("#composite-strats", Input)

        sub_names = [s.strip() for s in strats_input.value.split(",") if s.strip()]

        if not sub_names:
            self.notify("Enter at least one strategy name", severity="warning")
            return

        params = {
            "operator": str(op_select.value),
            "strategies": [{"name": s, "params": {}} for s in sub_names],
        }

        if self.engine:
            self.engine.config.setdefault("strategy", {})["active"] = "composite"
            self.engine.config["strategy"]["composite"] = params

            from scalpx.strategies.base import load_strategy
            self.engine._strategy = load_strategy(
                "composite", params, self.engine.event_bus,
                self.engine._exchange, self.engine._risk_manager,
            )
            self.notify(
                f"Composite strategy created: "
                f"{op_select.value}({', '.join(sub_names)})"
            )

        self._refresh_table()

    @on(Button.Pressed, "#btn-run-strat")
    def run_strategy(self) -> None:
        if self.engine and self.engine._strategy:
            self.engine._strategy.start()
            self.notify("Strategy started")

    @on(Button.Pressed, "#btn-stop-strat")
    def stop_strategy(self) -> None:
        if self.engine and self.engine._strategy:
            self.engine._strategy.stop()
            self.notify("Strategy stopped")