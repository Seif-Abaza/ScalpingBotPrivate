"""Entry point for running the trading engine."""

from __future__ import annotations

import asyncio
import logging

from scalpx.core.engine import TradingEngine
from scalpx.indicators import IndicatorEngine
from scalpx.strategies.registry import build_strategy
from scalpx.exchange.factory import ExchangeFactory
from scalpx.logging_config import setup_logging
from config.loader import load_config

log = logging.getLogger("scalpx")


async def _run_engine() -> None:
    """Run the trading engine in an async context."""
    log.debug("ENTER _run_engine")
    config = load_config()

    log.info("SCALPX Engine starting...")
    log.info(
        "STATE: config loaded - exchange=%s, symbols=%s, timeframe=%s",
        config.exchange.id,
        config.trading.symbols,
        config.trading.timeframe,
    )
    log.debug(
        "ENTER _run_engine | exchange=%s symbols=%s timeframe=%s",
        config.exchange.id,
        config.trading.symbols,
        config.trading.timeframe,
    )

    # Create engine
    engine = TradingEngine(config)
    log.debug("ENTER _run_engine | engine created: %s", type(engine).__name__)

    # Create and set exchange
    log.info("Creating exchange: %s (sandbox=%s)", config.exchange.id, config.exchange.sandbox)
    log.debug(
        "ENTER _run_engine | ExchangeFactory.create id=%s sandbox=%s trading_mode=%s",
        config.exchange.id,
        config.exchange.sandbox,
        config.exchange.trading_mode,
    )
    exchange = ExchangeFactory.create(
        exchange_id=config.exchange.id,
        api_key=config.exchange.api_key,
        api_secret=config.exchange.api_secret,
        sandbox=config.exchange.sandbox,
        trading_mode=config.exchange.trading_mode,
    )
    log.debug("EXIT _run_engine | exchange created: %s", type(exchange).__name__)
    engine.set_exchange(exchange)
    log.debug("ENTER _run_engine | exchange set on engine")

    # Create and set indicator engine
    indicator_engine = IndicatorEngine()
    engine.set_indicator_engine(indicator_engine)
    log.debug("ENTER _run_engine | indicator_engine set on engine")
    log.info("STATE: indicator_engine initialized")

    # Load strategies
    strategies = {}
    enabled_count = 0
    for strat_cfg in config.strategies:
        if strat_cfg.get("enabled", False):
            enabled_count += 1
            strat = build_strategy(strat_cfg)
            log.debug("ENTER _run_engine | built strategy: %s", strat_cfg.get("id", "unknown"))
            symbol = config.trading.symbols[0] if config.trading.symbols else "BTC/USDT"
            if symbol not in strategies:
                strategies[symbol] = []
            strategies[symbol].append(strat)
    engine.set_strategies(strategies)
    log.debug(
        "ENTER _run_engine | strategies set: %d enabled, symbols=%s",
        enabled_count,
        list(strategies.keys()),
    )
    log.info(
        "STATE: loaded %d strategies: %s",
        enabled_count,
        [s.get("id") for s in config.strategies if s.get("enabled", False)],
    )

    try:
        await engine.start()
        log.debug("EXIT _run_engine | engine.start() returned")
        log.info("Engine running, press Ctrl+C to stop")
        # Keep running until stopped
        while engine.is_running:
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        log.debug("EXIT _run_engine | CancelledError — shutting down")
        log.info("Shutting down...")
    finally:
        await engine.stop()
        log.debug("EXIT _run_engine | engine.stop() called in finally")


def main() -> None:
    """Run the trading engine."""
    setup_logging()
    log.debug("ENTER main")
    try:
        asyncio.run(_run_engine())
        log.debug("EXIT main | asyncio.run returned normally")
    except KeyboardInterrupt:
        log.debug("EXIT main | KeyboardInterrupt")
        log.info("Interrupted")
    except Exception as e:
        log.debug("EXIT main | Exception: %s: %s", type(e).__name__, e)
        log.error("Engine stopped due to error: %s", e)


if __name__ == "__main__":
    main()
