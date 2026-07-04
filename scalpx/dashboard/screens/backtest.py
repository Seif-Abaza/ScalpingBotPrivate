"""Backtest screen."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Grid, Horizontal, Vertical
from textual.widgets import Button, DataTable, Input, Label, ProgressBar, Rule, Select, Static
from textual import on


class BacktestScreen(Vertical):

    def __init__(self, engine: Any = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.engine = engine

    def compose(self) -> ComposeResult:
        yield Label("Backtesting", classes="section-title")

        with Horizontal(id="backtest-form"):
            with Vertical():
                yield Label("Strategy:")
                yield Select(
                    [
                        ("EMA Cross", "ema_cross"), ("MACD", "macd"), ("RSI", "rsi"),
                        ("Bollinger", "bollinger"), ("SuperTrend", "supertrend"),
                        ("Breakout", "breakout"), ("Mean Reversion", "mean_reversion"),
                        ("Volume Spike", "volume_spike"), ("ATR Breakout", "atr_breakout"),
                        ("Percentage Trigger", "percentage_trigger"),
                    ],
                    id="bt-strategy", value="ema_cross",
                )
            with Vertical():
                yield Label("Symbol:")
                yield Input(value="BTCUSDT", id="bt-symbol")
            with Vertical():
                yield Label("Timeframe:")
                yield Select(
                    [("1m", "1m"), ("5m", "5m"), ("15m", "15m"), ("1h", "1h")],
                    id="bt-timeframe", value="5m",
                )
            with Vertical():
                yield Label("Capital:")
                yield Input(value="10000", id="bt-capital")
            with Vertical():
                yield Label(" ")
                yield Button("Run Backtest", id="btn-run-bt", variant="success")

        yield Label("Progress:")
        yield ProgressBar(id="bt-progress", total=100)

        yield Rule()

        yield Label("Results", classes="section-title")
        with Grid(id="bt-results-grid"):
            with Vertical():
                yield Label("Total Trades")
                yield Static("---", id="bt-total-trades")
            with Vertical():
                yield Label("Win Rate")
                yield Static("---", id="bt-win-rate")
            with Vertical():
                yield Label("Total P&L")
                yield Static("---", id="bt-total-pnl")
            with Vertical():
                yield Label("Return %")
                yield Static("---", id="bt-return")
            with Vertical():
                yield Label("Sharpe")
                yield Static("---", id="bt-sharpe")
            with Vertical():
                yield Label("Max DD")
                yield Static("---", id="bt-drawdown")
            with Vertical():
                yield Label("Profit Factor")
                yield Static("---", id="bt-profit-factor")
            with Vertical():
                yield Label("Expectancy")
                yield Static("---", id="bt-expectancy")

        yield Rule()
        yield Label("Trade History", classes="section-title")
        yield DataTable(id="bt-trades-table")

    def on_mount(self) -> None:
        table = self.query_one("#bt-trades-table", DataTable)
        table.add_columns(
            "Symbol", "Side", "Entry", "Exit", "P&L", "P&L %", "Strategy", "Reason",
        )

    @on(Button.Pressed, "#btn-run-bt")
    async def run_backtest(self) -> None:
        from scalpx.backtest.engine import BacktestEngine
        from scalpx.strategies.base import load_strategy

        strategy_name = str(self.query_one("#bt-strategy", Select).value)
        symbol = self.query_one("#bt-symbol", Input).value
        timeframe = str(self.query_one("#bt-timeframe", Select).value)
        capital = float(self.query_one("#bt-capital", Input).value)

        progress = self.query_one("#bt-progress", ProgressBar)
        progress.progress = 10

        self.notify(f"Running backtest: {strategy_name} on {symbol}...")

        try:
            if self.engine and self.engine._exchange:
                ohlcv_list = await self.engine._exchange.get_ohlcv(symbol, timeframe, 500)
                if ohlcv_list:
                    import pandas as pd
                    df = pd.DataFrame({
                        "timestamp": [c.timestamp for c in ohlcv_list],
                        "open": [c.open for c in ohlcv_list],
                        "high": [c.high for c in ohlcv_list],
                        "low": [c.low for c in ohlcv_list],
                        "close": [c.close for c in ohlcv_list],
                        "volume": [c.volume for c in ohlcv_list],
                    })

                    progress.progress = 30

                    strat = load_strategy(
                        strategy_name, {},
                        self.engine.event_bus, self.engine._exchange,
                        self.engine._risk_manager,
                    )

                    progress.progress = 50

                    bt_engine = BacktestEngine({
                        "initial_capital": capital,
                        "commission_percent": 0.06,
                        "slippage_percent": 0.01,
                    })
                    report = await bt_engine.run(strat, {symbol: df}, [symbol])

                    progress.progress = 90

                    self.query_one("#bt-total-trades", Static).update(str(report.total_trades))
                    self.query_one("#bt-win-rate", Static).update(f"{report.win_rate:.1f}%")
                    self.query_one("#bt-total-pnl", Static).update(f"${report.total_pnl:+.2f}")
                    self.query_one("#bt-return", Static).update(f"{report.total_return_pct:+.2f}%")
                    self.query_one("#bt-sharpe", Static).update(f"{report.sharpe_ratio:.2f}")
                    self.query_one("#bt-drawdown", Static).update(
                        f"${report.max_drawdown:.2f} ({report.max_drawdown_pct:.1f}%)"
                    )
                    self.query_one("#bt-profit-factor", Static).update(
                        f"{report.profit_factor:.2f}"
                    )
                    self.query_one("#bt-expectancy", Static).update(
                        f"${report.expectancy:.2f}"
                    )

                    table = self.query_one("#bt-trades-table", DataTable)
                    table.clear()
                    for t in report.trades:
                        table.add_row(
                            t.symbol, t.side.value,
                            f"{t.entry_price:.2f}", f"{t.exit_price:.2f}",
                            f"{t.pnl:+.2f}", f"{t.pnl_pct:+.2f}%",
                            t.strategy, t.reason_code,
                        )

                    progress.progress = 100
                    self.notify(
                        f"Done: {report.total_trades} trades, "
                        f"{report.total_return_pct:+.2f}% return"
                    )
            else:
                self.notify("Engine not connected.", severity="error")

        except Exception as e:
            self.notify(f"Backtest error: {e}", severity="error")
            progress.progress = 0