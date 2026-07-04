"""Trading screen."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Input, Label, Rule, Select, Static
from textual import on


class TradingScreen(Vertical):

    def __init__(self, engine: Any = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.engine = engine

    def compose(self) -> ComposeResult:
        yield Label("Investment Configuration", classes="section-title")

        with Horizontal(id="investment-form"):
            with Vertical():
                yield Label("Mode:")
                yield Select(
                    [("Fixed Amount", "fixed"), ("Percentage of Wallet", "percentage")],
                    id="invest-mode", value="fixed",
                )
            with Vertical():
                yield Label("Amount / %:")
                yield Input(value="100", id="invest-amount", placeholder="100")
            with Vertical():
                yield Label("Symbol:")
                yield Input(value="BTCUSDT", id="invest-symbol", placeholder="BTCUSDT")
            with Vertical():
                yield Label(" ")
                yield Button("Apply", id="btn-apply-invest", variant="primary")

        yield Rule()

        yield Label("Open Positions", classes="section-title")
        yield DataTable(id="trading-positions")

        yield Rule()

        yield Label("Open Orders", classes="section-title")
        yield DataTable(id="trading-orders")

        yield Rule()

        with Horizontal():
            yield Button("Close All Positions", id="btn-close-all", variant="error")
            yield Button("Cancel All Orders", id="btn-cancel-all", variant="warning")
            yield Button("Sync from Exchange", id="btn-sync", variant="primary")

    def on_mount(self) -> None:
        pos_table = self.query_one("#trading-positions", DataTable)
        pos_table.add_columns(
            "Symbol", "Side", "Size", "Entry", "Mark", "P&L",
            "Liq. Price", "Leverage", "Actions",
        )
        orders_table = self.query_one("#trading-orders", DataTable)
        orders_table.add_columns(
            "Symbol", "Side", "Type", "Amount", "Price", "Status", "ID",
        )
        self.set_interval(3.0, self._refresh)

    def _refresh(self) -> None:
        if not self.engine:
            return

        try:
            pos_table = self.query_one("#trading-positions", DataTable)
            pos_table.clear()
            for symbol, pos in self.engine.positions.items():
                pnl = pos.unrealized_pnl
                pos_table.add_row(
                    symbol, pos.side.value, f"{pos.size:.4f}",
                    f"{pos.entry_price:.2f}", f"{pos.mark_price:.2f}",
                    f"{pnl:+.2f}", f"{pos.liquidation_price:.2f}",
                    f"{pos.leverage}x", "Close",
                )

            orders_table = self.query_one("#trading-orders", DataTable)
            orders_table.clear()
            for oid, order in self.engine.open_orders.items():
                orders_table.add_row(
                    order.symbol,
                    order.side.value if order.side else "",
                    order.order_type.value if order.order_type else "",
                    f"{order.amount:.4f}",
                    f"{order.price:.2f}" if order.price else "market",
                    order.status.value if order.status else "",
                    order.id[:12],
                )
        except Exception:
            pass

    @on(Button.Pressed, "#btn-close-all")
    async def close_all(self) -> None:
        if self.engine:
            for pos in list(self.engine.positions.values()):
                await self.engine._position_manager.close_position(pos, "Manual close all")
            self.notify("Closing all positions...")

    @on(Button.Pressed, "#btn-cancel-all")
    async def cancel_all(self) -> None:
        if self.engine:
            for symbol in set(o.symbol for o in self.engine.open_orders.values()):
                await self.engine._order_manager.cancel_all(symbol)
            self.notify("All orders cancelled")