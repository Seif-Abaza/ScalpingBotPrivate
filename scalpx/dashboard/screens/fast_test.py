"""Fast Test screen."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Input, Label, Log, Rule, Select, Static
from textual import on


class FastTestScreen(Vertical):

    def __init__(self, engine: Any = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.engine = engine

    def compose(self) -> ComposeResult:
        yield Label("Fast Test \u2014 Manual Order Execution", classes="section-title")
        yield Static(
            "Use this to verify buy/sell orders work correctly before running the bot.",
        )

        yield Rule()

        yield Label("Quick Order", classes="section-title")
        with Horizontal(id="fast-order-form"):
            with Vertical():
                yield Label("Symbol:")
                yield Input(value="BTCUSDT", id="ft-symbol")
            with Vertical():
                yield Label("Side:")
                yield Select(
                    [("BUY", "buy"), ("SELL", "sell")],
                    id="ft-side", value="buy",
                )
            with Vertical():
                yield Label("Order Type:")
                yield Select(
                    [("Market", "market"), ("Limit", "limit")],
                    id="ft-type", value="market",
                )
            with Vertical():
                yield Label("Amount:")
                yield Input(value="0.001", id="ft-amount")
            with Vertical():
                yield Label("Price (limit):")
                yield Input(value="", id="ft-price", placeholder="Market")
            with Vertical():
                yield Label(" ")
                yield Button("SEND ORDER", id="btn-send-order", variant="success")

        yield Rule()

        yield Label("Current Ticker", classes="section-title")
        with Horizontal():
            yield Static("Symbol: ---", id="ft-ticker-symbol")
            yield Static("Bid: ---", id="ft-ticker-bid")
            yield Static("Ask: ---", id="ft-ticker-ask")
            yield Static("Last: ---", id="ft-ticker-last")
            yield Static("Spread: ---", id="ft-ticker-spread")
            yield Button("Refresh", id="btn-refresh-ticker")

        yield Rule()

        yield Label("Order Log", classes="section-title")
        yield Log(id="ft-log", highlight=True, max_lines=500)

        yield Rule()

        yield Label("Open Orders", classes="section-title")
        yield DataTable(id="ft-orders-table")
        with Horizontal():
            yield Button("Cancel All Orders", id="btn-ft-cancel-all", variant="error")
            yield Button("Refresh Orders", id="btn-ft-refresh-orders", variant="default")

    def on_mount(self) -> None:
        table = self.query_one("#ft-orders-table", DataTable)
        table.add_columns("ID", "Symbol", "Side", "Type", "Amount", "Price", "Status")
        self._log("Fast Test screen ready. Configure and send test orders.")

    def _log(self, message: str) -> None:
        try:
            log_widget = self.query_one("#ft-log", Log)
            log_widget.write_line(message)
        except Exception:
            pass

    @on(Button.Pressed, "#btn-refresh-ticker")
    async def refresh_ticker(self) -> None:
        if not self.engine or not self.engine._exchange:
            self._log("ERROR: Engine not connected")
            return

        symbol = self.query_one("#ft-symbol", Input).value
        try:
            ticker = await self.engine._exchange.get_ticker(symbol)
            self.query_one("#ft-ticker-symbol", Static).update(f"Symbol: {symbol}")
            self.query_one("#ft-ticker-bid", Static).update(f"Bid: {ticker.bid:.2f}")
            self.query_one("#ft-ticker-ask", Static).update(f"Ask: {ticker.ask:.2f}")
            self.query_one("#ft-ticker-last", Static).update(f"Last: {ticker.last:.2f}")
            self.query_one("#ft-ticker-spread", Static).update(
                f"Spread: {ticker.spread_percent:.4f}%"
            )
            self._log(
                f"TICKER {symbol}: bid={ticker.bid:.2f} "
                f"ask={ticker.ask:.2f} last={ticker.last:.2f}"
            )
        except Exception as e:
            self._log(f"ERROR fetching ticker: {e}")

    @on(Button.Pressed, "#btn-send-order")
    async def send_order(self) -> None:
        if not self.engine or not self.engine._exchange:
            self._log("ERROR: Engine not connected")
            return

        from scalpx.core.types import OrderRequest, OrderSide, OrderType

        symbol = self.query_one("#ft-symbol", Input).value
        side_str = str(self.query_one("#ft-side", Select).value)
        type_str = str(self.query_one("#ft-type", Select).value)
        amount = float(self.query_one("#ft-amount", Input).value)
        price_str = self.query_one("#ft-price", Input).value

        side = OrderSide.BUY if side_str == "buy" else OrderSide.SELL
        order_type = OrderType.MARKET if type_str == "market" else OrderType.LIMIT
        price = float(price_str) if price_str else None

        request = OrderRequest(
            symbol=symbol,
            side=side,
            order_type=order_type,
            amount=amount,
            price=price,
            strategy="fast_test",
            reason="Manual test order",
            reason_code="MANUAL_TEST",
        )

        self._log(
            f"Sending {side.value.upper()} {order_type.value}: "
            f"{symbol} x{amount} @ {price or 'market'}"
        )

        try:
            order = await self.engine._exchange.place_order(request)
            self._log(f"ORDER PLACED: id={order.id} status={order.status.value}")
            self._log(
                f"  {order.symbol} | {order.side.value} | "
                f"amt={order.amount} | price={order.price}"
            )
            await self._refresh_orders()
        except Exception as e:
            self._log(f"ORDER FAILED: {e}")

    @on(Button.Pressed, "#btn-ft-refresh-orders")
    async def _refresh_orders(self) -> None:
        if not self.engine or not self.engine._exchange:
            return

        try:
            orders = await self.engine._exchange.get_open_orders()
            table = self.query_one("#ft-orders-table", DataTable)
            table.clear()
            for o in orders:
                table.add_row(
                    o.id[:16], o.symbol,
                    o.side.value if o.side else "",
                    o.order_type.value if o.order_type else "",
                    f"{o.amount:.4f}",
                    f"{o.price:.2f}" if o.price else "market",
                    o.status.value if o.status else "",
                )
            self._log(f"Found {len(orders)} open orders")
        except Exception as e:
            self._log(f"Error refreshing orders: {e}")

    @on(Button.Pressed, "#btn-ft-cancel-all")
    async def cancel_all(self) -> None:
        if not self.engine or not self.engine._exchange:
            return
        symbol = self.query_one("#ft-symbol", Input).value
        try:
            result = await self.engine._exchange.cancel_all_orders(symbol)
            self._log(f"Cancel all for {symbol}: {'success' if result else 'failed'}")
            await self._refresh_orders()
        except Exception as e:
            self._log(f"Cancel all failed: {e}")