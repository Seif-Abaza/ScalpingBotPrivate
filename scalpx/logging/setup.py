"""Structured logging setup with separate log files."""

from __future__ import annotations

import logging
import logging.handlers
import os
from pathlib import Path


def setup_logging(
    level: str = "INFO",
    log_dir: str = "logs",
    files: dict[str, str] = None,
) -> None:
    """Configure structured logging with separate files for different concerns.

    Args:
        level: Root log level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        log_dir: Directory for log files.
        files: Dict mapping logger name → filename. Defaults:
            orders → orders.log
            errors → errors.log
            strategy → strategy.log
            exchange → exchange.log
            performance → performance.log
    """
    if files is None:
        files = {
            "scalpx.orders": "orders.log",
            "scalpx.errors": "errors.log",
            "scalpx.strategy": "strategy.log",
            "scalpx.exchange": "exchange.log",
            "scalpx.performance": "performance.log",
        }

    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # Root logger
    root = logging.getLogger("scalpx")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Console handler
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter(
        "%(asctime)s [SCALPX] %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))
    root.addHandler(console)

    # File handlers
    fmt = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s [%(filename)s:%(lineno)d] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    for logger_name, filename in files.items():
        try:
            logger = logging.getLogger(logger_name)
            logger.setLevel(getattr(logging, level.upper(), logging.INFO))

            filepath = log_path / filename
            handler = logging.handlers.RotatingFileHandler(
                filepath,
                maxBytes=10 * 1024 * 1024,  # 10 MB
                backupCount=5,
            )
            handler.setFormatter(fmt)
            logger.addHandler(handler)
        except Exception:
            pass  # Silently skip file handler setup errors to keep app running

    # Error file gets WARNING+
    error_logger = logging.getLogger("scalpx.errors")
    for handler in error_logger.handlers:
        handler.setLevel(logging.WARNING)

    try:
        root.info("Logging initialized — level=%s dir=%s", level, log_dir)
    except Exception:
        pass
