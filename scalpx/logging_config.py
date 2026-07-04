"""Centralized logging configuration for SCALPX."""

import logging
import os


def setup_logging(level: str | None = None) -> None:
    """Configure structured logging for all SCALPX modules.

    Args:
        level: Log level string (DEBUG, INFO, WARNING, ERROR).
               Falls back to SCALPX_LOG_LEVEL env var, then INFO.
    """
    if level is None:
        level = os.environ.get("SCALPX_LOG_LEVEL", "INFO").upper()

    log_level = getattr(logging, level, logging.INFO)

    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Quiet noisy third-party loggers
    for noisy in ("ccxt", "ccxt.async_support", "urllib3", "aiohttp"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
