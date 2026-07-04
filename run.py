#!/usr/bin/env python3
"""SCALPX v3.0 — Main entry point."""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

import click

from scalpx.utils.helpers import load_config, setup_signal_handlers
from scalpx.logging.setup import setup_logging


@click.group()
@click.option("--config", "-c", default="config/default.yaml", help="Config file path")
@click.pass_context
def cli(ctx: click.Context, config: str) -> None:
    """SCALPX — Professional Modular Scalping Framework."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config
    ctx.obj["config"] = load_config(config)
    setup_logging(ctx.obj["config"].get("logging", {}))


@cli.command()
@click.pass_context
def trade(ctx: click.Context) -> None:
    """Start live/dry-run trading."""
    config = ctx.obj["config"]
    logger = logging.getLogger("scalpx.main")

    async def _run():
        from scalpx.core.engine import TradingEngine

        engine = TradingEngine(config)
        setup_signal_handlers(engine)

        try:
            await engine.initialize()
            logger.info("Starting trading engine...")
            await engine.start()

            # Keep running until stopped
            while engine.running:
                await asyncio.sleep(1)

        except KeyboardInterrupt:
            logger.info("Interrupted by user")
        finally:
            await engine.stop()

    asyncio.run(_run())


@cli.command()
@click.pass_context
def tui(ctx: click.Context) -> None:
    """Launch the Textual TUI dashboard."""
    config = ctx.obj["config"]

    from scalpx.dashboard.app import run_tui
    from scalpx.core.engine import TradingEngine

    engine = TradingEngine(config)

    async def _init_engine():
        try:
            await engine.initialize()
        except Exception as e:
            logging.getLogger("scalpx.main").warning(
                "Engine initialization incomplete: %s (some features may be limited)", e
            )

    # Initialize engine in background
    loop = asyncio.new_event_loop()
    loop.run_until_complete(_init_engine())

    run_tui(engine)


@cli.command()
@click.option("--strategy", "-s", default="ema_cross", help="Strategy name")
@click.option("--symbol", default="BTCUSDT", help="Symbol")
@click.option("--timeframe", "-t", default="5m", help="Timeframe")
@click.option("--capital", type=float, default=10000, help="Initial capital")
@click.pass_context
def backtest(ctx: click.Context, strategy: str, symbol: str, timeframe: str, capital: float) -> None:
    """Run a backtest."""
    import asyncio
    config = ctx.obj["config"]

    async def _run():
        from scalpx.exchange.factory import ExchangeFactory
        from scalpx.strategies.base import load_strategy
        from scalpx.backtest.engine import BacktestEngine
        from scalpx.core.events import EventBus

        logger = logging.getLogger("scalpx.backtest")
        event_bus = EventBus()

        exchange = ExchangeFactory.create(config.get("exchange", {}))
        await exchange.initialize()

        logger.info("Fetching %s %s data...", symbol, timeframe)
        ohlcv = await exchange.get_ohlcv(symbol, timeframe, 1000)

        import pandas as pd
        df = pd.DataFrame({
            "timestamp": [c.timestamp for c in ohlcv],
            "open": [c.open for c in ohlcv],
            "high": [c.high for c in ohlcv],
            "low": [c.low for c in ohlcv],
            "close": [c.close for c in ohlcv],
            "volume": [c.volume for c in ohlcv],
        })

        strat = load_strategy(strategy, config.get("strategy", {}).get(strategy, {}), event_bus, exchange, None)

        bt = BacktestEngine({
            "initial_capital": capital,
            "commission_percent": 0.06,
            "slippage_percent": 0.01,
        })

        report = await bt.run(strat, {symbol: df}, [symbol])

        click.echo("\n" + "=" * 60)
        click.echo(f"  BACKTEST RESULTS — {strategy} on {symbol}")
        click.echo("=" * 60)
        click.echo(f"  Total Trades:     {report.total_trades}")
        click.echo(f"  Win Rate:         {report.win_rate:.1f}%")
        click.echo(f"  Total P&L:        ${report.total_pnl:+.2f}")
        click.echo(f"  Return:           {report.total_return_pct:+.2f}%")
        click.echo(f"  Sharpe Ratio:     {report.sharpe_ratio:.2f}")
        click.echo(f"  Sortino Ratio:    {report.sortino_ratio:.2f}")
        click.echo(f"  Max Drawdown:     ${report.max_drawdown:.2f} ({report.max_drawdown_pct:.1f}%)")
        click.echo(f"  Profit Factor:    {report.profit_factor:.2f}")
        click.echo(f"  Expectancy:       ${report.expectancy:.2f}")
        click.echo(f"  Max Win Streak:   {report.max_consecutive_wins}")
        click.echo(f"  Max Loss Streak:  {report.max_consecutive_losses}")
        click.echo("=" * 60)

        await exchange.close()

    asyncio.run(_run())


@cli.command()
@click.pass_context
def status(ctx: click.Context) -> None:
    """Show configuration status."""
    config = ctx.obj["config"]

    click.echo("\n" + "=" * 50)
    click.echo("  SCALPX v3.0 Configuration")
    click.echo("=" * 50)
    click.echo(f"  Exchange:    {config.get('exchange', {}).get('id', 'N/A')}")
    click.echo(f"  Testnet:     {config.get('exchange', {}).get('testnet', True)}")
    click.echo(f"  Symbols:     {config.get('trading', {}).get('symbols', [])}")
    click.echo(f"  Timeframes:  {config.get('trading', {}).get('timeframes', [])}")
    click.echo(f"  Leverage:    {config.get('trading', {}).get('leverage', 1)}x")
    click.echo(f"  Strategy:    {config.get('strategy', {}).get('active', 'N/A')}")
    click.echo(f"  Dry Run:     {config.get('trading', {}).get('dry_run', True)}")
    click.echo(f"  Investment:  {config.get('investment', {}).get('mode', 'fixed')}")
    click.echo("=" * 50 + "\n")


if __name__ == "__main__":
    cli()